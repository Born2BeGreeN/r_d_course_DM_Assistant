"""Run the packaged HW4 app on loopback with real retrieval and disposable storage."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import secrets
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
MODEL = "qwen3-hw4-instruct:4b"
OLLAMA = "http://host.docker.internal:11434"


class DemoError(Exception):
    """Only fixed diagnostics, never raw HTTP bodies, command output or credentials."""


def check(ok, message):
    if not ok:
        raise DemoError(message)


@contextmanager
def live_app(campaign_key, human_key, image):
    project = "nell-demo-" + secrets.token_hex(8)
    owner = {"principal": project, "campaigns": ["A"]}
    assets = Path(os.getenv("HW4_PUBLIC_ASSET_DIR", ROOT / ".hw4-public-assets")).resolve()
    check((assets / "models").is_dir(), "missing HW4_PUBLIC_ASSET_DIR")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("COMPOSE_", "HW4_"))}
    env.update(HW4_PUBLIC_ASSET_DIR=str(assets), HW4_OLLAMA_MODEL=MODEL,
               HW4_OLLAMA_BASE_URL=OLLAMA, HW4_PERSIST_NOTES="1")

    with TemporaryDirectory(prefix=project) as temp:
        empty = Path(temp, "empty.env")
        empty.touch()
        spec = Path(temp, "compose.json")

        def compose(*args, file=spec, timeout=30):
            result = subprocess.run(
                ["docker", "compose", "-p", project, "--env-file", str(empty), "-f", str(file), *args],
                cwd=ROOT, env=env, capture_output=True, timeout=timeout,
            )
            check(result.returncode == 0, f"docker compose {args[0]} failed ({result.returncode})")
            return result.stdout

        # Resolve only the repository manifest. No .env, build, shared volume or published Redis.
        config = json.loads(compose("config", "--format", "json", file=ROOT / "compose.yaml"))
        api, redis = (config["services"][name] for name in ("api", "redis"))
        check(set(config["services"]) == {"api", "redis"}, "unexpected Compose services")
        api.pop("build")
        api["image"] = image
        api["ports"] = ["127.0.0.1::8000"]
        api["volumes"] = [{"type": "bind", "source": str(assets),
                           "target": "/opt/hw4-public-assets", "read_only": True}]
        api["tmpfs"] = ["/tmp:mode=1777", "/app/hw4/runtime:uid=10001,gid=10001,mode=0700",
                        "/app/data/hw2/indexes:uid=10001,gid=10001,mode=0700"]
        redis.pop("volumes")
        redis["tmpfs"] = ["/data"]
        config.pop("volumes")
        api["environment"]["HW4_API_KEYS_JSON"] = "${HW4_API_KEYS_JSON:?}"
        spec.write_text(json.dumps(config), encoding="utf-8")
        env["HW4_API_KEYS_JSON"] = json.dumps({
            campaign_key: owner, human_key: {**owner, "can_confirm": True}
        })

        def model_calls(trace):
            count = 0
            for line in compose("logs", "--no-color", "--no-log-prefix", "api").splitlines():
                if line.startswith(b"{") and trace.encode() in line:
                    span = json.loads(line)
                    if (span.get("trace_id") == trace and span.get("stage") == "model"
                            and span.get("provider") == "ollama" and span.get("provider_status") == 200
                            and span.get("outcome") == "ok"):
                        count += 1
            return count

        try:
            compose("up", "-d", "--no-build", "--pull", "never", "--wait",
                    "--wait-timeout", "240", timeout=270)
            port = compose("port", "api", "8000").decode().strip()
            check(port.startswith("127.0.0.1:") and port[10:].isdigit(), "unexpected port binding")
            models = json.loads(compose("exec", "-T", "api", "python", "-c",
                "from urllib.request import urlopen; print(urlopen('" + OLLAMA +
                "/api/tags',timeout=8).read().decode())"))["models"]
            check(any(m["name"] == MODEL and m.get("size", 0) > 1000000 and not m.get("remote_host")
                      for m in models), "local Ollama model missing")
            check(compose("exec", "-T", "redis", "redis-cli", "ping").strip() == b"PONG",
                  "isolated Redis unavailable")
            warmup = {"model": MODEL, "prompt": "", "stream": False, "keep_alive": "10m",
                      "options": {"num_ctx": int(api["environment"]["HW4_OLLAMA_CONTEXT"])}}
            reply = json.loads(compose("exec", "-T", "api", "python", "-c",
                "from urllib.request import urlopen; import sys; "
                "print(urlopen(sys.argv[1], sys.argv[2].encode(), timeout=150).read().decode())",
                OLLAMA + "/api/generate", json.dumps(warmup), timeout=165))
            check(reply.get("done") and reply.get("model") == MODEL, "Ollama warmup failed")
            print("Isolated Redis PONG, local Ollama warmup complete", flush=True)
            yield "http://" + port, model_calls
        finally:
            compose("down", "--timeout", "12", timeout=60)
