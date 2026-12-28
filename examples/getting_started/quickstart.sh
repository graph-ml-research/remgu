#!/usr/bin/env bash
set -euo pipefail

# ReMgu CLI quickstart.
# Requirements:
#   - ReMgu installed in the active Python environment, or `research` on PATH.
#   - Run this script from the directory you want to use as the research workspace.
#
# The script creates a new active run in .research/. It does not start training
# or mark the run as reviewed. If another run is already active, `research new`
# will refuse to create a second one.

if ! command -v research >/dev/null 2>&1; then
    echo "Error: 'research' was not found. Install ReMgu with 'pip install remgu'." >&2
    exit 1
fi

echo "=== ReMgu version ==="
research --version

echo
echo "=== Create a research run ==="
research new \\
    --hypothesis "Check that the ReMgu CLI workflow is reproducible" \\
    --motivation-type new

echo
echo "=== Workspace status ==="
research status

echo
echo "=== Recent runs ==="
research previous --limit 5

echo
echo "Next: run your training code, inspect the results, then record your review:"
echo "  research finish RUN_ID --conclusion \"...\" --next-step \"...\""
