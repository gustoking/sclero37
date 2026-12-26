import contextlib
import json
import secrets
import socket
import subprocess
import tempfile
import time
from urllib.request import ProxyHandler, Request, build_opener


@contextlib.contextmanager
def local_model(cfg):
    client = build_opener(ProxyHandler({}))
    port = int(cfg["port"])
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", port))
    base = f"http://127.0.0.1:{port}"
    token = secrets.token_hex(32)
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
            "4096",
            "-t",
            "4",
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

            def generate(prompt):
                if proc.poll() is not None:
                    raise RuntimeError("Local model exited")
                req = Request(
                    base + "/completion",
                    json.dumps(
                        dict(
                            prompt=prompt,
                            n_predict=cfg["max_tokens"],
                            temperature=0,
                            seed=37,
                            stop=["<|im_end|>"],
                        )
                    ).encode(),
                    {
                        "Authorization": "Bearer " + token,
                        "Content-Type": "application/json",
                    },
                )
                with client.open(req, timeout=180) as r:
                    return json.load(r)["content"].strip()

            yield generate
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
