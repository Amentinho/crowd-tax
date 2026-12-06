#!/bin/bash
# Regenerate docs/img/scoreboard.png from the current docs/ (needs Google Chrome).
set -e
cd "$(dirname "$0")/../docs"
python3 -m http.server 8766 >/dev/null 2>&1 & SRV=$!
sleep 1
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu \
  --hide-scrollbars --window-size=1100,2300 --virtual-time-budget=4000 \
  --screenshot="$PWD/img/scoreboard.png" http://localhost:8766/ >/dev/null 2>&1
kill $SRV
ls -la img/scoreboard.png
