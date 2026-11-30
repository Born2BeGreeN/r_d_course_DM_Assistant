#!/usr/bin/env bash
# From repository root; Docker + Python 3.12.12 + uv 0.13.5 required.
set -euo pipefail
mkdir -p results/hw2/ci .cache/hw2-ollama
touch results/hw2/ci/start.marker
exec > >(tee results/hw2/ci/driver.log) 2>&1
trap 'code=$?; printf "%s\n" "$code" > results/hw2/ci/process-exit.txt; docker logs hw2-ollama > results/hw2/ci/ollama.log 2>&1 || true; python scripts/hw2-collect.py; docker rm -f hw2-ollama >/dev/null 2>&1 || true; exit "$code"' EXIT
uv sync --project hw2 --locked --python 3.12.12
uv run --project hw2 --locked python -m unittest discover -s evals/hw2/ci_tests -q
timeout 1200 uv run --project hw2 --locked python -m evals.hw2.ci prepare
image=$(uv run --project hw2 --locked python -c 'from evals.hw2.ci import PROFILE; print(PROFILE["ollama_image"])')
timeout 600 docker pull "$image"
docker image inspect "$image" > results/hw2/ci/image.json
# CPU container: no GPU device, host port only on loopback, no paid credentials.
docker run -d --name hw2-ollama --cpus=4 --memory=6g \
  -p 127.0.0.1:11434:11434 \
  -e OLLAMA_HOST=0.0.0.0:11434 -e OLLAMA_MODELS=/models \
  -e OLLAMA_NO_CLOUD=1 -e OLLAMA_NUM_PARALLEL=1 -e OLLAMA_MAX_LOADED_MODELS=1 \
  -v "$PWD/.cache/hw2-ollama:/models" "$image"
ready=0
for attempt in $(seq 1 60); do
  if curl --fail --silent --max-time 2 http://127.0.0.1:11434/api/version > results/hw2/ci/service-version.json; then ready=1; break; fi
  sleep 2
done
test "$ready" = 1
timeout 900 docker exec hw2-ollama ollama pull qwen2.5:3b
uv run --project hw2 --locked python -m evals.hw2.ci profile
uv run --project hw2 --locked python -m evals.hw2.ci negative-test
timeout 5400 uv run --project hw2 --locked python -m evals.hw2.ci run
