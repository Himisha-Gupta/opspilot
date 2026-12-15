#!/bin/bash
set -eu
cd "$(dirname "$0")"
old="$HOME/Downloads/OpsPilot"
if [ -x "$old/.venv/bin/python" ]; then
  py="$old/.venv/bin/python"
else
  python3.12 -m venv .venv
  py=.venv/bin/python
  "$py" -m pip install -r requirements.txt
fi
"$py" prepare.py "$HOME/Downloads/olist" "$old"
"$py" historical.py "$HOME/Downloads/olist"
read -r -s -p "Paste Gemini API key (hidden, Enter for local only): " GEMINI_API_KEY
echo
if [ -z "$GEMINI_API_KEY" ]; then echo "Offline mode. No API requests."; fi
export GEMINI_API_KEY
export ENABLE_GEMINI=1
export DB_PATH=planner.db
export APPROVAL_KEY="$("$py" -c 'import secrets;print(secrets.token_hex(16))')"
echo "Local approval key: $APPROVAL_KEY"
echo "Open http://127.0.0.1:8040"
exec "$py" -m uvicorn app:app --host 127.0.0.1 --port 8040
