#!/usr/bin/env bash
# Start the relay in the background with a log. It refuses to start a second one.
#   bash scripts/start_relay.sh claude   # Sonnet on the subscription; tutors' key only at the usage limit (run 3)
#   bash scripts/start_relay.sh tutor    # Sonnet on the tutors' OpenRouter key first; then free GLM; the subscription last (run 5)
set -u
cd "$(dirname "$0")/.."
if pgrep -f '^python -m harness.relay' > /dev/null; then echo "A relay is already running. Nothing started."; exit 1; fi
source .venv/bin/activate
set -a; source ~/.trp2-secrets.env > /dev/null 2>&1; set +a
export MODEL_PROVIDER=claude-cli MODEL_SMALL=sonnet MODEL_LARGE=sonnet
export CLAUDE_BIN=$(ls -d ~/.vscode-server/extensions/anthropic.claude-code-*-linux-x64/resources/native-binary/claude | sort -V | tail -n 1)
case "${1:-}" in
  claude) export TUTOR_FIRST=0 MODEL_TUTOR=anthropic/claude-sonnet-5.5 ;;
  tutor)  export TUTOR_FIRST=1 CLAUDE_LAST=1 MODEL_TUTOR=anthropic/claude-sonnet-5.5
          export MODEL_REASONING_IMPLEMENT=medium MODEL_REASONING_EXAMINE=medium ;;
  saver)  export TUTOR_FIRST=1 CLAUDE_LAST=1 MODEL_TUTOR=anthropic/claude-sonnet-5.5   # run 6: the key is almost empty
          export KEY_ROUNDS=1 MODEL_EXAMINE=large,small MODEL_ANALYSE=tutor,large,small ;;   # the free model may ask and code, not write the exam or the rules
  *) echo "Say which: claude, tutor or saver"; exit 1 ;;
esac
export BUILD_MAX_ROUNDS=7   # the practice on run 6's exam needed round 5 of 5: two spare rounds, used only if needed
# The key stops when it has spent 2.90 USD in total: ask OpenRouter what is already spent.
export TUTOR_BUDGET_USD=$(python scripts/key_left.py 2.90)
OUT=runs/relay-nohup-$(date +%Y-%m-%d-%H%M).out
setsid nohup python -m harness.relay > "$OUT" 2>&1 < /dev/null &
echo "Started ($1 first; budget for the key now: ${TUTOR_BUDGET_USD:-2.30} USD). Log: $OUT"
