#!/usr/bin/env bash
# Demonstrate paper analysis using a public article URL and a configured DeepSeek key.
# Usage: DEEPSEEK_API_KEY=... bash examples/research_review_demo.sh https://example.org/paper.pdf
# A possible local UI address is http://127.0.0.1:8765/ (the actual port may differ).
set -euo pipefail

PAPER_URL="${1:-}"
if [[ -z "$PAPER_URL" ]]; then
  echo "Usage: DEEPSEEK_API_KEY=... $0 PAPER_URL" >&2
  exit 2
fi
if [[ -z "${DEEPSEEK_API_KEY:-}" ]]; then
  echo "DEEPSEEK_API_KEY must be set; the key is not stored or printed by this script." >&2
  exit 2
fi
if ! command -v research >/dev/null 2>&1; then
  echo "The 'research' command is not installed. Run: python -m pip install -e ." >&2
  exit 1
fi
python -c 'import remgu' || {
  echo "The Python package is not importable in this environment." >&2
  exit 1
}

echo "[1/5] Configure DeepSeek using the existing environment key"
research llm configure --provider deepseek --provider-type deepseek \
  --base-url https://api.deepseek.com --model deepseek-chat

echo "[2/5] Register the article and retrieve available metadata/text"
PAPER_ID="$(research add "$PAPER_URL" --visibility shared)"
echo "Registered paper: $PAPER_ID"

echo "[3/5] Run the single-pass paper analysis"
PROPOSAL_ID="$(research extract "$PAPER_ID" --provider deepseek)"
echo "Created review proposal: $PROPOSAL_ID"

echo "[4/5] Inspect the proposal before accepting any knowledge"
research proposal show "$PROPOSAL_ID"

echo "[5/5] Open the local Research UI; press Ctrl+C to stop the server"
research show --host 127.0.0.1 --port 8765
