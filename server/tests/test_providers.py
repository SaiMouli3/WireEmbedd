"""Other model providers in place of the Meta Model API (config.PROVIDER_MODELS, llm/client.py): which one a key picks,
and a designer exchange (a tool call, its result, the answer) through each request shape with the provider faked."""
from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import anthropic
import httpx
import pytest
from anthropic.types import Message
from openai import APIStatusError
from openai.types.chat import ChatCompletion

from wireembedd import config
from wireembedd.llm import client as llm

KEYS = ["META_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY", "HF_TOKEN", "FW_LLM_PROVIDER",
        "FW_MODEL_DESIGNER", "META_KEY", "FW_META_API_KEY", "GOOGLE_API_KEY", "CLAUDE_API_KEY", "HUGGINGFACE_API_KEY"]
TOOLS = [{"type": "function", "name": "build", "description": "Build the design", "parameters": {"type": "object", "properties": {"w": {"type": "number"}}}}]
IMG = "data:image/png;base64,iVBORw0KGgo="


def use(monkeypatch, **env):
    for k in KEYS:
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    s = config.Settings(_env_file=None)
    monkeypatch.setattr(config, "settings", lambda: s)
    monkeypatch.setattr(llm, "settings", lambda: s)
    monkeypatch.setattr(llm.pricing, "settings", lambda: s)
    return s


@pytest.mark.parametrize("env, provider, designer", [
    ({}, "meta", "muse-spark-1.3-contributor"),
    ({"OPENAI_API_KEY": "k"}, "openai", "gpt-5.6-sol"),
    ({"ANTHROPIC_API_KEY": "k"}, "claude", "claude-sonnet-5-5"),
    ({"GEMINI_API_KEY": "k"}, "gemini", "gemini-3.8-flash"),
    ({"OPENROUTER_API_KEY": "k"}, "openrouter", "anthropic/claude-sonnet-5.5"),
    ({"HF_TOKEN": "k"}, "huggingface", "Qwen/Qwen3.5-397B-A17B"),
    ({"META_API_KEY": "m", "OPENAI_API_KEY": "k"}, "meta", "muse-spark-1.3-contributor"),  # Meta wins
    ({"OPENAI_API_KEY": "k", "HF_TOKEN": "h", "FW_LLM_PROVIDER": "huggingface"}, "huggingface", "Qwen/Qwen3.5-397B-A17B"),
    ({"ANTHROPIC_API_KEY": "k", "FW_MODEL_DESIGNER": "claude-opus-5-5"}, "claude", "claude-opus-5-5"),  # FW_MODEL_* stays
])
def test_a_key_picks_its_provider_and_models(monkeypatch, env, provider, designer):
    s = use(monkeypatch, **env)
    assert (s.llm_provider, s.model_designer) == (provider, designer)
    assert s.llm_key == (env.get("META_API_KEY") or env.get({"meta": "META_API_KEY", "openai": "OPENAI_API_KEY", "claude": "ANTHROPIC_API_KEY",
                                                              "gemini": "GEMINI_API_KEY", "openrouter": "OPENROUTER_API_KEY",
                                                              "huggingface": "HF_TOKEN"}[provider], ""))


def test_unknown_models_still_cost_money(monkeypatch):
    use(monkeypatch, HF_TOKEN="k")
    assert llm.pricing.token_cost("some/new-model", 1_000_000, 0, 0) == 2.0  # FW_LLM_PRICE_IN_PER_M default
    assert llm.pricing.token_cost("claude-sonnet-5-5", 0, 0, 1_000_000) == 10.0


# ------------------------------------------------------------------ Chat Completions (Gemini, OpenRouter, Hugging Face)

class Raw:
    def __init__(self, obj):
        self.obj, self.headers = obj, httpx.Headers()

    def parse(self):
        return self.obj


def completion(message: dict, finish="stop") -> ChatCompletion:
    return ChatCompletion.model_validate({"id": "c", "object": "chat.completion", "created": 0, "model": "m",
                                          "choices": [{"index": 0, "finish_reason": finish, "message": {"role": "assistant", **message}}],
                                          "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}})


def fake_chat(c: llm.MetaClient, answers: list, sent: list) -> None:
    async def create(**kw):
        sent.append(json.loads(json.dumps(kw, default=str)))
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return Raw(a)
    c.oai = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(with_raw_response=SimpleNamespace(create=create))))


async def designer_exchange(c: llm.MetaClient, model: str) -> tuple[list, object]:
    """What the agent loop does: ask, append every output item, run the tool, append its output, ask again."""
    meter = llm.CostMeter(budget_usd=5)
    history = [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "a 40 mm box"}, {"type": "input_image", "image_url": IMG}]}]
    first = await c.respond(meter, model=model, input=history, instructions="You design.", tools=TOOLS, effort="high")
    calls = []
    for item in first.output:
        d = dict(item)
        history.append(d)
        if d["type"] == "function_call":
            calls.append(d)
    assert [(x["name"], json.loads(x["arguments"])) for x in calls] == [("build", {"w": 40})]
    history.append({"type": "function_call_output", "call_id": calls[0]["call_id"], "output": '{"ok": true}'})
    history.append({"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Images:"}, {"type": "input_image", "image_url": IMG}]})
    second = await c.respond(meter, model=model, input=history, instructions="You design.", tools=TOOLS, effort="high")
    assert meter.calls == 2 and meter.usd > 0
    return history, second


@pytest.mark.parametrize("provider, env", [("gemini", "GEMINI_API_KEY"), ("openrouter", "OPENROUTER_API_KEY"), ("huggingface", "HF_TOKEN")])
def test_chat_providers_carry_tool_calls_and_signatures(monkeypatch, provider, env):
    s = use(monkeypatch, **{env: "k"})
    c = llm.MetaClient()
    sent: list = []
    call = {"id": "call_1", "type": "function", "function": {"name": "build", "arguments": '{"w": 40}'},
            "extra_content": {"google": {"thought_signature": "SIG"}}}
    fake_chat(c, [completion({"content": None, "tool_calls": [call], "reasoning": "plan the box",
                              "reasoning_details": [{"type": "reasoning.encrypted", "data": "RD"}]}),
                  completion({"content": "Done: a 40 mm box."})], sent)
    _, second = asyncio.run(designer_exchange(c, s.model_designer))
    assert second.output_text == "Done: a 40 mm box." and second.output[0].type == "message"
    msgs = sent[1]["messages"]
    assert [m["role"] for m in msgs] == ["system", "user", "assistant", "tool", "user"]
    assert msgs[1]["content"][1] == {"type": "image_url", "image_url": {"url": IMG}}
    assert msgs[2]["tool_calls"][0]["extra_content"] == {"google": {"thought_signature": "SIG"}}  # Gemini 3 needs it back
    assert msgs[2]["reasoning_details"] == [{"type": "reasoning.encrypted", "data": "RD"}]  # OpenRouter needs it back
    assert msgs[3] == {"role": "tool", "tool_call_id": "call_1", "content": '{"ok": true}'}
    assert sent[0]["tools"] == [{"type": "function", "function": {k: TOOLS[0][k] for k in ("name", "description", "parameters")}}]
    assert ("reasoning_effort" in sent[0]) == (provider == "gemini")
    assert ("extra_body" in sent[0]) == (provider == "openrouter")


def test_chat_json_falls_back_when_the_schema_option_is_refused(monkeypatch):
    s = use(monkeypatch, HF_TOKEN="k")
    c = llm.MetaClient()
    sent: list = []
    refused = APIStatusError("response_format not supported", response=httpx.Response(400, request=httpx.Request("POST", "x")), body=None)
    fake_chat(c, [refused, completion({"content": 'Sure: {"verdict": "ok", "score": 3}'})], sent)
    schema = {"type": "object", "properties": {"verdict": {"type": "string"}, "score": {"type": "number"}}, "required": ["verdict", "score"]}
    out = asyncio.run(c.json(llm.CostMeter(), model=s.model_fast, system="Review.", content=[{"type": "input_text", "text": "x"}], schema=schema))
    assert out == {"verdict": "ok", "score": 3}
    assert "response_format" in sent[0] and "response_format" not in sent[1]
    assert '"required": ["verdict", "score"]' in sent[1]["messages"][0]["content"]  # the schema went into the prompt


# ------------------------------------------------------------------ Claude (Anthropic SDK)

def claude_message(content: list, stop="end_turn") -> Message:
    return Message.model_validate({"id": "msg", "type": "message", "role": "assistant", "model": "claude-sonnet-5-5", "content": content,
                                   "stop_reason": stop, "stop_sequence": None,
                                   "usage": {"input_tokens": 50, "output_tokens": 30, "cache_read_input_tokens": 400, "cache_creation_input_tokens": 0}})


def fake_claude(c: llm.MetaClient, answers: list, sent: list) -> None:
    class Stream:
        def __init__(self, kw):
            sent.append(json.loads(json.dumps(kw)))

        async def __aenter__(self):
            a = answers.pop(0)
            if isinstance(a, Exception):
                raise a
            return SimpleNamespace(get_final_message=lambda: asyncio.sleep(0, a))

        async def __aexit__(self, *a):
            return False
    c.claude = SimpleNamespace(messages=SimpleNamespace(stream=lambda **kw: Stream(kw)))


def test_claude_keeps_thinking_signatures_and_merges_tool_results(monkeypatch):
    s = use(monkeypatch, ANTHROPIC_API_KEY="k")
    c = llm.MetaClient()
    sent: list = []
    thinking = {"type": "thinking", "thinking": "A 40 mm box first.", "signature": "SIG"}
    fake_claude(c, [claude_message([thinking, {"type": "text", "text": "Building."},
                                    {"type": "tool_use", "id": "toolu_1", "name": "build", "input": {"w": 40}}], stop="tool_use"),
                    claude_message([{"type": "text", "text": "Done."}])], sent)
    history, second = asyncio.run(designer_exchange(c, s.model_designer))
    assert second.output_text == "Done." and history[1]["type"] == "reasoning" and history[1]["summary"][0]["text"] == "A 40 mm box first."
    req = sent[1]
    assert req["system"] == "You design." and req["thinking"] == {"type": "adaptive", "display": "summarized"}
    assert req["output_config"] == {"effort": "high"} and req["cache_control"] == {"type": "ephemeral"}
    assert req["tools"] == [{"name": "build", "description": "Build the design", "input_schema": TOOLS[0]["parameters"]}]
    assert [m["role"] for m in req["messages"]] == ["user", "assistant", "user"]
    assert req["messages"][0]["content"][1] == {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "iVBORw0KGgo="}}
    assert req["messages"][1]["content"][0] == thinking  # back exactly as it came, signature included
    assert [b["type"] for b in req["messages"][1]["content"]] == ["thinking", "text", "tool_use"]
    user = req["messages"][2]["content"]
    assert user[0] == {"type": "tool_result", "tool_use_id": "toolu_1", "content": '{"ok": true}'} and [b["type"] for b in user] == ["tool_result", "text", "image"]


def test_claude_json_and_web_search(monkeypatch):
    s = use(monkeypatch, ANTHROPIC_API_KEY="k")
    c = llm.MetaClient()
    sent: list = []
    bad = anthropic.BadRequestError("output_config.format: schema not supported",
                                    response=httpx.Response(400, request=httpx.Request("POST", "x")), body=None)
    cited = {"type": "text", "text": "JST PH is 2 mm pitch.", "citations": [
        {"type": "web_search_result_location", "url": "https://jst.example/ph", "title": "PH", "encrypted_index": "e", "cited_text": "2.0mm"}]}
    fake_claude(c, [bad, claude_message([{"type": "text", "text": '{"verdict": "ok"}'}]),
                    claude_message([{"type": "server_tool_use", "id": "srv_1", "name": "web_search", "input": {"query": "JST PH pitch"}}, cited])], sent)
    out = asyncio.run(c.json(llm.CostMeter(), model=s.model_fast, system="Review.", content=[{"type": "input_text", "text": "x"}],
                             schema={"type": "object", "properties": {"verdict": {"type": "string"}}, "required": ["verdict"]}))
    assert out == {"verdict": "ok"}
    assert sent[0]["output_config"]["format"]["type"] == "json_schema" and "output_config" not in sent[1]
    assert '"required": ["verdict"]' in sent[1]["system"]
    found = asyncio.run(c.search(llm.CostMeter(), "JST PH pitch"))
    assert found == {"text": "JST PH is 2 mm pitch.", "sources": [{"url": "https://jst.example/ph", "title": "PH"}]}
    assert sent[2]["tools"] == [llm.CLAUDE_WEB_SEARCH]


def test_meta_only_features_say_so(monkeypatch):
    use(monkeypatch, ANTHROPIC_API_KEY="k")
    c = llm.MetaClient()
    with pytest.raises(llm.Unsupported, match="META_API_KEY"):
        asyncio.run(c.sam(llm.CostMeter(), IMG, "box"))
    with pytest.raises(llm.Unsupported, match="Image generation"):
        asyncio.run(c.image(llm.CostMeter(), "a box"))
    with pytest.raises(llm.Unsupported, match="Speech recognition"):
        asyncio.run(c.transcribe(llm.CostMeter(), b"RIFF"))
