"""Pub/sub for dashboard events, with optional Redis fan-out across backend replicas."""

import asyncio
import json
import logging
import uuid

log = logging.getLogger(__name__)


class EventBus:
    def __init__(self, max_queue: int = 100, redis_url: str = "", redis_client=None):
        self._subscribers: set[asyncio.Queue] = set()
        self._max_queue = max_queue
        self.redis_url = redis_url
        self._provided_redis = redis_client
        self.instance_id = uuid.uuid4().hex
        self._redis = None
        self._pubsub = None
        self._reader: asyncio.Task | None = None
        self._publish_tasks: set[asyncio.Task] = set()

    async def start(self) -> None:
        if not self.redis_url:
            return
        if self._provided_redis is not None:
            self._redis = self._provided_redis
        else:
            try:
                from redis.asyncio import Redis
            except ImportError as exc:
                raise RuntimeError("NR_REDIS_URL is set but the redis package is missing") from exc
            self._redis = Redis.from_url(self.redis_url, decode_responses=True)
        await self._redis.ping()
        self._pubsub = self._redis.pubsub()
        await self._pubsub.subscribe("neuroroute:events")
        self._reader = asyncio.create_task(self._read_remote())

    async def _read_remote(self) -> None:
        try:
            async for message in self._pubsub.listen():
                if message.get("type") != "message":
                    continue
                try:
                    event = json.loads(message["data"])
                except (KeyError, TypeError, json.JSONDecodeError):
                    log.warning("discarded malformed event from Redis")
                    continue
                if event.get("_instance_id") != self.instance_id:
                    self._dispatch(event)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Redis event subscriber stopped")

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=self._max_queue)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subscribers.discard(q)

    def publish(self, event: dict) -> None:
        outbound = {**event, "_instance_id": self.instance_id}
        self._dispatch(outbound)
        if self._redis is not None:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                return
            task = loop.create_task(self._redis.publish("neuroroute:events", json.dumps(outbound)))
            self._publish_tasks.add(task)
            task.add_done_callback(self._publish_done)

    def _publish_done(self, task: asyncio.Task) -> None:
        self._publish_tasks.discard(task)
        if task.cancelled():
            return
        try:
            task.result()
        except Exception:
            log.exception("Redis event publish failed")

    def _dispatch(self, event: dict) -> None:
        for q in list(self._subscribers):
            if q.full():
                q.get_nowait()  # drop oldest for slow consumers
            q.put_nowait(event)

    async def close(self) -> None:
        if self._reader is not None:
            self._reader.cancel()
            await asyncio.gather(self._reader, return_exceptions=True)
            self._reader = None
        if self._publish_tasks:
            await asyncio.gather(*self._publish_tasks, return_exceptions=True)
        if self._pubsub is not None:
            await self._pubsub.aclose()
            self._pubsub = None
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None
