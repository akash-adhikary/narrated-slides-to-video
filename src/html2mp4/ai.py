"""Calls to Claude, in one place: credentials, the model, refusal fallback, structured output and plain errors."""
import json

import anthropic

from html2mp4 import config

FALLBACK_BETA = "server-side-fallback-2026-07-01"     # with fallbacks="default": a declined request is retried server-side


class AIError(Exception):
    """A Claude call failed; the message is written for the person using the Studio."""


def available():
    return config.api_key_status()["set"]


def client(timeout=600):
    key = config.api_key()
    try:
        return anthropic.Anthropic(api_key=key, timeout=timeout, max_retries=2) if key else anthropic.Anthropic(timeout=timeout, max_retries=2)
    except anthropic.AnthropicError:
        raise AIError("No Anthropic API key is set. Add one in Settings.")


def structured(system, content, schema, effort="medium", max_tokens=32000, on_text=None, on_thinking=None, messages=None, tools=None, run_tool=None, rounds=None):
    """One request whose answer must match `schema`. Returns (data, usage).

    `on_text(text_so_far)` is called as the answer streams in, and `on_thinking(summary_so_far)` as Claude's thinking summary does
    (the summary is what Anthropic exposes of its reasoning; it is billed the same whether or not it is shown).
    `messages` replaces `content` for a multi-turn conversation. With `tools`, Claude may call them before it answers: each call goes to
    `run_tool(name, input)`, which returns (content, is_error); the usage returned is the sum of every request. Tools Anthropic runs itself (web search
    and web fetch) need nothing here: their results are already in Claude's answer, and a turn they pause is simply carried on."""
    if tools:
        msgs, total = list(messages or [{"role": "user", "content": content}]), None
        last = msgs[-1]["content"]; last = [{"type": "text", "text": last}] if isinstance(last, str) else list(last)
        msgs[-1] = {**msgs[-1], "content": [*last[:-1], {**last[-1], "cache_control": {"type": "ephemeral"}}]}                  # the rounds after the first reuse it
        for left in range(rounds or TOOL_ROUNDS, -1, -1):
            msg = _request(system, msgs, schema, effort, max_tokens, on_text, on_thinking, {"tools": tools, "tool_choice": {"type": "auto" if left else "none"}})
            total = _add(total, msg.usage); calls = [b for b in msg.content if b.type == "tool_use"]
            if getattr(msg, "stop_reason", None) == "pause_turn":                                    # a long web search: send it back as it is, and it carries on
                msgs += [{"role": "assistant", "content": msg.content}]; continue
            if not calls: return _answer(msg), total
            results = []
            for b in calls:
                out, bad = run_tool(b.name, b.input if isinstance(b.input, dict) else {}); results.append({"type": "tool_result", "tool_use_id": b.id, "content": out, **({"is_error": True} if bad else {})})
            msgs += [{"role": "assistant", "content": msg.content}, {"role": "user", "content": results}]
        raise AIError("The assistant kept checking without answering. Please ask again.")
    msg = _request(system, messages or [{"role": "user", "content": content}], schema, effort, max_tokens, on_text, on_thinking)
    return _answer(msg), msg.usage


TOOL_ROUNDS = 6


def _add(a, b):
    import types
    keys = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    out = types.SimpleNamespace(**{k: (getattr(a, k, 0) or 0) + (getattr(b, k, 0) or 0) for k in keys}); out.searches = searches(a) + searches(b); return out


def searches(usage):
    """Web searches a request made (they cost extra: $10 for 1,000)."""
    if usage is None: return 0
    if hasattr(usage, "searches"): return usage.searches
    s = getattr(usage, "server_tool_use", None); return int(getattr(s, "web_search_requests", 0) or 0) if s else 0


def _answer(msg):
    try: return json.loads("".join(b.text for b in msg.content if b.type == "text"))
    except ValueError: raise AIError("Claude's answer wasn't in the expected format. Try again.")


def _request(system, messages, schema, effort, max_tokens, on_text=None, on_thinking=None, extra=None):
    """One streamed request; returns the finished message, with every failure as a plain AIError."""
    c = client()
    try:
        with c.beta.messages.stream(
            model=config.DESIGN_MODEL, max_tokens=max_tokens,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}] if isinstance(system, str) else system,
            messages=messages, **(extra or {}),
            thinking={"type": "adaptive", "display": "summarized" if on_thinking else "omitted"},
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
            betas=[FALLBACK_BETA], fallbacks="default",
        ) as stream:
            so_far = ""
            for event in stream:
                if event.type == "text" and on_text:
                    so_far += event.text; on_text(so_far)
                elif event.type == "thinking" and on_thinking:
                    on_thinking(event.snapshot)
            msg = stream.get_final_message()
    except TypeError:          # the SDK found no credentials anywhere
        raise AIError("No Anthropic API key is set. Add one in Settings.")
    except anthropic.AuthenticationError:
        raise AIError("Anthropic didn't accept the API key. Check it in Settings.")
    except anthropic.PermissionDeniedError:
        raise AIError("The API key doesn't have access to the model used for designing slides.")
    except anthropic.RateLimitError:
        raise AIError("Anthropic's rate limit was reached. Wait a minute and try again.")
    except anthropic.APIConnectionError:
        raise AIError("Couldn't reach Anthropic. Check your internet connection.")
    except anthropic.APIStatusError as e:
        raise AIError(f"Anthropic returned an error ({e.status_code}). Try again in a moment.")
    if msg.stop_reason == "refusal":
        raise AIError("Claude declined this request. Try rewording the script.")
    if msg.stop_reason == "max_tokens":
        raise AIError("Claude's answer was cut off because it was too long. Try a shorter script.")
    try:
        from html2mp4 import usage
        usage.spend(cost(msg.usage))                                       # for Settings > Usage (Anthropic has no balance to ask)
    except Exception: pass                                                 # noqa: BLE001
    return msg


def cost(usage):
    """Approximate US$ for one call at Claude Opus 5.5 list prices ($4 in / $20 out per million tokens; cache reads $0.20)."""
    return (usage.input_tokens * 4 + (getattr(usage, "cache_creation_input_tokens", 0) or 0) * 5
            + (getattr(usage, "cache_read_input_tokens", 0) or 0) * 0.2 + usage.output_tokens * 20) / 1e6 + searches(usage) * 0.01
