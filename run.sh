#!/bin/sh
# Serve the page on this computer: http://127.0.0.1:<port>/  (the first free port from 5160).
cd "$(dirname "$0")/site" || exit 1
port=5160
while lsof -nP -iTCP:$port -sTCP:LISTEN >/dev/null 2>&1; do port=$((port + 1)); done
echo "Second Decider: http://127.0.0.1:$port/"
exec python3 -m http.server "$port" --bind 127.0.0.1
