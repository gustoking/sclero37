import contextlib
import json
import re
import secrets
import socket
import subprocess
import tempfile
import time
from collections import Counter
from urllib.request import ProxyHandler, Request, build_opener

DEFAULT_STOPS = ["<|im_end|>", "<|endoftext|>", "<|im_start|>", "\n\n\n\n"]


def strip_think_tags(text):
    raw = text or ""
    had_leak = "<think>" in raw or "</think>" in raw
    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL)
    if "<think>" in cleaned:
        cleaned = cleaned.split("<think>", 1)[0]
    cleaned = cleaned.replace("</think>", "").strip()
    return cleaned, had_leak


def _norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", s.lower())).strip()


def detect_loop(text):
    if not text:
        return False, ""
    if "<think>" in text and "</think>" not in text:
        return True, "unclosed_think"
    cleaned, _ = strip_think_tags(text)
    if not cleaned:
        return True, "empty_after_think"
    if re.search(r"(\S)\1{11,}", cleaned):
        return True, "char_run"
    lines = [_norm(line) for line in cleaned.splitlines() if len(_norm(line)) >= 12]
    if lines:
        top_line, count = Counter(lines).most_common(1)[0]
        if count >= 3:
            return True, f"repeated_line:{top_line[:32]}"
    sents = [
        _norm(s)
        for s in re.split(r"(?<=[.!?])\s+|\n+", cleaned)
        if len(_norm(s)) >= 20
    ]
    if sents:
        for i in range(1, len(sents)):
            if sents[i] == sents[i - 1]:
                return True, f"adjacent_sentence:{sents[i][:32]}"
        top_sent, count = Counter(sents).most_common(1)[0]
        if count >= 3:
            return True, f"repeated_sentence:{top_sent[:32]}"
    words = re.findall(r"[a-z0-9]+", cleaned.lower())
    for n, threshold in ((6, 3), (4, 4)):
        if len(words) >= n * threshold:
            grams = Counter(tuple(words[i : i + n]) for i in range(len(words) - n + 1))
            top_gram, count = grams.most_common(1)[0]
            if count >= threshold:
                return True, f"repeated_{n}gram:{' '.join(top_gram)}"
    return False, ""


def trim_loop_tail(text):
    cleaned, _ = strip_think_tags(text)
    raw_sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", cleaned) if s.strip()]
    kept = []
    seen = set()
    for sent in raw_sents:
        key = _norm(sent)
        if len(key) >= 16 and key in seen:
            break
        if len(key) >= 16:
            seen.add(key)
        kept.append(sent)
    if kept:
        return " ".join(kept).strip()
    return cleaned[:400].strip()


def compute_cost_usd(prompt_tokens, completion_tokens, cfg):
    in_rate = float(cfg.get("input_cost_per_1m", 0.0))
    out_rate = float(cfg.get("output_cost_per_1m", 0.0))
    return round(
        (prompt_tokens * in_rate + completion_tokens * out_rate) / 1_000_000.0, 6
    )


def parse_completion_response(raw, cfg, elapsed_s):
    timings = raw.get("timings") or {}
    prompt_tokens = int(
        raw.get("tokens_evaluated")
        or timings.get("prompt_n")
        or 0
    )
    completion_tokens = int(
        raw.get("tokens_predicted")
        or timings.get("predicted_n")
        or 0
    )
    cached_tokens = int(raw.get("tokens_cached") or timings.get("cache_n") or 0)
    stop_type = raw.get("stop_type")
    if not stop_type:
        if raw.get("stopped_eos"):
            stop_type = "eos"
        elif raw.get("stopped_word"):
            stop_type = "word"
        elif raw.get("stopped_limit"):
            stop_type = "limit"
        else:
            stop_type = "unknown"
    tps = timings.get("predicted_per_second")
    if tps is None:
        tps = completion_tokens / elapsed_s if elapsed_s > 0 and completion_tokens else 0.0
    content = (raw.get("content") or "").strip()
    return {
        "raw_content": content,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "cached_tokens": cached_tokens,
        "total_tokens": prompt_tokens + completion_tokens,
        "seconds": round(elapsed_s, 2),
        "tokens_per_sec": round(float(tps), 2),
        "stop_type": str(stop_type),
        "cost_usd": compute_cost_usd(prompt_tokens, completion_tokens, cfg),
        "provider": cfg.get("provider", "local:llama.cpp"),
        "model": cfg.get("model", "unknown"),
    }


def guarded_generate(call_fn, prompt, cfg, max_tokens=None):
    """Run call_fn(payload) with anti-loop detection, one retry, and full token/cost accounting."""
    limit = int(max_tokens or cfg.get("max_tokens", 280))
    attempts = [
        {
            "prompt": prompt,
            "n_predict": limit,
            "temperature": float(cfg.get("temperature", 0.0)),
            "seed": int(cfg.get("seed", 37)),
            "repeat_penalty": float(cfg.get("repeat_penalty", 1.12)),
            "repeat_last_n": int(cfg.get("repeat_last_n", 128)),
            "presence_penalty": float(cfg.get("presence_penalty", 0.15)),
            "frequency_penalty": float(cfg.get("frequency_penalty", 0.15)),
            "stop": list(cfg.get("stop", DEFAULT_STOPS)),
        },
        {
            "prompt": prompt,
            "n_predict": limit,
            "temperature": 0.25,
            "top_p": 0.9,
            "seed": int(cfg.get("seed", 37)) + 1,
            "repeat_penalty": 1.22,
            "repeat_last_n": 192,
            "presence_penalty": 0.5,
            "frequency_penalty": 0.35,
            "stop": list(cfg.get("stop", DEFAULT_STOPS)),
        },
    ]
    total_prompt = 0
    total_completion = 0
    total_cached = 0
    total_seconds = 0.0
    last_parsed = None
    last_reason = ""
    loop_flag = False
    retries = 0

    for idx, payload in enumerate(attempts):
        t0 = time.monotonic()
        raw = call_fn(payload)
        elapsed = time.monotonic() - t0
        parsed = parse_completion_response(raw, cfg, elapsed)
        total_prompt += parsed["prompt_tokens"]
        total_completion += parsed["completion_tokens"]
        total_cached += parsed["cached_tokens"]
        total_seconds += elapsed
        last_parsed = parsed

        is_loop, reason = detect_loop(parsed["raw_content"])
        cleaned, had_think = strip_think_tags(parsed["raw_content"])
        if not is_loop and len(cleaned) >= 15:
            return {
                "text": cleaned,
                "prompt_tokens": total_prompt,
                "completion_tokens": total_completion,
                "cached_tokens": total_cached,
                "total_tokens": total_prompt + total_completion,
                "seconds": round(total_seconds, 2),
                "tokens_per_sec": parsed["tokens_per_sec"],
                "stop_type": parsed["stop_type"],
                "cost_usd": compute_cost_usd(total_prompt, total_completion, cfg),
                "provider": parsed["provider"],
                "model": parsed["model"],
                "loop_detected": False,
                "loop_reason": "think_stripped" if had_think else "",
                "retries": retries,
            }

        loop_flag = is_loop
        last_reason = reason or ("empty_output" if len(cleaned) < 15 else "")
        if idx + 1 < len(attempts):
            retries += 1

    # Fallback after retry: trim loop tail so pipeline never stalls or poisons downstream roles
    fallback_text = trim_loop_tail(last_parsed["raw_content"] if last_parsed else "")
    return {
        "text": fallback_text,
        "prompt_tokens": total_prompt,
        "completion_tokens": total_completion,
        "cached_tokens": total_cached,
        "total_tokens": total_prompt + total_completion,
        "seconds": round(total_seconds, 2),
        "tokens_per_sec": last_parsed["tokens_per_sec"] if last_parsed else 0.0,
        "stop_type": last_parsed["stop_type"] if last_parsed else "error",
        "cost_usd": compute_cost_usd(total_prompt, total_completion, cfg),
        "provider": last_parsed["provider"] if last_parsed else cfg.get("provider", "local:llama.cpp"),
        "model": last_parsed["model"] if last_parsed else cfg.get("model", "unknown"),
        "loop_detected": bool(loop_flag),
        "loop_reason": last_reason,
        "retries": retries,
    }


@contextlib.contextmanager
def local_model(cfg):
    client = build_opener(ProxyHandler({}))
    port = int(cfg["port"])
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", port))
    base = f"http://127.0.0.1:{port}"
    token = secrets.token_hex(32)
    req_timeout = int(cfg.get("request_timeout", 120))
    ctx_size = int(cfg.get("context_size", 4096))
    with tempfile.NamedTemporaryFile(dir="private", mode="w") as key:
        key.write(token + "\n")
        key.flush()
        args = [
            "/opt/homebrew/bin/llama-server",
            "-m",
            "models/" + cfg["model"],
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--api-key-file",
            key.name,
            "--no-webui",
            "--parallel",
            "1",
            "-c",
            str(ctx_size),
            "-t",
            str(int(cfg.get("threads", 4))),
            "--load-mode",
            "none",
        ]
        proc = subprocess.Popen(
            args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        try:
            for _ in range(300):
                if proc.poll() is not None:
                    raise RuntimeError("Local model stopped")
                try:
                    with client.open(base + "/health", timeout=2) as r:
                        if json.load(r)["status"] == "ok":
                            break
                except OSError:
                    pass
                time.sleep(1)
            else:
                raise TimeoutError("Model unavailable")

            def _call(payload):
                if proc.poll() is not None:
                    raise RuntimeError("Local model exited")
                req = Request(
                    base + "/completion",
                    json.dumps(payload).encode(),
                    {
                        "Authorization": "Bearer " + token,
                        "Content-Type": "application/json",
                    },
                )
                with client.open(req, timeout=req_timeout) as r:
                    return json.load(r)

            def generate(prompt, max_tokens=None):
                return guarded_generate(_call, prompt, cfg, max_tokens=max_tokens)

            yield generate
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
