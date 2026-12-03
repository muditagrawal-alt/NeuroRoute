from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.routing.policy import RouteOptions


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    model: str = Field("neuroroute/auto", max_length=128)
    messages: list[dict[str, Any]] = Field(min_length=1, max_length=256)
    temperature: float | None = Field(None, ge=0, le=2)
    max_tokens: int | None = Field(None, ge=1, le=16384)
    max_completion_tokens: int | None = Field(None, ge=1, le=16384)
    stream: bool = False
    # Passed through to the answering model (OpenAI semantics). Tool calls and structured output skip
    # the answer cache, self-consistency and the arithmetic check, and use at least tier T1.
    tools: list[dict[str, Any]] | None = None
    tool_choice: str | dict[str, Any] | None = None
    parallel_tool_calls: bool | None = None
    response_format: dict[str, Any] | None = None
    stop: str | list[str] | None = None
    top_p: float | None = Field(None, gt=0, le=1)
    seed: int | None = None
    neuroroute: RouteOptions | None = None

    def passthrough(self) -> dict[str, Any]:
        keys = ("tools", "tool_choice", "parallel_tool_calls", "response_format", "stop", "top_p", "seed")
        return {k: getattr(self, k) for k in keys if getattr(self, k) is not None}


class FeedbackRequest(BaseModel):
    trace_id: str = Field(min_length=1, max_length=64)
    rating: int | None = Field(None, ge=-1, le=1)
    correct: bool | None = None


class ShadowReplayItem(BaseModel):
    id: str | None = Field(None, max_length=100)
    messages: list[dict[str, Any]] = Field(min_length=1, max_length=128)
    model: str = Field("neuroroute/auto", max_length=128)
    neuroroute: RouteOptions | None = None
    expected_output_tokens: int = Field(256, ge=1, le=8192)


class ShadowReplayRequest(BaseModel):
    items: list[ShadowReplayItem] = Field(min_length=1, max_length=200)


class CreateKeyRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class ByokVerifyRequest(BaseModel):
    groq: str | None = Field(default=None, max_length=256)
    gemini: str | None = Field(default=None, max_length=256)
    nvidia: str | None = Field(default=None, max_length=256)
