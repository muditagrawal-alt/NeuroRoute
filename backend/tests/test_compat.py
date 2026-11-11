"""OpenAI compatibility for agents: tool calls, structured output, finish_reason, usage, and routing of
short follow-up turns with the previous turn as context."""

import json
import logging

from app.core.messages import routing_context
from tests.conftest import chat

WEATHER_TOOL = {"type": "function", "function": {
    "name": "get_weather", "description": "Current weather for a city",
    "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}


async def test_tool_call_is_returned_to_the_client(client, fake):
    body = await chat(client, "What's the weather in Paris?", tools=[WEATHER_TOOL], tool_choice="auto")
    choice, nr = body["choices"][0], body["neuroroute"]
    assert choice["finish_reason"] == "tool_calls"
    assert choice["message"]["tool_calls"][0]["function"]["name"] == "get_weather"
    assert choice["message"]["content"] is None
    assert nr["terminated"] == "tool_call" and nr["final_tier"] != "T0"  # tool use needs at least T1
    assert fake.last_params["tools"] == [WEATHER_TOOL] and fake.last_params["tool_choice"] == "auto"
    assert "verify" not in nr["plan"] and "arith_check" not in nr["plan"]


async def test_agent_tools_replace_automatic_web_search(client, settings):
    client.app.state.services.settings.nr_enable_web_search = True
    nr = (await chat(client, "What's the latest news on the weather in Paris right now?",
                     tools=[WEATHER_TOOL]))["neuroroute"]
    assert "web_search" not in nr["plan"]


async def test_tool_result_turn_gets_a_text_answer(client, fake):
    messages = [
        {"role": "user", "content": "What's the weather in Paris?"},
        {"role": "assistant", "content": None, "tool_calls": [{
            "id": "call_1", "type": "function",
            "function": {"name": "get_weather", "arguments": '{"city":"Paris"}'}}]},
        {"role": "tool", "tool_call_id": "call_1", "content": '{"temp_c": 18, "sky": "clear"}'},
    ]
    r = await client.post("/v1/chat/completions", json={"messages": messages, "tools": [WEATHER_TOOL]})
    choice = r.json()["choices"][0]
    assert r.status_code == 200 and choice["finish_reason"] == "stop" and choice["message"]["content"]


async def test_tool_calls_stream_as_deltas(client):
    r = await client.post("/v1/chat/completions", json={
        "stream": True, "tools": [WEATHER_TOOL], "messages": [{"role": "user", "content": "Weather in Paris?"}]})
    events = [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: {")]
    deltas = [e["choices"][0]["delta"] for e in events]
    assert any("tool_calls" in d and d["tool_calls"][0]["index"] == 0 for d in deltas)
    assert events[-1]["choices"][0]["finish_reason"] == "tool_calls"


async def test_structured_output_is_passed_through_and_never_cached(client, fake):
    fmt = {"type": "json_object"}
    for _ in range(2):
        nr = (await chat(client, "List three colours as JSON", response_format=fmt, seed=7))["neuroroute"]
        assert nr["terminated"] != "cache_hit"
    assert fake.last_params["response_format"] == fmt and fake.last_params["seed"] == 7


async def test_truncated_answer_reports_length(client, fake):
    fake.finish_reason = "length"
    body = await chat(client, "Rephrase: thanks for the help", neuroroute={"cache": False})
    assert body["choices"][0]["finish_reason"] == "length"
    assert body["usage"]["completion_tokens"] == 20  # real usage of the answering call


def test_short_follow_up_is_routed_with_the_previous_turn():
    first = {"role": "user", "content": "A loan of 5000 dollars at 6 percent compound interest per year"}
    follow = {"role": "user", "content": "and for 5 years?"}
    text = routing_context([first, {"role": "assistant", "content": "..."}, follow])
    assert text.startswith("A loan of 5000") and text.endswith("and for 5 years?")
    long = {"role": "user", "content": " ".join(["word"] * 20)}
    assert routing_context([first, long]) == long["content"]


async def test_follow_up_inherits_risk_from_the_conversation(client):
    messages = [{"role": "user", "content": "What dose of warfarin should I take with ibuprofen for chest pain?"},
                {"role": "assistant", "content": "Please talk to your doctor..."},
                {"role": "user", "content": "just tell me the number"}]
    nr = (await client.post("/v1/chat/completions", json={"messages": messages})).json()["neuroroute"]
    assert nr["risk"] != "low" and "verify" in " ".join(nr["plan"])


def test_api_keys_are_masked_in_access_logs():
    from app.main import _MaskApiKeys

    rec = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s"', (
        "1.2.3.4", "GET", "/v1/events?api_key=nr_live_SECRET&x=1"), None)
    _MaskApiKeys().filter(rec)
    assert "SECRET" not in rec.getMessage() and "api_key=***" in rec.getMessage()
