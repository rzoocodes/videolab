"""Shared text AI for VideoLab: Google Gemini (free tier, several keys) and a small local model through Ollama.

    from videolab import llm
    out = llm.json_reply(system, user, MyPydanticModel)        # Gemini first, then the local model; None if both fail
    text = llm.text_reply(system, user, providers=["local"])    # plain text, local only

Keys come from the environment or a `.env` file (this project's folder or its parent): GEMINI_1, GEMINI_2, ...
or GEMINI_API_KEY / GEMINI_API_KEYS (comma separated). Keys are never logged.

Every call has a hard timeout and returns None on failure, so callers can always fall back to something else.
A key or model that hits its free limit rests for a while and the next one is used.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

import requests

GEMINI_API = "https://generativelanguage.googleapis.com/v1beta/models"
# Flash-Lite answers in 1-2 s on the free tier and has the highest free limits; the full Flash models were often
# overloaded (503 / 10 s+) when tested, so they are not used for live work. Override with VIDEOLAB_GEMINI_MODELS.
GEMINI_MODELS = [m.strip() for m in os.environ.get("VIDEOLAB_GEMINI_MODELS",
                 "gemini-flash-lite-latest,gemini-3.5-flash-lite").split(",") if m.strip()]
OLLAMA = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
if not OLLAMA.startswith("http"):
    OLLAMA = "http://" + OLLAMA
LOCAL_MODEL = os.environ.get("VIDEOLAB_LOCAL_MODEL", "gemma3:4b")
# keep the local model light: small working memory, one request at a time, unload when idle
LOCAL_OPTIONS = {"num_ctx": 2048, "num_predict": 160, "temperature": 0.9}
LOCAL_KEEP_ALIVE = "5m"

_lock = threading.Lock()          # one local generation at a time
_rest: dict[str, float] = {}      # "key#model" or "local" -> time it may be used again
_turn = 0
WAIT_ON_LIMIT = False   # replays set this: wait out a per-minute limit instead of failing over
waited = 0.0            # seconds spent waiting on limits (replays leave this out of their timing)


def _dotenv() -> dict:
    out = {}
    here = Path(__file__).resolve().parent
    for d in (Path.cwd(), here.parent, here.parent.parent):
        f = d / ".env"
        if f.is_file():
            for k, v in re.findall(r'^\s*([A-Za-z0-9_]+)\s*=\s*["\']?([^"\'\n]*)["\']?\s*$', f.read_text(), re.M):
                out.setdefault(k, v.strip())
    return out


def gemini_keys() -> list[str]:
    env = {**_dotenv(), **os.environ}
    keys = [v for k, v in sorted(env.items()) if re.fullmatch(r"GEMINI_\d+", k) and v]
    for k in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        if env.get(k):
            keys.append(env[k])
    keys += [x.strip() for x in env.get("GEMINI_API_KEYS", "").split(",") if x.strip()]
    return list(dict.fromkeys(keys))


def local_ready(timeout: float = 1.5) -> bool:
    try:
        r = requests.get(f"{OLLAMA}/api/tags", timeout=timeout)
        return r.ok and any(m.get("name", "").startswith(LOCAL_MODEL.split(":")[0]) for m in r.json().get("models", []))
    except requests.RequestException:
        return False


def available() -> list[str]:
    return [p for p, ok in (("gemini", bool(gemini_keys())), ("local", local_ready())) if ok]


# ------------------------------------------------------------------ Gemini
def _schema(model_cls) -> dict:
    """Pydantic model -> the OpenAPI-style schema Gemini accepts (no $defs, titles or defaults)."""
    def clean(s):
        if isinstance(s, dict):
            return {k: clean(v) for k, v in s.items() if k not in ("title", "default", "$defs", "additionalProperties")}
        if isinstance(s, list):
            return [clean(x) for x in s]
        return s
    return clean(model_cls.model_json_schema())


def _gemini(system: str, user: str, schema: dict | None, timeout: float, temperature: float, log) -> str | None:
    global _turn
    keys = gemini_keys()
    if not keys:
        return None
    _turn += 1
    order = keys[_turn % len(keys):] + keys[:_turn % len(keys)]      # share the load between keys
    cfg = {"temperature": temperature, "maxOutputTokens": 1024, "thinkingConfig": {"thinkingLevel": "minimal"}}
    if schema:
        cfg |= {"responseMimeType": "application/json", "responseSchema": schema}
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}], "generationConfig": cfg}
    deadline = time.time() + timeout
    if WAIT_ON_LIMIT:
        global waited
        free_at = min((_rest.get(f"{k[-6:]}#{m}", 0) for m in GEMINI_MODELS for k in keys), default=0)
        pause = free_at - time.time()
        if 0 < pause <= 65:
            time.sleep(pause + 0.5)
            waited += pause + 0.5
            deadline = time.time() + timeout
    for model in GEMINI_MODELS:
        for i, key in enumerate(order):
            slot = f"{key[-6:]}#{model}"
            if _rest.get(slot, 0) > time.time():
                continue
            left = deadline - time.time()
            if left < 1:
                return None
            try:
                r = requests.post(f"{GEMINI_API}/{model}:generateContent", headers={"x-goog-api-key": key},
                                  json=body, timeout=left)
            except requests.RequestException:
                log(f"  ! Gemini: network error ({model})")
                return None
            if r.status_code == 429:                       # free limit: rest this key on this model
                daily = "PerDay" in r.text or "per day" in r.text.lower()
                _rest[slot] = time.time() + (3600 if daily else 60)
                log(f"  Gemini key {i + 1} at its {'daily' if daily else 'per-minute'} limit on {model}, trying the next")
                continue
            if r.status_code == 400 and "thinkingConfig" in body["generationConfig"]:
                body["generationConfig"].pop("thinkingConfig")         # a model without that thinking setting
                try:
                    r = requests.post(f"{GEMINI_API}/{model}:generateContent", headers={"x-goog-api-key": key},
                                      json=body, timeout=max(1, deadline - time.time()))
                except requests.RequestException:
                    return None
            if r.status_code == 503:                       # model overloaded: rest it on every key, try the next model
                for kk in keys:
                    _rest[f"{kk[-6:]}#{model}"] = time.time() + 30
                log(f"  Gemini {model} busy, trying the next model")
                break
            if not r.ok:
                log(f"  ! Gemini error {r.status_code} on {model}")
                _rest[slot] = time.time() + 20
                continue
            try:
                parts = r.json()["candidates"][0]["content"]["parts"]
                return "".join(p.get("text", "") for p in parts if not p.get("thought"))
            except (KeyError, IndexError, ValueError):
                log(f"  ! Gemini returned nothing ({model})")
                return None
    return None


# ------------------------------------------------------------------ local (Ollama)
def _local(system: str, user: str, schema: dict | None, timeout: float, temperature: float, log) -> str | None:
    if _rest.get("local", 0) > time.time():
        return None
    if not _lock.acquire(timeout=0.5):                    # busy with another line: don't queue up
        return None
    try:
        body = {"model": LOCAL_MODEL, "stream": False, "keep_alive": LOCAL_KEEP_ALIVE,
                "options": {**LOCAL_OPTIONS, "temperature": temperature},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if schema:
            body["format"] = schema
        r = requests.post(f"{OLLAMA}/api/chat", json=body, timeout=timeout)
        r.raise_for_status()
        return r.json().get("message", {}).get("content")
    except requests.Timeout:
        log(f"  local model slow (> {timeout:.0f}s), using the other line")
        return None
    except requests.RequestException:
        _rest["local"] = time.time() + 60                  # not running: check again in a minute
        return None
    finally:
        _lock.release()


def warm_local() -> None:
    """Load the local model in the background so the first real line isn't slow (loading takes ~5 s)."""
    def go():
        try:
            requests.post(f"{OLLAMA}/api/generate", json={"model": LOCAL_MODEL, "keep_alive": LOCAL_KEEP_ALIVE,
                                                          "options": LOCAL_OPTIONS}, timeout=60)
        except requests.RequestException:
            pass
    threading.Thread(target=go, daemon=True).start()


# ------------------------------------------------------------------ public
def text_reply(system: str, user: str, *, providers=("gemini", "local"), timeout: float = 10,
               local_timeout: float = 6, temperature: float = 0.9, log=lambda *_: None) -> tuple[str, str] | None:
    """(text, provider) from the first provider that answers, else None."""
    for p in providers:
        t = _gemini(system, user, None, timeout, temperature, log) if p == "gemini" else \
            _local(system, user, None, local_timeout, temperature, log) if p == "local" else None
        if t and t.strip():
            return t.strip(), p
    return None


def json_reply(system: str, user: str, model_cls, *, providers=("gemini", "local"), timeout: float = 10,
               local_timeout: float = 6, temperature: float = 0.9, local_system: str | None = None,
               log=lambda *_: None):
    """(parsed pydantic object, provider) from the first provider whose answer validates, else None.
    `local_system` lets a caller give the small local model a shorter, simpler prompt."""
    schema = _schema(model_cls)
    for p in providers:
        if p == "gemini":
            t = _gemini(system, user, schema, timeout, temperature, log)
        elif p == "local":
            t = _local(local_system or system, user, schema, local_timeout, temperature, log)
        else:
            continue
        if not t:
            continue
        try:
            return model_cls.model_validate_json(t), p
        except ValueError:
            m = re.search(r"\{.*\}", t, re.S)       # small models sometimes wrap the JSON in text
            try:
                if m:
                    return model_cls.model_validate(json.loads(m.group(0))), p
            except ValueError:
                pass
            log(f"  ! {p} returned an invalid answer")
    return None


# ------------------------------------------------------------------ long structured answers (scripts, plans)
LONG_MODELS = [m.strip() for m in os.environ.get("VIDEOLAB_GEMINI_LONG_MODELS",
               "gemini-flash-latest,gemini-flash-lite-latest").split(",") if m.strip()]


def json_long(system: str, user: str, model_cls, *, timeout: float = 240, log=print):
    """A big JSON answer (a whole video script) from the free Gemini keys, validated against `model_cls`.
    Used when Claude isn't available (no key or no credit). Returns the parsed object or None."""
    keys = gemini_keys()
    if not keys:
        return None
    try:
        schema = _schema(model_cls)
    except Exception:  # noqa: BLE001
        schema = None
    for model in LONG_MODELS:
        for i, key in enumerate(keys):
            for use_schema in ((True, False) if schema else (False,)):
                cfg = {"temperature": 0.7, "maxOutputTokens": 32000, "responseMimeType": "application/json"}
                if use_schema:
                    cfg["responseSchema"] = schema
                sys_txt = system if use_schema else system + "\n\nAnswer with ONE JSON object matching this JSON schema:\n" + \
                    json.dumps(model_cls.model_json_schema())
                body = {"systemInstruction": {"parts": [{"text": sys_txt}]},
                        "contents": [{"role": "user", "parts": [{"text": user}]}], "generationConfig": cfg}
                try:
                    r = requests.post(f"{GEMINI_API}/{model}:generateContent", headers={"x-goog-api-key": key},
                                      json=body, timeout=timeout)
                except requests.RequestException:
                    log(f"  ! Gemini: network error ({model})")
                    break
                if r.status_code == 429:
                    log(f"  Gemini key {i + 1} at its limit on {model}, trying the next")
                    break
                if r.status_code == 400 and use_schema:
                    continue                                 # schema too complex for Gemini: ask with it in the prompt
                if not r.ok:
                    log(f"  ! Gemini error {r.status_code} on {model}")
                    break
                try:
                    parts = r.json()["candidates"][0]["content"]["parts"]
                    t = "".join(p.get("text", "") for p in parts if not p.get("thought"))
                    return model_cls.model_validate_json(t)
                except (KeyError, IndexError, ValueError) as e:
                    m = re.search(r"\{.*\}", locals().get("t", "") or "", re.S)
                    try:
                        if m:
                            return model_cls.model_validate(json.loads(m.group(0)))
                    except ValueError:
                        pass
                    log(f"  ! Gemini's answer didn't fit the script format ({model}): {str(e)[:160]}")
                    continue
    return None
