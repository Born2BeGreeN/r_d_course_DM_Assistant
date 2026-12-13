#!/bin/sh
# Build stage only. A cold context contains the committed .keep file.
set -eu
step="$1"
if [ -f /public-wheels/.keep ] && [ ! -e /public-wheels/wheelhouse.json ]; then
    if [ "$step" = bootstrap ]; then
        python -m pip install --no-cache-dir --timeout 180 --retries 5 --no-deps uv==0.13.5
    else
        uv sync --project "$step" --locked --no-dev --no-install-project --python /usr/local/bin/python3.12
    fi
    exit 0
fi

test -f /public-wheels/wheelhouse.json || { echo "Incomplete public wheelhouse. Run hw4.deployment.wheels prepare." >&2; exit 1; }
export UV_OFFLINE=1 PIP_NO_INDEX=1 PIP_DISABLE_PIP_VERSION_CHECK=1
if [ "$step" = bootstrap ]; then
    printf '%s\n' 'uv==0.13.5 --hash=sha256:fa8d26e08e34c29c0c4e820cf3181757086d547240b4f4d31ff1d8bd810ca946' > /tmp/uv-bootstrap.txt
    python -m pip install --no-cache-dir --no-index --find-links=/public-wheels --no-deps --require-hashes -r /tmp/uv-bootstrap.txt
else
    # Resolve markers for this interpreter from the committed lock. pip checks the
    # hashes in uv's export independently of the host wheelhouse's own manifest.
    uv export --project "$step" --locked --offline --no-dev --no-emit-project --no-annotate \
        --format requirements.txt --output-file /tmp/locked-requirements.txt > /dev/null
    python -m venv "$step/.venv"
    "$step/.venv/bin/python" -m pip install --no-cache-dir --no-index --find-links=/public-wheels \
        --no-compile --no-deps --require-hashes -r /tmp/locked-requirements.txt
    uv sync --project "$step" --locked --offline --no-dev --no-install-project --python /usr/local/bin/python3.12
fi
