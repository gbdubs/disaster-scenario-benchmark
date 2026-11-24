"""Model endpoints: one interface over the ways a role can be played.

An endpoint is a dict stored in the workbench database:

    {"id": "ollama:gemma3:12b", "label": "gemma3 12b", "provider": "ollama", "model": "gemma3:12b",
     "base_url": "http://localhost:11434", "options": {"temperature": 0.3, "num_ctx": 16384, "think": false}}

Providers:
  ollama             local models through the Ollama HTTP API; supports JSON-schema constrained output
  openai             any OpenAI-compatible chat endpoint (llama.cpp server, LM Studio, vLLM, hosted APIs);
                     `api_key_env` names the environment variable holding the key, if one is needed
  anthropic          the Anthropic Messages API (ANTHROPIC_API_KEY, or `api_key_env`)
  claude_cli         the `claude` command-line tool, as the trial runner uses it
  codex_cli          the `codex` command-line tool (OpenAI models through a signed-in ChatGPT account, no API key).
                     It runs with a scratch CODEX_HOME that holds only a link to the real auth.json, so the user's
                     own Codex instructions, memories, skills and plugins never reach the model. options:
                     {"reasoning_effort": "low"}. Codex wraps every request in its own agent instructions; the
                     model is told not to use tools, and any tool use is reported as an error.
  gemini             the Gemini API (AI Studio key in GEMINI_API_KEY, or the file ~/.config/dsb/GEMINI_API_KEY). The key
                     goes in the x-goog-api-key header, never the URL. Interactive calls here; batch judging, at half
                     price, through dsb.workbench.gemini_batch. options: {"thinking_level": "medium"}
  agy_cli            Google's Antigravity CLI (`agy`): Gemini models (and others) through the signed-in account. Runs
                     in an empty scratch directory with slash commands off; schema-constrained output via
                     --json-schema. Antigravity adds its own agent instructions (about 9,000 input tokens) to every
                     call, and saves each call in the account's Antigravity conversation history.

Every call returns a `Reply` with the text, any reasoning the model exposed, token counts and latency, so
the workbench can record exactly what each role was shown and what it said.
"""
import dataclasses
import http.client
import json
import os
import subprocess
import threading
import time
import urllib.error
import urllib.request

DEFAULT_OLLAMA = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
if not DEFAULT_OLLAMA.startswith("http"):
    DEFAULT_OLLAMA = "http://" + DEFAULT_OLLAMA


@dataclasses.dataclass
class Reply:
    text: str
    thinking: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: int = 0
    replayed: bool = False      # a stored batch answer already recorded once; the caller should not record it again


class ProviderError(RuntimeError):
    replayed = False


class Stopped(Exception):
    """Work stopped on purpose (a cancelled run); not an error."""


class Deferred(Stopped):
    """The request was queued for a batch. The work resumes, by replaying it, once the batch is back."""


# Batch judging: while a hook is set for the current thread, chat() offers it every request first. The hook answers
# from stored batch results, queues the request and raises Deferred, or returns None to let the call go ahead.
_local = threading.local()


def set_hook(fn):
    _local.hook = fn


def set_context(**kw):
    """What the caller is doing (conversation, role), so a queued request can be traced back to it."""
    _local.context = kw


def context():
    return getattr(_local, "context", {}) or {}


_limits: dict[tuple, threading.Semaphore] = {}
_limits_lock = threading.Lock()


def _slot(endpoint):
    """Per-endpoint concurrency limit, so a run cannot queue a hundred requests on one local model."""
    key = (endpoint["id"], int(endpoint.get("max_concurrency") or 4))
    with _limits_lock:
        if key not in _limits:
            _limits[key] = threading.Semaphore(int(endpoint.get("max_concurrency") or 4))
        return _limits[key]


def _post(url, payload, headers=None, timeout=900):
    req = urllib.request.Request(url, method="POST", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise ProviderError(f"HTTP {e.code} from {url}: {e.read()[:300].decode(errors='replace')}") from e
    except urllib.error.URLError as e:
        raise ProviderError(f"cannot reach {url}: {e.reason}") from e
    except (http.client.HTTPException, ConnectionError, TimeoutError) as e:
        raise ProviderError(f"connection to {url} failed: {type(e).__name__}: {e}") from e


def chat(endpoint, system, messages, schema=None, timeout=900):
    """One completion. `messages` is [{"role": "user"|"assistant", "content": str}, ...]."""
    hook = getattr(_local, "hook", None)
    if hook is not None:
        r = hook(endpoint, system, messages, schema)
        if r is not None:
            return r
    with _slot(endpoint):
        t0 = time.monotonic()
        fn = {"ollama": _ollama, "openai": _openai, "anthropic": _anthropic, "claude_cli": _claude_cli,
              "codex_cli": _codex_cli, "agy_cli": _agy_cli, "gemini": _gemini}.get(endpoint["provider"])
        if fn is None:
            raise ProviderError(f"unknown provider {endpoint['provider']!r}")
        r = fn(endpoint, system, messages, schema, timeout)
        r.latency_ms = int((time.monotonic() - t0) * 1000)
        return r


def _ollama(ep, system, messages, schema, timeout):
    opts = dict(ep.get("options") or {})
    think = opts.pop("think", None)
    payload = {"model": ep["model"], "stream": False, "messages": [{"role": "system", "content": system}] + messages,
               "options": {"temperature": 0.3, "num_ctx": 16384, "num_predict": 6144, **opts}}
    if think is not None:
        payload["think"] = think
    if schema:
        payload["format"] = schema
    d = _post((ep.get("base_url") or DEFAULT_OLLAMA).rstrip("/") + "/api/chat", payload, timeout=timeout)
    m = d.get("message") or {}
    if d.get("done_reason") == "length":
        raise ProviderError(f"{ep['model']} hit the output limit ({d.get('eval_count')} tokens) without finishing")
    return Reply(text=m.get("content") or "", thinking=m.get("thinking") or "",
                 tokens_in=d.get("prompt_eval_count") or 0, tokens_out=d.get("eval_count") or 0)


SECRETS_DIR = os.environ.get("DSB_SECRETS_DIR") or os.path.expanduser("~/.config/dsb")


def _key(ep, default_env):
    """An API key from the environment variable the endpoint names, or else from a file of that name in
    ~/.config/dsb (DSB_SECRETS_DIR), so keys never need to be pasted anywhere or stored in the database."""
    env = ep.get("api_key_env") or default_env
    if not env:
        return ""
    if os.environ.get(env):
        return os.environ[env]
    path = os.path.join(SECRETS_DIR, env)
    return open(path).read().strip() if os.path.exists(path) else ""


def _openai(ep, system, messages, schema, timeout):
    opts = dict(ep.get("options") or {})
    opts.pop("think", None)
    opts.pop("num_ctx", None)
    payload = {"model": ep["model"], "messages": [{"role": "system", "content": system}] + messages, **opts}
    if schema:
        payload["response_format"] = {"type": "json_schema", "json_schema": {"name": "reply", "schema": schema}}
    key = _key(ep, None)
    d = _post(ep["base_url"].rstrip("/") + "/chat/completions", payload,
              headers={"Authorization": f"Bearer {key}"} if key else None, timeout=timeout)
    ch = (d.get("choices") or [{}])[0].get("message") or {}
    u = d.get("usage") or {}
    return Reply(text=ch.get("content") or "", thinking=ch.get("reasoning_content") or "",
                 tokens_in=u.get("prompt_tokens") or 0, tokens_out=u.get("completion_tokens") or 0)


def _anthropic(ep, system, messages, schema, timeout):
    opts = dict(ep.get("options") or {})
    for k in ("think", "num_ctx"):
        opts.pop(k, None)
    if schema:
        system += "\n\nReply with JSON matching this schema and nothing else:\n" + json.dumps(schema)
    payload = {"model": ep["model"], "system": system, "messages": messages, "max_tokens": opts.pop("max_tokens", 4096), **opts}
    d = _post((ep.get("base_url") or "https://api.anthropic.com").rstrip("/") + "/v1/messages", payload, timeout=timeout,
              headers={"x-api-key": _key(ep, "ANTHROPIC_API_KEY"), "anthropic-version": "2023-06-01"})
    text = "".join(b.get("text", "") for b in d.get("content") or [] if b.get("type") == "text")
    thinking = "".join(b.get("thinking", "") for b in d.get("content") or [] if b.get("type") == "thinking")
    u = d.get("usage") or {}
    return Reply(text=text, thinking=thinking, tokens_in=u.get("input_tokens") or 0, tokens_out=u.get("output_tokens") or 0)


def _claude_cli(ep, system, messages, schema, timeout):
    if schema:
        system += "\n\nReply with JSON matching this schema and nothing else:\n" + json.dumps(schema)
    prompt = "\n\n".join(f"{m['role'].upper()}:\n{m['content']}" for m in messages) if len(messages) > 1 else messages[0]["content"]
    cmd = ["claude", "-p", "--model", ep["model"], "--output-format", "json", "--system-prompt", system, "--tools", "",
           "--strict-mcp-config", "--no-session-persistence", "--exclude-dynamic-system-prompt-sections"]
    p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout, cwd="/tmp")
    try:
        d = json.loads(p.stdout)
    except json.JSONDecodeError as e:
        raise ProviderError(f"claude cli: {p.stderr[-300:] or p.stdout[-300:]}") from e
    if d.get("is_error"):
        raise ProviderError(f"claude cli: {(d.get('result') or '')[:300]}")
    u = d.get("usage") or {}
    return Reply(text=d.get("result") or "", tokens_in=u.get("input_tokens") or 0, tokens_out=u.get("output_tokens") or 0)


CODEX_SCRATCH = os.path.join(os.environ.get("TMPDIR", "/tmp"), "dsb-workbench-codex")


def _codex_home():
    """A CODEX_HOME with nothing but the user's credentials, so no personal configuration reaches the model."""
    home = os.path.join(CODEX_SCRATCH, "home")
    os.makedirs(home, exist_ok=True)
    real = os.path.join(os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex"), "auth.json")
    link = os.path.join(home, "auth.json")
    if not os.path.lexists(link) and os.path.exists(real):
        os.symlink(real, link)
    return home


def _codex_cli(ep, system, messages, schema, timeout):
    work = os.path.join(CODEX_SCRATCH, "work")
    os.makedirs(work, exist_ok=True)
    convo = "\n\n".join(f"{'ASSISTANT (you)' if m['role'] == 'assistant' else 'PERSON'}:\n{m['content']}" for m in messages)
    task = ("Write the assistant's next reply to the person. Output only the reply text."
            if not schema else "Reply with JSON matching this schema and nothing else:\n" + json.dumps(schema))
    prompt = ("SYSTEM INSTRUCTIONS FOR THIS CONVERSATION (follow them; do not use any tools, do not run commands, do not "
              f"browse; answer from your own knowledge only):\n{system}\n\nTHE CONVERSATION SO FAR:\n\n{convo}\n\n{task}")
    opts = ep.get("options") or {}
    out = os.path.join(work, f"out-{threading.get_ident()}-{time.time_ns()}.txt")
    cmd = ["codex", "exec", "-m", ep["model"], "-c", f'model_reasoning_effort="{opts.get("reasoning_effort", "low")}"',
           "-s", "read-only", "--skip-git-repo-check", "--ephemeral", "--json", "-o", out, "-"]
    p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, cwd=work, timeout=timeout,
                       env={**os.environ, "CODEX_HOME": _codex_home()})
    if p.returncode != 0 or not os.path.exists(out):
        raise ProviderError(f"codex exited {p.returncode}: {(p.stderr or p.stdout)[-400:]}")
    text = open(out).read()
    os.remove(out)
    usage, tools = {}, []
    for line in p.stdout.splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "turn.completed":
            usage = ev.get("usage") or {}
        item = ev.get("item") or {}
        if item.get("type") not in (None, "agent_message", "reasoning"):
            tools.append(item.get("type"))
    if tools:
        raise ProviderError(f"codex used tools ({', '.join(tools)}); the system under test must answer from its own knowledge")
    return Reply(text=text.strip(), tokens_in=usage.get("input_tokens") or 0,
                 tokens_out=(usage.get("output_tokens") or 0) + (usage.get("reasoning_output_tokens") or 0))


GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"


def gemini_request(system, messages, schema=None, options=None):
    """A GenerateContentRequest body (REST), shared by interactive calls and batch requests."""
    opts = options or {}
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]} for m in messages]}
    gen = {}
    if schema:
        # Gemini's own schema format, converted. In batch mode a raw JSON Schema (number enums, anyOf) is rejected as
        # an invalid argument, and one invalid request fails every request in the batch; responseJsonSchema is
        # accepted there but not enforced. responseSchema works and is followed, interactively and in batch.
        gen["responseMimeType"] = "application/json"
        gen["responseSchema"] = gemini_schema(schema)
    if opts.get("thinking_level"):
        gen["thinkingConfig"] = {"thinkingLevel": opts["thinking_level"]}
    if opts.get("temperature") is not None:
        gen["temperature"] = opts["temperature"]
    if gen:
        body["generationConfig"] = gen
    return body


def gemini_reply(d):
    """Text and token counts from a GenerateContentResponse. Billed output = candidates + thoughts."""
    cands = d.get("candidates") or []
    parts = ((cands[0].get("content") or {}).get("parts") or []) if cands else []
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    if not text and cands:
        raise ProviderError(f"gemini returned no text (finishReason {cands[0].get('finishReason')})")
    if not cands:
        raise ProviderError(f"gemini returned no candidates: {json.dumps(d.get('promptFeedback') or d)[:300]}")
    u = d.get("usageMetadata") or {}
    out = (u.get("candidatesTokenCount") or 0) + (u.get("thoughtsTokenCount") or 0)
    return Reply(text=text, tokens_in=u.get("promptTokenCount") or 0, tokens_out=out,
                 thinking=(f"[usage: prompt {u.get('promptTokenCount') or 0} (cached {u.get('cachedContentTokenCount') or 0}); "
                           f"output {u.get('candidatesTokenCount') or 0} + thinking {u.get('thoughtsTokenCount') or 0}]"))


def _gemini(ep, system, messages, schema, timeout):
    key = _key(ep, "GEMINI_API_KEY")
    if not key:
        raise ProviderError("no Gemini API key: set GEMINI_API_KEY or write it to ~/.config/dsb/GEMINI_API_KEY")
    url = f"{(ep.get('base_url') or GEMINI_BASE).rstrip('/')}/models/{ep['model']}:generateContent"
    return gemini_reply(_post(url, gemini_request(system, messages, schema, ep.get("options")), headers={"x-goog-api-key": key}, timeout=timeout))


def _agy_cli(ep, system, messages, schema, timeout):
    work = os.path.join(os.environ.get("TMPDIR", "/tmp"), "dsb-workbench-agy")
    os.makedirs(work, exist_ok=True)
    convo = "\n\n".join(m["content"] for m in messages) if len(messages) == 1 else \
        "\n\n".join(f"{m['role'].upper()}:\n{m['content']}" for m in messages)
    prompt = ("SYSTEM INSTRUCTIONS FOR THIS TASK (follow them exactly; do not use any tools, do not read or write files, do not "
              f"browse; answer from your own knowledge and the text below only):\n{system}\n\n{convo}")
    cmd = ["agy", "-p", prompt, "--model", ep["model"], "--output-format", "stream-json", "--disable-slash-commands"]
    if schema and (ep.get("options") or {}).get("enforce_schema", False):
        cmd += ["--json-schema", json.dumps(gemini_schema(schema))]
    elif schema:
        # Antigravity's own schema check often rejects valid answers and re-asks (each retry is paid for); asking for
        # the JSON in the prompt is cheaper, and the harness validates and retries anyway
        prompt += "\n\nReply with one JSON object only, matching this schema:\n" + json.dumps(gemini_schema(schema))
        cmd[2] = prompt
    p = subprocess.run(cmd, capture_output=True, text=True, cwd=work, timeout=timeout)
    result, steps, usage = None, [], {"input_tokens": 0, "output_tokens": 0, "thinking_tokens": 0, "cache_read_tokens": 0}
    for line in p.stdout.splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("event") == "result":
            result = ev.get("result") or {}
        su = ev.get("step_update") or {}
        if su.get("state") in ("DONE", "ERROR") and su.get("step_type"):
            steps.append((su["step_type"], su["state"]))
            for k in usage:
                usage[k] += (su.get("usage") or {}).get(k) or 0
    if result is None:
        raise ProviderError(f"agy exited {p.returncode} without a result: {(p.stderr or p.stdout)[-400:]}")
    if result.get("status") != "SUCCESS":
        raise ProviderError(f"agy: {result.get('status')}: {str(result.get('error') or result.get('response'))[:300]}")
    # Antigravity re-asks the model when its answer fails the schema (extra user_input/agent_response steps);
    # any other kind of step is a tool, which a judge must not use.
    tools = sorted({t for t, _ in steps if t not in ("user_input", "agent_response", "finish")})
    if tools:
        raise ProviderError(f"agy used tools ({', '.join(tools)}); a judge must answer from the text alone")
    text = json.dumps(result["structured_output"]) if result.get("structured_output") is not None else (result.get("response") or "")
    retries = sum(1 for t, _ in steps if t == "agent_response") - 1
    return Reply(text=text, tokens_in=usage["input_tokens"] + usage["cache_read_tokens"], tokens_out=usage["output_tokens"],
                 thinking=(f"[usage: input {usage['input_tokens']} uncached + {usage['cache_read_tokens']} cached; output {usage['output_tokens']} "
                           f"of which thinking {usage['thinking_tokens']}; schema retries {max(0, retries)}]"))


def gemini_schema(schema):
    """Gemini's structured output takes a subset of JSON Schema: enums must be strings. Number enums become plain
    numbers (the prompt states the allowed values), and anyOf over enums becomes one string enum."""
    if isinstance(schema, list):
        return [gemini_schema(x) for x in schema]
    if not isinstance(schema, dict):
        return schema
    if "anyOf" in schema:
        vals = [str(v) for alt in schema["anyOf"] for v in alt.get("enum") or []]
        if vals and all(alt.get("enum") for alt in schema["anyOf"]):
            return {"type": "string", "enum": vals}
        nonnull = [a for a in schema["anyOf"] if a.get("type") != "null"]
        return {**gemini_schema(nonnull[0]), "nullable": True} if nonnull else {"type": "string"}
    out = {k: gemini_schema(v) for k, v in schema.items()}
    if "enum" in out and any(not isinstance(v, str) for v in out["enum"]):
        out.pop("enum")
    return out


def ollama_models(base_url=None):
    """Models installed in the local Ollama, as [{"name", "size", "parameter_size", "family"}]."""
    url = (base_url or DEFAULT_OLLAMA).rstrip("/") + "/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            d = json.loads(r.read())
    except (urllib.error.URLError, TimeoutError, OSError):
        return []
    return [{"name": m["name"], "size": m.get("size"), "parameter_size": (m.get("details") or {}).get("parameter_size"),
             "family": (m.get("details") or {}).get("family")} for m in d.get("models") or []]
