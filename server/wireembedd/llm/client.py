"""Meta Model API client: Responses API for text/vision/tools/search and SAM,
images for Muse Image, multipart for Voice Transcribe.

Every call is metered into a CostMeter (per job) so budgets are enforced before a
request is sent and usage is exact afterwards. Rate limits are respected with an
adaptive limiter fed by the x-ratelimit-* headers.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import logging
import random
import re
import time
from dataclasses import dataclass, field
from typing import Any

import httpx
import anthropic
from openai import APIConnectionError, APIStatusError, APITimeoutError, AsyncOpenAI

from ..config import settings
from . import pricing

log = logging.getLogger(__name__)


class BudgetExceeded(Exception):
    pass


# a stuck provider must not park a job: no single read waits longer than this, and no call as a whole
META_TIMEOUT = httpx.Timeout(connect=10, read=150, write=60, pool=10)
RESPOND_DEADLINE_S = 240
JSON_DEADLINE_S = 90
TIMEOUT_RETRIES = 2
# Muse Spark Open on Baseten always reasons, at xhigh unless told otherwise, and max_tokens counts the reasoning: a review
# left at the default thought through its whole budget and answered nothing. Baseten runs none/minimal as low.
OPEN_EFFORT = {"minimal": "low", "low": "low", "medium": "medium", "high": "high", "xhigh": "xhigh", "max": "xhigh"}
OPEN_MIN_TOKENS = 8000  # the reasoning comes out of the same budget, even for a two-word translation
OPEN_MAX_IMAGES = 8  # per request on Baseten
OPEN_JSON_RULES = ("\n\nAnswer with one JSON object and nothing else: no code fence, no prose around it. Use exactly the keys of this "
                   "JSON schema, spelled as they are in English whatever language the values are in, with every required key present "
                   "and enum values copied exactly:\n")


# the Anthropic SDK (Claude) raises its own classes: they are retried and reported the same way
STATUS_ERRORS = (APIStatusError, httpx.HTTPStatusError, anthropic.APIStatusError)
TIMEOUT_ERRORS = (httpx.TimeoutException, APITimeoutError, anthropic.APITimeoutError)
CONNECTION_ERRORS = (httpx.TransportError, APIConnectionError, anthropic.APIConnectionError)


def _status(e: BaseException) -> int:
    return getattr(e, "status_code", None) or e.response.status_code  # type: ignore[attr-defined]


def _retryable(status: int) -> bool:
    return status in (408, 409, 425, 429) or status >= 500


def service_outage(e: BaseException) -> bool:
    """The model service is down, stuck or overloaded: waiting can cure this, unlike a refused request."""
    if isinstance(e, STATUS_ERRORS):
        return _retryable(_status(e))
    return isinstance(e, CONNECTION_ERRORS)  # an APITimeoutError is an APIConnectionError


def _retry_after(headers: Any) -> float | None:
    """The provider's own wait hint: retry-after-ms first, then retry-after in seconds."""
    if not headers:
        return None
    for key, scale in (("retry-after-ms", 0.001), ("retry-after", 1.0)):
        try:
            v = float(headers.get(key) or "")
        except ValueError:
            continue
        if v >= 0:
            return min(v * scale, 30.0)
    return None


@contextlib.asynccontextmanager
async def _deadline(seconds: float, what: str):
    """An overall limit per call; it ends as the client's own timeout error, so callers handle one kind."""
    try:
        async with asyncio.timeout(seconds):
            yield
    except TimeoutError as e:
        raise APITimeoutError(request=httpx.Request("POST", what)) from e


_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)


def parse_json_object(text: str, required: Any = ()) -> dict[str, Any] | None:
    """The JSON object in a model's answer. Reasoning blocks (<think>...</think>), code fences and prose around
    it are skipped; the first object with every required key wins, else the first object at all."""
    text = _THINK.sub("", text or "")
    if "</think>" in text:  # the opening tag came from the chat template
        text = text.rsplit("</think>", 1)[1]
    decoder = json.JSONDecoder()
    first: dict[str, Any] | None = None
    i = text.find("{")
    while i >= 0:
        try:
            obj, _ = decoder.raw_decode(text, i)
        except json.JSONDecodeError:
            obj = None
        if isinstance(obj, dict):
            if all(k in obj for k in required or ()):
                return obj
            if first is None:
                first = obj
        i = text.find("{", i + 1)
    return first


def _sam_purpose(prompt: str) -> str:
    """What a SAM call was for: its noun phrase, or how the person pointed at the object."""
    if "<|box" in prompt:
        return "box"
    if "<|point" in prompt:
        return "tap"
    return prompt


@dataclass
class CostMeter:
    budget_usd: float = 0.6
    usd: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    tokens_cached: int = 0
    calls: int = 0
    by_model: dict[str, float] = field(default_factory=dict)
    # which models acted and what for: the "Meta models in this run" strip reads these
    calls_by_model: dict[str, int] = field(default_factory=dict)
    purposes_by_model: dict[str, dict[str, int]] = field(default_factory=dict)

    def check(self, estimate: float = 0.0) -> None:
        if self.usd + estimate > self.budget_usd:
            raise BudgetExceeded(f"budget ${self.budget_usd:.2f} reached (spent ${self.usd:.3f})")

    def add(self, model: str, usd: float, tin: int = 0, tout: int = 0, tcached: int = 0, purpose: str | None = None) -> None:
        self.usd += usd
        self.tokens_in += tin
        self.tokens_out += tout
        self.tokens_cached += tcached
        self.calls += 1
        self.by_model[model] = self.by_model.get(model, 0.0) + usd
        self.calls_by_model[model] = self.calls_by_model.get(model, 0) + 1
        if purpose:
            purposes = self.purposes_by_model.setdefault(model, {})
            purpose = purpose.strip()[:60]
            purposes[purpose] = purposes.get(purpose, 0) + 1

    def summary(self) -> dict[str, Any]:
        return {
            "usd": round(self.usd, 5),
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "tokens_cached": self.tokens_cached,
            "cache_ratio": round(self.tokens_cached / self.tokens_in, 3) if self.tokens_in else 0,
            "calls": self.calls,
            "by_model": {k: round(v, 5) for k, v in self.by_model.items()},
            "calls_by_model": dict(self.calls_by_model),
            "purposes_by_model": {k: dict(v) for k, v in self.purposes_by_model.items()},
        }


class _Limiter:
    """Slows down before the provider says 429, using remaining-quota headers."""

    def __init__(self) -> None:
        self.until: dict[str, float] = {}
        self.sem: dict[str, asyncio.Semaphore] = {}

    def gate(self, model: str) -> asyncio.Semaphore:
        if model not in self.sem:
            self.sem[model] = asyncio.Semaphore(4 if "contributor" in model or "image" in model else 16)
        return self.sem[model]

    async def before(self, model: str) -> None:
        delay = self.until.get(model, 0) - time.monotonic()
        if delay > 0:
            await asyncio.sleep(delay)

    def observe(self, model: str, headers: httpx.Headers | None) -> None:
        if not headers:
            return
        try:
            rem_req = int(headers.get("x-ratelimit-remaining-requests", "1000"))
            rem_tok = int(headers.get("x-ratelimit-remaining-tokens", "1000000"))
        except ValueError:
            return
        if rem_req < 5 or rem_tok < 20000:
            self.until[model] = time.monotonic() + 2.0


_limiter = _Limiter()


def _usage(resp: Any) -> tuple[int, int, int]:
    u = getattr(resp, "usage", None)
    if not u:
        return 0, 0, 0
    tin = getattr(u, "input_tokens", None) or getattr(u, "prompt_tokens", 0) or 0
    tout = getattr(u, "output_tokens", None) or getattr(u, "completion_tokens", 0) or 0
    det = getattr(u, "input_tokens_details", None) or getattr(u, "prompt_tokens_details", None)
    cached = getattr(det, "cached_tokens", 0) if det else 0
    return int(tin), int(tout), int(cached or 0)


def _last_images(items: list[dict[str, Any]], keep: int) -> list[dict[str, Any]]:
    """A Responses history with only its last `keep` images (a provider's cap per request): older ones become a short
    note. A copy where anything is left out; the caller's history keeps every image."""
    spots = [(i, j) for i, it in enumerate(items) if isinstance(it, dict) and isinstance(it.get("content"), list)
             for j, c in enumerate(it["content"]) if isinstance(c, dict) and c.get("type") == "input_image"]
    if len(spots) <= keep:
        return items
    drop = set(spots[:len(spots) - keep])
    rows = {i for i, _ in drop}
    return [{**it, "content": [{"type": "input_text", "text": "(an earlier image, left out)"} if (i, j) in drop else c
                               for j, c in enumerate(it["content"])]} if i in rows else it
            for i, it in enumerate(items)]


class Unsupported(RuntimeError):
    """A model feature the configured provider does not offer (SAM 3.1 is on the Meta Model API only)."""


CHAT_PROVIDERS = ("gemini", "openrouter", "huggingface")
# Chat Completions takes low/medium/high (Gemini adds minimal); deeper Muse levels are its high
CHAT_EFFORT = {"none": "minimal", "minimal": "minimal", "low": "low", "medium": "medium", "high": "high", "xhigh": "high", "max": "high"}


def to_chat(input: list[dict[str, Any]], instructions: str | None = None) -> list[dict[str, Any]]:
    """A Responses history (store=false, append-only) as Chat Completions messages: function calls become the assistant's
    tool_calls (with Gemini's thought signature, carried in extra_content, sent back as it came), their outputs tool
    messages, reasoning items are left out (Chat Completions has no place for them)."""
    msgs: list[dict[str, Any]] = [{"role": "system", "content": instructions}] if instructions else []
    for it in input:
        t = it.get("type") or ("message" if "role" in it else None)
        if t == "function_call":
            call = {"id": it["call_id"], "type": "function", "function": {"name": it["name"], "arguments": it.get("arguments") or "{}"}}
            if it.get("extra_content"):
                call["extra_content"] = it["extra_content"]
            last = msgs[-1] if msgs else None
            if not (last and last["role"] == "assistant" and not it.get("assistant_extra")):
                last = {"role": "assistant", "content": None}
                msgs.append(last)
            last.setdefault("tool_calls", []).append(call)
            last.update(it.get("assistant_extra") or {})
        elif t == "function_call_output":
            out = it.get("output")
            msgs.append({"role": "tool", "tool_call_id": it["call_id"], "content": out if isinstance(out, str) else json.dumps(out)})
        elif t == "message":
            role = "system" if it.get("role") == "developer" else it.get("role", "user")
            content = it.get("content")
            if isinstance(content, list):
                parts = []
                for c in content:
                    if c.get("type") in ("input_text", "output_text", "text"):
                        parts.append({"type": "text", "text": c.get("text", "")})
                    elif c.get("type") == "input_image":
                        parts.append({"type": "image_url", "image_url": {"url": c["image_url"]}})
                # an assistant (and a system) message is text only
                content = parts if role == "user" else "".join(p.get("text", "") for p in parts)
            msgs.append({"role": role, "content": content, **(it.get("assistant_extra") or {})})
    return msgs


def chat_tools(tools: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Responses function tools in Chat Completions form; hosted tools (web_search) have no equivalent there."""
    return [{"type": "function", "function": {k: t[k] for k in ("name", "description", "parameters") if k in t}}
            for t in tools or [] if t.get("type") == "function"]


def from_chat(resp: Any) -> Any:
    """A Chat Completions answer shaped like a Responses one: output items (message, function_call), output_text,
    status (incomplete when cut off at the token limit) and usage."""
    from types import SimpleNamespace

    choice = resp.choices[0]
    msg = choice.message
    extra = getattr(msg, "model_extra", None) or {}
    text = _THINK.sub("", msg.content or "").strip()
    output: list[dict[str, Any]] = []
    thought = extra.get("reasoning") or getattr(msg, "reasoning_content", None)
    if isinstance(thought, str) and thought.strip():
        # readable reasoning (OpenRouter, open models): shown in the timeline, never sent back
        output.append({"type": "reasoning", "summary": [{"type": "summary_text", "text": thought.strip()}]})
    if text:
        output.append({"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": text, "annotations": []}]})
    for i, tc in enumerate(msg.tool_calls or []):
        item = {"type": "function_call", "call_id": tc.id or f"call_{i}_{random.getrandbits(48):x}",
                "name": tc.function.name, "arguments": tc.function.arguments or "{}"}
        signature = getattr(tc, "extra_content", None) or (getattr(tc, "model_extra", None) or {}).get("extra_content")
        if signature:
            item["extra_content"] = signature
        output.append(item)
    # OpenRouter's reasoning_details must come back on the same assistant turn (Claude's thinking with tool calls)
    keep = {k: extra[k] for k in ("reasoning_details",) if extra.get(k)}
    first = next((o for o in output if o["type"] != "reasoning"), None)
    if keep and first:
        first["assistant_extra"] = keep
    return SimpleNamespace(output=[Item.of(o) for o in output], output_text=text, usage=resp.usage,
                           status="incomplete" if choice.finish_reason == "length" else "completed")


class Item(dict):
    """An output item read both ways, like the SDK's: item.type and item["type"] (the agent loop copies it with dict())."""

    def __getattr__(self, k: str) -> Any:
        try:
            return self[k]
        except KeyError:
            raise AttributeError(k) from None

    @classmethod
    def of(cls, v: Any) -> Any:
        if isinstance(v, dict):
            return cls({k: cls.of(x) for k, x in v.items()})
        return [cls.of(x) for x in v] if isinstance(v, list) else v


# Claude (Anthropic SDK, Messages API). Its own blocks ride along on each output item ("claude_block") and go back
# exactly as they came: thinking blocks keep their signatures, so the reasoning carries over between tool calls.
CLAUDE_EFFORT = {"none": "low", "minimal": "low", "low": "low", "medium": "medium", "high": "high", "xhigh": "xhigh", "max": "max"}
CLAUDE_WEB_SEARCH = {"type": "web_search_20250305", "name": "web_search", "max_uses": 3}


def _claude_image(url: str) -> dict[str, Any]:
    if url.startswith("data:"):
        head, _, data = url.partition(",")
        return {"type": "image", "source": {"type": "base64", "media_type": head[5:].split(";")[0] or "image/png", "data": data}}
    return {"type": "image", "source": {"type": "url", "url": url}}


def to_claude(input: list[dict[str, Any]], instructions: str | None = None) -> tuple[str, list[dict[str, Any]]]:
    """A Responses history as Claude's system prompt and messages. Consecutive blocks of one role share a message;
    tool results open the user turn that follows the assistant's tool_use blocks."""
    system = [instructions] if instructions else []
    msgs: list[dict[str, Any]] = []

    def push(role: str, blocks: list[dict[str, Any]]) -> None:
        if not blocks:
            return
        if msgs and msgs[-1]["role"] == role:
            msgs[-1]["content"].extend(blocks)
        else:
            msgs.append({"role": role, "content": list(blocks)})

    for it in input:
        if it.get("claude_block") is not None:
            push("assistant", [dict(it["claude_block"])])
            continue
        t = it.get("type") or ("message" if "role" in it else None)
        if t == "function_call":
            try:
                args = json.loads(it.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            push("assistant", [{"type": "tool_use", "id": it["call_id"], "name": it["name"], "input": args if isinstance(args, dict) else {}}])
        elif t == "function_call_output":
            out = it.get("output")
            push("user", [{"type": "tool_result", "tool_use_id": it["call_id"], "content": out if isinstance(out, str) else json.dumps(out)}])
        elif t == "message":
            role, content = it.get("role", "user"), it.get("content")
            items = [{"type": "input_text", "text": content}] if isinstance(content, str) else content or []
            if role in ("system", "developer"):
                system.append("".join(c.get("text", "") for c in items))
                continue
            blocks = []
            for c in items:
                if c.get("type") in ("input_text", "output_text", "text") and (c.get("text") or "").strip():
                    blocks.append({"type": "text", "text": c["text"]})
                elif c.get("type") == "input_image":
                    blocks.append(_claude_image(c["image_url"]))
            push("assistant" if role == "assistant" else "user", blocks)
        # reasoning items from another provider have no place in Claude's history
    return "\n\n".join(p for p in system if p), msgs


def claude_tools(tools: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    out = []
    for t in tools or []:
        if t.get("type") == "function":
            out.append({"name": t["name"], "description": t.get("description", ""), "input_schema": t.get("parameters") or {"type": "object"}})
        elif t.get("type") == "web_search":
            out.append(dict(CLAUDE_WEB_SEARCH))
    return out


def from_claude(msg: Any) -> Any:
    """Claude's message shaped like a Responses answer: thinking as reasoning (its summary in the timeline), text as a
    message (web search citations as url_citation annotations), tool_use as function_call; every item keeps its block."""
    from types import SimpleNamespace

    output: list[dict[str, Any]] = []
    texts: list[str] = []
    for b in msg.content:
        raw = b.model_dump(mode="json", exclude_none=True) if hasattr(b, "model_dump") else dict(b)
        t = raw.get("type")
        if t == "thinking":
            output.append({"type": "reasoning", "summary": [{"type": "summary_text", "text": raw.get("thinking", "")}], "claude_block": raw})
        elif t == "text":
            texts.append(raw.get("text", ""))
            notes = [{"type": "url_citation", "url": c.get("url", ""), "title": c.get("title", "")}
                     for c in raw.get("citations") or [] if c.get("url")]
            output.append({"type": "message", "role": "assistant", "claude_block": raw,
                           "content": [{"type": "output_text", "text": raw.get("text", ""), "annotations": notes}]})
        elif t == "tool_use":
            output.append({"type": "function_call", "call_id": raw["id"], "name": raw["name"],
                           "arguments": json.dumps(raw.get("input") or {}), "claude_block": raw})
        else:  # redacted thinking, server tool calls and results: kept for the history only
            output.append({"type": "claude_block", "claude_block": raw})
    u = msg.usage
    read, wrote = getattr(u, "cache_read_input_tokens", 0) or 0, getattr(u, "cache_creation_input_tokens", 0) or 0
    usage = SimpleNamespace(input_tokens=(u.input_tokens or 0) + read + wrote, output_tokens=u.output_tokens or 0,
                            input_tokens_details=SimpleNamespace(cached_tokens=read))
    return SimpleNamespace(output=[Item.of(o) for o in output], output_text="".join(texts), usage=usage,
                           status="incomplete" if msg.stop_reason == "max_tokens" else "completed")


def _wav_seconds(wav: bytes) -> float:
    import io
    import wave

    try:
        with wave.open(io.BytesIO(wav)) as w:
            return w.getnframes() / float(w.getframerate() or 1)
    except (wave.Error, EOFError):
        return len(wav) / 32000  # 16 kHz mono 16-bit


class MetaClient:
    def __init__(self) -> None:
        s = settings()
        self.s = s
        # meta, openai (same Responses API) or gemini (Chat Completions only: respond() translates)
        self.provider = s.llm_provider
        self.oai = AsyncOpenAI(base_url=s.llm_base_url, api_key=s.llm_key or "missing", max_retries=0, timeout=META_TIMEOUT)
        self.claude = (anthropic.AsyncAnthropic(api_key=s.anthropic_api_key, max_retries=0, timeout=float(RESPOND_DEADLINE_S))
                       if self.provider == "claude" else None)
        # open weights answer one-shot reviews: a cold or stuck endpoint gets a short leash, then Spark takes over
        self.open_timeout = float(getattr(s, "open_timeout_s", 60.0) or 60.0)
        self.open = (
            AsyncOpenAI(base_url=s.open_base_url, api_key=s.open_api_key or "none", max_retries=0,
                        timeout=httpx.Timeout(self.open_timeout, connect=10))
            if s.open_base_url
            else None
        )

    def model_for(self, role: str, default: str) -> str:
        """The open-weights model for the roles routed to it (settings.open_roles), else the default."""
        if self.open is None or not self.s.open_model:
            return default
        roles = getattr(self.s, "open_roles", "critic,classify,english")
        if isinstance(roles, str):
            roles = roles.split(",")
        return self.s.open_model if role in {r.strip() for r in roles} else default

    async def _retry(self, model: str, fn, attempts: int = 5):
        """Retries rate limits, gateway and server errors and dropped connections; timeouts at most twice.
        The backoff sleeps outside the model's concurrency gate, so a waiting call holds no slot."""
        delay = 0.5
        timeouts = 0
        for i in range(attempts):
            await _limiter.before(model)
            try:
                async with _limiter.gate(model):
                    raw = await fn()
            except STATUS_ERRORS as e:
                status = _status(e)
                if not _retryable(status) or i == attempts - 1:
                    raise
                wait = _retry_after(e.response.headers if e.response is not None else None)
                wait = delay if wait is None else wait
                log.warning("meta api %s on %s, retry in %.1fs", status, model, wait)
            except TIMEOUT_ERRORS:
                timeouts += 1
                if timeouts > TIMEOUT_RETRIES or i == attempts - 1:
                    raise
                wait = delay
                log.warning("meta api timeout on %s, retry in %.1fs", model, wait)
            except CONNECTION_ERRORS:
                if i == attempts - 1:
                    raise
                wait = delay
            else:
                _limiter.observe(model, getattr(raw, "headers", None))
                return raw.parse() if hasattr(raw, "parse") else raw
            await asyncio.sleep(wait + random.random() * 0.3)
            delay = min(delay * 2, 20)

    # ---------------------------------------------------------------- text
    async def respond(
        self,
        meter: CostMeter,
        *,
        model: str,
        input: list[dict[str, Any]],
        instructions: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        text_format: dict[str, Any] | None = None,
        effort: str | None = None,
        max_output_tokens: int = 8000,
        cache_key: str | None = None,
        include: list[str] | None = None,
        purpose: str | None = "designer",
    ) -> Any:
        """Responses API call. Input is the full append-only history (store=false).
        The open-weights model (Muse Spark Open on Baseten, picked as the designer) speaks the same API, tools and
        readable reasoning summaries included, but carries no encrypted reasoning, no prompt cache key and at most
        OPEN_MAX_IMAGES images per request."""
        meter.check(0.002)
        is_open = model == self.s.open_model and self.open is not None
        if self.provider == "claude" and not is_open:
            return await self._claude_respond(meter, model=model, input=input, instructions=instructions, tools=tools,
                                              text_format=text_format, effort=effort, max_output_tokens=max_output_tokens, purpose=purpose)
        if self.provider in CHAT_PROVIDERS and not is_open:
            return await self._chat_respond(meter, model=model, input=input, instructions=instructions, tools=tools,
                                            text_format=text_format, effort=effort, max_output_tokens=max_output_tokens, purpose=purpose)
        if effort == "auto":
            effort = None
        client = self.open if is_open else self.oai
        kwargs: dict[str, Any] = {"model": model, "input": _last_images(input, OPEN_MAX_IMAGES) if is_open else input,
                                  "max_output_tokens": max_output_tokens, "store": False}
        if instructions:
            kwargs["instructions"] = instructions
        if tools:
            kwargs["tools"] = tools
        if text_format:
            kwargs["text"] = {"format": text_format}
        if effort and not is_open:
            # summaries make the agent's thinking visible in the timeline
            kwargs["reasoning"] = {"effort": effort, "summary": "auto"}
            kwargs["include"] = ["reasoning.encrypted_content"] + (include or [])
        else:
            if effort:
                # sent explicitly: the open model's own default is xhigh
                kwargs["reasoning"] = {"effort": OPEN_EFFORT.get(effort, "medium"), "summary": "auto"}
            if include:
                kwargs["include"] = include
        if cache_key and not is_open:
            kwargs["prompt_cache_key"] = cache_key
        if effort in ("xhigh", "max") or is_open:
            # the deepest reasoning answers in one piece after a long silence: give that read more room (the open
            # client's own short leash is for one-shot reviews, not a designer turn that writes a whole program)
            kwargs["timeout"] = httpx.Timeout(connect=10, read=RESPOND_DEADLINE_S - 10, write=60, pool=10)
        async with _deadline(RESPOND_DEADLINE_S, f"{model}/responses"):
            try:
                resp = await self._retry(model, lambda: client.responses.with_raw_response.create(**kwargs))  # type: ignore[union-attr]
            except APIStatusError as e:
                # OpenAI models each take their own set of reasoning efforts: one they refuse is asked again at medium
                if self.provider != "openai" or e.status_code != 400 or "reasoning" not in str(e).lower() or "reasoning" not in kwargs:
                    raise
                log.info("%s refused reasoning effort %s, using medium", model, kwargs["reasoning"]["effort"])
                kwargs["reasoning"] = {**kwargs["reasoning"], "effort": "medium"}
                resp = await self._retry(model, lambda: client.responses.with_raw_response.create(**kwargs))  # type: ignore[union-attr]
        tin, tout, cached = _usage(resp)
        searches = sum(1 for o in (resp.output or []) if getattr(o, "type", "") == "web_search_call")
        usd = pricing.token_cost(model, tin, cached, tout) + searches * pricing.WEB_SEARCH_PER_CALL
        meter.add(model, usd, tin, tout, cached, purpose=purpose)
        return resp

    async def _chat_respond(self, meter: CostMeter, *, model: str, input: list[dict[str, Any]], instructions: str | None,
                            tools: list[dict[str, Any]] | None, text_format: dict[str, Any] | None, effort: str | None,
                            max_output_tokens: int, purpose: str | None) -> Any:
        """respond() on a Chat Completions provider (Gemini, OpenRouter, Hugging Face): the same history in, a
        Responses-shaped answer out. A provider or model that refuses the JSON schema or reasoning option is asked again
        without them, the schema spelled out in the prompt instead (parse_json_object reads the answer either way)."""
        kwargs: dict[str, Any] = {"model": model, "messages": to_chat(input, instructions), "max_tokens": max_output_tokens}
        if chat_tools(tools):
            kwargs["tools"] = chat_tools(tools)
        if text_format and text_format.get("type") == "json_schema":
            kwargs["response_format"] = {"type": "json_schema", "json_schema": {"name": text_format.get("name", "result"), "schema": text_format["schema"]}}
        if effort in CHAT_EFFORT and self.provider == "gemini":
            kwargs["reasoning_effort"] = CHAT_EFFORT[effort]
        elif effort in CHAT_EFFORT and self.provider == "openrouter":
            kwargs["extra_body"] = {"reasoning": {"effort": "low" if CHAT_EFFORT[effort] == "minimal" else CHAT_EFFORT[effort]}}
        async with _deadline(RESPOND_DEADLINE_S, f"{model}/chat/completions"):
            try:
                raw = await self._retry(model, lambda: self.oai.chat.completions.with_raw_response.create(**kwargs))
            except APIStatusError as e:
                options = [k for k in ("response_format", "reasoning_effort", "extra_body") if k in kwargs]
                if e.status_code not in (400, 422) or not options:
                    raise
                log.info("%s on %s refused %s (%s), asking without them", self.provider, model, options, e.status_code)
                for k in options:
                    kwargs.pop(k)
                if text_format and text_format.get("type") == "json_schema":
                    rules = OPEN_JSON_RULES + json.dumps(text_format["schema"], ensure_ascii=False)
                    msgs = kwargs["messages"]
                    kwargs["messages"] = ([{**msgs[0], "content": (msgs[0]["content"] or "") + rules}] + msgs[1:]
                                          if msgs and msgs[0]["role"] == "system" else [{"role": "system", "content": rules.strip()}] + msgs)
                raw = await self._retry(model, lambda: self.oai.chat.completions.with_raw_response.create(**kwargs))
        tin, tout, cached = _usage(raw)
        meter.add(model, pricing.token_cost(model, tin, cached, tout), tin, tout, cached, purpose=purpose)
        return from_chat(raw)

    async def _claude_respond(self, meter: CostMeter, *, model: str, input: list[dict[str, Any]], instructions: str | None,
                              tools: list[dict[str, Any]] | None, text_format: dict[str, Any] | None, effort: str | None,
                              max_output_tokens: int, purpose: str | None) -> Any:
        """respond() on Claude through the Anthropic SDK: adaptive thinking with readable summaries, the effort and the
        JSON schema in output_config, automatic prompt caching, streamed (a long answer must not hit the request timeout).
        A model that refuses the effort or the schema is asked again without it, the schema then in the system prompt."""
        assert self.claude is not None
        system, messages = to_claude(input, instructions)
        kwargs: dict[str, Any] = {"model": model, "max_tokens": max_output_tokens, "messages": messages, "cache_control": {"type": "ephemeral"}}
        if claude_tools(tools):
            kwargs["tools"] = claude_tools(tools)
        config: dict[str, Any] = {}
        if effort in CLAUDE_EFFORT:
            kwargs["thinking"] = {"type": "adaptive", "display": "summarized"}
            config["effort"] = CLAUDE_EFFORT[effort]
        if text_format and text_format.get("type") == "json_schema":
            config["format"] = {"type": "json_schema", "schema": text_format["schema"]}

        async def call() -> Any:
            args = {**kwargs, **({"system": system} if system else {}), **({"output_config": config} if config else {})}
            async with self.claude.messages.stream(**args) as stream:  # type: ignore[union-attr]
                return await stream.get_final_message()

        async with _deadline(RESPOND_DEADLINE_S, f"{model}/messages"):
            try:
                msg = await self._retry(model, call)
            except anthropic.BadRequestError as e:
                if not config:
                    raise
                log.info("claude %s refused output_config %s (%s), asking without it", model, list(config), e.message[:200])
                if "format" in config:
                    system = (system + OPEN_JSON_RULES + json.dumps(config["format"]["schema"], ensure_ascii=False)).strip()
                config = {}
                msg = await self._retry(model, call)
        resp = from_claude(msg)
        tin, tout, cached = _usage(resp)
        searches = sum(1 for o in resp.output if (o.get("claude_block") or {}).get("type") == "server_tool_use")
        meter.add(model, pricing.token_cost(model, tin, cached, tout) + searches * pricing.WEB_SEARCH_PER_CALL, tin, tout, cached, purpose=purpose)
        return resp

    async def json(
        self,
        meter: CostMeter,
        *,
        model: str,
        system: str,
        content: list[dict[str, Any]],
        schema: dict[str, Any],
        name: str = "result",
        effort: str | None = "low",
        max_output_tokens: int = 10000,
        purpose: str | None = None,
        fallback: bool = True,
        deadline: float = JSON_DEADLINE_S,
    ) -> dict[str, Any]:
        """One-shot structured call (critic, intake, classification).
        Reasoning tokens count against max_output_tokens; a truncated answer is retried with less reasoning.
        An open-weights model that fails or answers nothing usable hands over to Spark (settings.model_fast),
        unless fallback=False: then the caller decides. `deadline`: seconds for the whole call, retries included."""
        purpose = purpose or name
        if self.open is not None and model == self.s.open_model:
            try:
                async with _deadline(deadline, f"{model}/chat/completions"):
                    out = await self._open_json(meter, model=model, system=system, content=content, schema=schema, name=name,
                                                max_output_tokens=max_output_tokens, purpose=purpose, effort=effort)
            except BudgetExceeded:
                raise
            except Exception as e:  # noqa: BLE001 - an open endpoint that is down or cold is not the job's failure
                if not fallback:
                    raise
                log.warning("open model %s failed on %s (%s: %s), falling back to %s", model, name, type(e).__name__, e, self.s.model_fast)
                out = {}
            if out or not fallback:
                return out
            model = self.s.model_fast
        async with _deadline(deadline, f"{model}/responses"):
            for attempt_effort in (effort, "minimal"):
                resp = await self.respond(
                    meter,
                    model=model,
                    instructions=system,
                    input=[{"type": "message", "role": "user", "content": content}],
                    text_format={"type": "json_schema", "name": name, "schema": schema},
                    effort=attempt_effort,
                    max_output_tokens=max_output_tokens,
                    cache_key=f"fw-{name}",
                    purpose=purpose,
                )
                text = resp.output_text or ""
                out = parse_json_object(text, schema.get("required"))
                if out is not None:
                    return out
                log.warning("structured call %s unparsable (status %s, %d chars), retrying", name, getattr(resp, "status", "?"), len(text))
        return {}

    async def _open_json(self, meter: CostMeter, *, model: str, system: str, content: list[dict[str, Any]], schema: dict[str, Any],
                         name: str, max_output_tokens: int, purpose: str | None = None, effort: str | None = None) -> dict[str, Any]:
        """Self-hosted open weights (Muse Glimmer / Spark Open behind vLLM, SGLang, llama.cpp or Baseten):
        Chat Completions is the common denominator of those servers. Baseten takes a json_schema response format for
        Muse Spark Open but does not enforce it, so the schema is spelled out in the prompt as well; the reasoning effort
        is sent explicitly (its default is xhigh); an answer without every required key counts as no answer."""
        meter.check(0.0)
        parts: list[dict[str, Any]] = []
        for c in content:
            if c.get("type") == "input_text":
                parts.append({"type": "text", "text": c["text"]})
            elif c.get("type") == "input_image":
                parts.append({"type": "image_url", "image_url": {"url": c["image_url"]}})
        # the provider's cap on images: the last ones (renders, the model over the photo) matter most, early photos go first
        images = [i for i, p in enumerate(parts) if p["type"] == "image_url"]
        if len(images) > OPEN_MAX_IMAGES:
            drop = set(images[:len(images) - OPEN_MAX_IMAGES])
            parts = [p for i, p in enumerate(parts) if i not in drop]
        required = schema.get("required") or ()
        prompt = system + OPEN_JSON_RULES + json.dumps(schema, ensure_ascii=False)

        def call(with_options: bool):
            kwargs: dict[str, Any] = {"model": model, "max_tokens": max(max_output_tokens, OPEN_MIN_TOKENS),
                                      "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": parts}]}
            if with_options:
                kwargs["response_format"] = {"type": "json_schema", "json_schema": {"name": name, "schema": schema, "strict": True}}
                kwargs["extra_body"] = {"reasoning_effort": OPEN_EFFORT.get(effort or "low", "low")}
            return lambda: self.open.chat.completions.with_raw_response.create(**kwargs)  # type: ignore[union-attr]

        try:
            resp = await self._retry(model, call(True), attempts=2)
        except APIStatusError as e:
            if e.status_code != 400:
                raise
            # a server without json_schema or reasoning_effort: the schema in the prompt is enough
            log.info("open model %s refused the request options for %s (%s), retrying without them", model, name, e.status_code)
            resp = await self._retry(model, call(False), attempts=2)
        tin, tout, cached = _usage(resp)
        meter.add(model, pricing.token_cost(model, tin, cached, tout), tin, tout, cached, purpose=purpose or name)
        # reasoning servers put their thinking in message.reasoning_content (not read) or inline as <think> blocks
        choice = resp.choices[0]
        text = choice.message.content or ""
        out = parse_json_object(text, required)
        missing = [k for k in required if k not in (out or {})]
        if out is None or missing:
            # why, so the next unusable answer explains itself: cut off while reasoning, keys of its own, or prose
            thought = getattr(choice.message, "reasoning_content", None) or getattr(choice.message, "reasoning", None) or ""
            log.warning("open model %s: no usable %s answer (finish %s, %d output tokens, %d chars of reasoning, missing %s): %r", model, name,
                        getattr(choice, "finish_reason", None), tout, len(str(thought)), missing or "every key", text[:2000])
            return {}
        return out

    async def search(self, meter: CostMeter, query: str, *, model: str | None = None, country: str | None = None) -> dict[str, Any]:
        """Web search grounding: returns answer text + cited sources."""
        tool: dict[str, Any] = {"type": "web_search", "search_context_size": "medium"}
        if country:
            tool["user_location"] = {"type": "approximate", "country": country}
        resp = await self.respond(
            meter,
            model=model or self.s.model_fast,
            input=[{"type": "message", "role": "user", "content": [{"type": "input_text", "text": query}]}],
            tools=[tool],
            include=["web_search_call.results"],
            effort="low",
            max_output_tokens=3000,
            purpose="search",
        )
        sources = []
        for item in resp.output or []:
            if getattr(item, "type", "") == "message":
                for c in getattr(item, "content", []) or []:
                    for a in getattr(c, "annotations", []) or []:
                        if getattr(a, "type", "") == "url_citation":
                            sources.append({"url": a.url, "title": getattr(a, "title", "")})
        return {"text": resp.output_text or "", "sources": sources}

    # ---------------------------------------------------------------- SAM
    async def sam(self, meter: CostMeter, image_data_url: str, prompt: str, *, include_confidence: bool = True, purpose: str | None = None) -> str:
        """Returns SAM's raw token text (decode with vision.sam)."""
        self._need_meta("Photo measuring (SAM 3.1)")
        meter.check(pricing.SAM_PER_IMAGE)
        kwargs = {
            "model": self.s.model_sam,
            "input": [{"type": "message", "role": "user", "content": [
                {"type": "input_text", "text": prompt},
                {"type": "input_image", "image_url": image_data_url},
            ]}],
            "metadata": {"mask_encoding": "one_bit", "include_confidence": "true" if include_confidence else "false"},
            "store": False,
        }
        resp = await self._retry(self.s.model_sam, lambda: self.oai.responses.with_raw_response.create(**kwargs))
        meter.add(self.s.model_sam, pricing.SAM_PER_IMAGE, purpose=purpose or _sam_purpose(prompt))
        return resp.output_text or ""

    async def sam_video(self, meter: CostMeter, file_id: str, prompt: str, frames_estimate: int) -> str:
        self._need_meta("Video measuring (SAM 3.1)")
        cost = max(frames_estimate, pricing.SAM_MIN_FRAMES) * pricing.SAM_PER_FRAME
        meter.check(cost)
        kwargs = {
            "model": self.s.model_sam,
            "input": [{"type": "message", "role": "user", "content": [
                {"type": "input_text", "text": prompt},
                {"type": "input_video", "file_id": file_id},
            ]}],
            "metadata": {"mask_encoding": "one_bit", "include_confidence": "true"},
            "store": False,
        }
        resp = await self._retry(self.s.model_sam, lambda: self.oai.responses.with_raw_response.create(**kwargs))
        meter.add(self.s.model_sam, cost, purpose=_sam_purpose(prompt))
        return resp.output_text or ""

    def _need_meta(self, what: str) -> None:
        if self.provider != "meta":
            raise Unsupported(f"{what} needs the Meta Model API: set META_API_KEY (this server runs on {self.provider})")

    async def upload(self, data: bytes, filename: str, mime: str) -> str:
        self._need_meta("Video upload")
        f = await self.oai.files.create(purpose="user_data", file=(filename, data, mime), expires_after={"anchor": "created_at", "seconds": 86400})
        return f.id

    # ---------------------------------------------------------------- images
    async def image(self, meter: CostMeter, prompt: str, *, images: list[str] | None = None, n: int = 1, size: str | None = None,
                    purpose: str | None = None) -> list[bytes]:
        meter.check(pricing.IMAGE_PER_IMAGE * n)
        if self.provider not in ("meta", "openai", "gemini") or not self.s.model_image:
            raise Unsupported(f"Image generation needs the Meta Model API, OpenAI or Gemini (this server runs on {self.provider})")
        if images and self.provider == "gemini":
            raise Unsupported("Image editing needs the Meta Model API or OpenAI (Gemini's OpenAI-compatible API only generates)")
        if images:
            body: dict[str, Any] = {"model": self.s.model_image, "prompt": prompt, "n": n, "images": [{"image_url": u} for u in images], "output_format": "png"}
            if size:
                body["size"] = size

            async def edit() -> dict[str, Any]:
                async with httpx.AsyncClient(timeout=META_TIMEOUT) as h:
                    r = await h.post(f"{self.s.llm_base_url.rstrip('/')}/images/edits", json=body, headers={"Authorization": f"Bearer {self.s.llm_key}"})
                    r.raise_for_status()
                    return r.json()

            data = (await self._retry(self.s.model_image, edit))["data"]
        else:
            kwargs: dict[str, Any] = {"model": self.s.model_image, "prompt": prompt, "n": n}
            kwargs.update({"response_format": "b64_json"} if self.provider == "gemini" else {"extra_body": {"output_format": "png"}})
            if size:
                kwargs["size"] = size
            resp = await self._retry(self.s.model_image, lambda: self.oai.images.with_raw_response.generate(**kwargs))
            data = [{"b64_json": d.b64_json} for d in resp.data]
        out = [base64.b64decode(d["b64_json"]) for d in data if d.get("b64_json")]
        purpose = purpose or ("edit" if images else "concept")
        for _ in out:
            meter.add(self.s.model_image, pricing.IMAGE_PER_IMAGE, purpose=purpose)
        return out

    # ---------------------------------------------------------------- voice
    async def transcribe(self, meter: CostMeter, wav: bytes, *, keywords: list[str] | None = None, languages: list[str] | None = None,
                         purpose: str | None = "voice") -> str:
        if self.provider != "meta":
            return await self._transcribe_other(meter, wav, keywords=keywords, languages=languages, purpose=purpose)
        req = {"model": self.s.model_voice, "audioEncoding": "WAV", "mode": "PUSH_TO_TALK"}
        if keywords:
            req["keywords"] = keywords
        if languages:
            req["languageBias"] = languages

        async def post() -> dict[str, Any]:
            async with httpx.AsyncClient(timeout=META_TIMEOUT) as h:
                r = await h.post(
                    f"{self.s.meta_base_url}/asr/transcribe",
                    headers={"Authorization": f"Bearer {self.s.meta_api_key}", "Accept": "application/json"},
                    files={"request": (None, json.dumps(req), "application/json"), "audio": ("audio.wav", wav, "audio/wav")},
                )
                r.raise_for_status()
                return r.json()

        data = await self._retry(self.s.model_voice, post)
        seconds = (data.get("audioDurationMs") or 0) / 1000
        meter.add(self.s.model_voice, seconds * pricing.VOICE_PER_SECOND, purpose=purpose)
        return data.get("transcript", "")


    async def _transcribe_other(self, meter: CostMeter, wav: bytes, *, keywords: list[str] | None, languages: list[str] | None,
                                purpose: str | None) -> str:
        """OpenAI: its transcription endpoint. Gemini and OpenRouter: a model that listens (Chat Completions input_audio).
        Claude and Hugging Face's router take no audio."""
        model = self.s.model_voice
        if self.provider not in ("openai", "gemini", "openrouter") or not model:
            raise Unsupported(f"Speech recognition needs the Meta Model API, OpenAI, Gemini or OpenRouter (this server runs on {self.provider})")
        hint = ("Vocabulary: " + ", ".join(keywords)) if keywords else ""
        if self.provider == "openai":
            kwargs: dict[str, Any] = {"model": model, "file": ("audio.wav", wav, "audio/wav")}
            if hint:
                kwargs["prompt"] = hint
            if languages:
                kwargs["language"] = languages[0][:2].lower()
            resp = await self._retry(model, lambda: self.oai.audio.transcriptions.with_raw_response.create(**kwargs))
            meter.add(model, _wav_seconds(wav) * pricing.OTHER_VOICE_PER_SECOND, purpose=purpose)
            return getattr(resp, "text", "") or ""
        content = [{"type": "text", "text": "Transcribe this recording word for word. Answer with the transcript only, nothing else. " + hint},
                   {"type": "input_audio", "input_audio": {"data": base64.b64encode(wav).decode(), "format": "wav"}}]
        raw = await self._retry(model, lambda: self.oai.chat.completions.with_raw_response.create(
            model=model, messages=[{"role": "user", "content": content}], max_tokens=4000))
        tin, tout, cached = _usage(raw)
        meter.add(model, pricing.token_cost(model, tin, cached, tout), tin, tout, cached, purpose=purpose)
        return (raw.choices[0].message.content or "").strip()


_client: MetaClient | None = None


def meta() -> MetaClient:
    global _client
    if _client is None:
        _client = MetaClient()
    return _client
