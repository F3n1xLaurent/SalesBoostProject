#!/usr/bin/env bash
# Run locally once. SSH asks for the server password in the user's terminal.
set -euo pipefail
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
log_public_key="${HOME}/.ssh/salesboost_prod_logs_ed25519.pub"
if [[ ! -f "$log_public_key" ]]; then
  echo 'Missing ~/.ssh/salesboost_prod_logs_ed25519.pub; create the dedicated key first.' >&2
  exit 1
fi
log_payload="$(mktemp "${TMPDIR:-/tmp}/salesboost-log-ssh.XXXXXX")"
chmod 0600 "$log_payload"
trap 'rm -f -- "$log_payload"' EXIT
python3 - "$script_dir/prod-log-reader.py" "$log_public_key" > "$log_payload" <<'PY'
import base64, shlex, sys
from pathlib import Path
parts=Path(sys.argv[2]).read_text().strip().split()
if len(parts)<2 or parts[0]!='ssh-ed25519':raise SystemExit('Expected an Ed25519 public key')
base64.b64decode(parts[1],validate=True)
key='restrict,command="/usr/local/sbin/salesboost-read-logs" '+parts[0]+' '+parts[1]+' salesboost-prod-logs'
source=base64.b64encode(Path(sys.argv[1]).read_bytes()).decode()
print('set -eu\ntest "$(id -u)" = 0\ntest -x /usr/bin/python3\ncommand -v docker >/dev/null')
print('auth_line='+shlex.quote(key))
print('key_blob='+shlex.quote(parts[1]))
print('''install -d -o root -g root -m 0700 /root/.ssh
touch /root/.ssh/authorized_keys
if grep -Fq -- "$key_blob" /root/.ssh/authorized_keys && ! grep -Fxq -- "$auth_line" /root/.ssh/authorized_keys; then
  echo 'This key already has different restrictions; nothing changed.' >&2
  exit 1
fi
temporary_reader=$(mktemp /usr/local/sbin/.salesboost-read-logs.XXXXXX)
trap 'rm -f -- "$temporary_reader"' EXIT''')
print("printf '%s' "+shlex.quote(source)+' | base64 -d > "$temporary_reader"')
print('''install -o root -g root -m 0755 "$temporary_reader" /usr/local/sbin/salesboost-read-logs
if ! grep -Fxq -- "$auth_line" /root/.ssh/authorized_keys; then
  printf '\\n%s\\n' "$auth_line" >> /root/.ssh/authorized_keys
fi
chown root:root /root/.ssh/authorized_keys
chmod 0600 /root/.ssh/authorized_keys
echo 'Restricted Salesboost log access installed; no SSH restart required.' ''')
PY
ssh -T -o StrictHostKeyChecking=yes -o ForwardAgent=no -o ClearAllForwardings=yes \
  root@app.salsa-sales.ru 'bash -se' < "$log_payload"
ssh -T salesboost-prod-logs health
