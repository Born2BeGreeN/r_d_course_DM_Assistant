#!/usr/bin/env bash
# Run after all three environments have been installed with uv sync --locked.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ $# == 0 ]]; then
    # Preserve the runner's ownership and drop privileges before importing any application code.
    exec sudo unshare --net -- setpriv --reuid "$(id -u)" --regid "$(id -g)" \
        --init-groups --no-new-privs bash scripts/hw4-ci-offline.sh --isolated
fi
[[ $# == 1 && $1 == --isolated ]] || exit 2
if awk -F: 'NR>2 && $1 !~ /^[[:space:]]*lo$/ {exit 1}' /proc/net/dev; then
    echo 'Offline test namespace has only the loopback interface.'
else
    echo 'An isolated network namespace is required.' >&2
    exit 2
fi
audit=$(mktemp)
trap 'rm -f -- "$audit"' EXIT
status=0
# -f follows stdio MCP, HW2 Python and all native descendants. -s 0 omits payloads.
strace -f -qq -s 0 -e trace=connect,sendto,sendmsg,sendmmsg -o "$audit" \
    hw4/.venv/bin/python -m evals.hw4.ci_offline || status=$?
if grep -Eq 'sa_family=AF_INET6?[,}]' "$audit"; then
    echo 'HW4 offline suite attempted an IP connection or datagram.' >&2
    exit 1
fi
exit "$status"
