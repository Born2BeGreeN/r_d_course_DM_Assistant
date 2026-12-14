#!/usr/bin/env bash
# From repository root; Docker + Python 3.12.12 + uv 0.13.5 required.
set -euo pipefail
mkdir -p results/hw2/ci .cache/hw2-ollama
export HW2_CI_OUTPUT="${HW2_CI_OUTPUT:-$(mktemp -d results/hw2/ci/run-XXXXXXXX)}"
mkdir -p "$HW2_CI_OUTPUT"
touch "$HW2_CI_OUTPUT/start.marker"
exec > >(tee "$HW2_CI_OUTPUT/driver.log") 2>&1
service_id=''
cleanup() {
  local code=$?
  printf '%s\n' "$code" > "$HW2_CI_OUTPUT/process-exit.txt"
  if [[ -n "$service_id" ]]; then
    docker logs "$service_id" > "$HW2_CI_OUTPUT/ollama.log" 2>&1 || true
    docker inspect "$service_id" > "$HW2_CI_OUTPUT/container.json" 2>&1 || true
    docker rm -f "$service_id" >/dev/null 2>&1 || true
  fi
  python scripts/hw2-collect.py
  exit "$code"
}
trap cleanup EXIT
uv sync --project hw2 --locked --python 3.12.12
uv run --project hw2 --locked python -m unittest discover -s evals/hw2/ci_tests -q
timeout 1200 uv run --project hw2 --locked python -m evals.hw2.ci prepare
profile() { uv run --project hw2 --locked python -c 'import sys; from evals.hw2.ollama_profile import PROFILE; print(PROFILE[sys.argv[1]])' "$1"; }
image=$(profile ollama_image)
base_model=$(profile base_model)
model=$(profile model)
modelfile=$(profile modelfile)
timeout 600 docker pull "$image"
docker image inspect "$image" > "$HW2_CI_OUTPUT/image.json"
# CPU container: no GPU device, host port only on loopback, no paid credentials.
service_id=$(docker run -d --name hw2-ollama --cpus=4 --memory=6g \
  -p 127.0.0.1:11434:11434 \
  -e OLLAMA_HOST=0.0.0.0:11434 -e OLLAMA_MODELS=/models \
  -e OLLAMA_NO_CLOUD=1 -e OLLAMA_NUM_PARALLEL=1 -e OLLAMA_MAX_LOADED_MODELS=1 \
  -v "$PWD/.cache/hw2-ollama:/models" "$image")
ready=0
for attempt in $(seq 1 60); do
  if curl --fail --silent --max-time 2 http://127.0.0.1:11434/api/version > "$HW2_CI_OUTPUT/service-version.json"; then ready=1; break; fi
  sleep 2
done
test "$ready" = 1
timeout 900 docker exec "$service_id" ollama pull "$base_model"
docker cp "$modelfile" "$service_id:/tmp/HW2.Modelfile"
timeout 180 docker exec "$service_id" ollama create "$model" -f /tmp/HW2.Modelfile
uv run --project hw2 --locked python -m evals.hw2.ci profile
uv run --project hw2 --locked python -m evals.hw2.ci negative-test
timeout 5400 uv run --project hw2 --locked python -m evals.hw2.ci run
