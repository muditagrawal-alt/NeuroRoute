import json
import re

from app.providers.pool import CallOutput, ProviderError


class FakeLLM:
    """Scriptable stand-in for all providers. Answers say which tier produced them, and the
    fake verifier scores answers per tier via `verifier_scores`."""

    def __init__(self):
        self.calls: list[tuple[str, str]] = []  # (tier, provider/model)
        self.fail: dict[str, int] = {}  # "provider/model" -> HTTP status
        self.answers: dict[str, str] = {}
        self.verifier_scores: dict[str, float] = {}
        self.verifier_issues: dict[str, list[str]] = {}
        self.guard_reply = "safe"
        self.finish_reason = "stop"
        self.verifier_saw_image = False
        self.verifier_saw_audio = False
        self.stream_calls = 0
        self.repaired: dict[str, str] = {}  # tier -> answer after an arithmetic repair request
        self.last_params: dict = {}

    async def __call__(self, ref, messages, params):
        self.calls.append((ref.tier, ref.key))
        self.last_params = dict(params)
        if ref.key in self.fail:
            raise ProviderError(self.fail[ref.key], "simulated failure")
        system = " ".join(m["content"] for m in messages if m["role"] == "system" and isinstance(m["content"], str))
        if ref.tier == "G":
            text = self.guard_reply
        elif "strict answer verifier" in system:
            body = messages[-1]["content"]
            if isinstance(body, list):  # multimodal verifier request
                self.verifier_saw_image = any(p.get("type") == "image_url" for p in body)
                self.verifier_saw_audio = any(p.get("type") in ("input_audio", "audio_url", "audio") for p in body)
                body = next(p["text"] for p in body if p.get("type") == "text")
            answer = body.split("ANSWER:", 1)[-1]
            m = re.search(r"\[(T\d|V)\]", answer)
            tier = m.group(1) if m else "T0"
            text = json.dumps({"score": self.verifier_scores.get(tier, 0.9),
                               "issues": self.verifier_issues.get(tier, []), "note": f"checked {tier}"})
        elif isinstance(messages[-1]["content"], str) and messages[-1]["content"].startswith("An exact calculator"):
            text = self.repaired.get(ref.tier, f"[{ref.tier}] Corrected. Answer: 42")
        elif params.get("tools") and messages[-1].get("role") != "tool":
            fn = params["tools"][0]["function"]["name"]
            call = {"id": "call_1", "type": "function", "function": {"name": fn, "arguments": '{"city": "Paris"}'}}
            return CallOutput(text="", finish_reason="tool_calls", tokens_in=50, tokens_out=12, headers={},
                              tool_calls=[call])
        else:
            text = self.answers.get(ref.tier, f"[{ref.tier}] The answer is 42.")
        return CallOutput(text=text, finish_reason=self.finish_reason, tokens_in=50, tokens_out=20, headers={})

    async def stream(self, ref, messages, params, on_chunk):
        self.stream_calls += 1
        result = await self(ref, messages, params)
        for i in range(0, len(result.text), 7):
            await on_chunk(result.text[i:i + 7])
        return result

    def tiers_called(self, exclude=("G", "J")) -> list[str]:
        return [t for t, _ in self.calls if t not in exclude]
