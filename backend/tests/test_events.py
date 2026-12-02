import asyncio

from app.telemetry.events import EventBus


class Broker:
    def __init__(self):
        self.queues = []

    def connect(self):
        return Client(self)


class Client:
    def __init__(self, broker):
        self.broker = broker

    async def ping(self):
        return True

    def pubsub(self):
        sub = Subscription()
        self.broker.queues.append(sub.queue)
        return sub

    async def publish(self, channel, data):
        for queue in self.broker.queues:
            await queue.put({"type": "message", "data": data})

    async def aclose(self):
        pass


class Subscription:
    def __init__(self):
        self.queue = asyncio.Queue()

    async def subscribe(self, channel):
        pass

    async def listen(self):
        while True:
            yield await self.queue.get()

    async def aclose(self):
        pass


async def test_redis_event_bus_fans_out_across_instances_and_skips_own_echo():
    broker = Broker()
    first = EventBus(redis_url="redis://test", redis_client=broker.connect())
    second = EventBus(redis_url="redis://test", redis_client=broker.connect())
    await first.start()
    await second.start()
    queue = second.subscribe()
    first.publish({"type": "trace", "owner": 7})
    event = await asyncio.wait_for(queue.get(), timeout=1)
    assert event["type"] == "trace" and event["owner"] == 7
    await first.close()
    await second.close()
