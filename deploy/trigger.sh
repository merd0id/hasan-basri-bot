#!/usr/bin/env bash
set -euo pipefail
[[ ${SSH_ORIGINAL_COMMAND:-} =~ ^[0-9a-f]{40}$ ]] || exit 2
exec /usr/bin/systemctl --no-ask-password start "hb-delivery@$SSH_ORIGINAL_COMMAND.service"
