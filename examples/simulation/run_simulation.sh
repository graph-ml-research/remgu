#!/usr/bin/env bash
set -e

# 1. Run the simulation.
research simulation run \
    --seed 7 \
    --nodes-per-community 8 \
    --output results/simulation-result.json

# 2. Start the results dashboard.
research simulation dashboard results/simulation-result.json

# Open the address printed in the terminal in your browser.
# For example: http://127.0.0.1:8765/
# Keep this terminal window open while viewing the dashboard.
# Press Ctrl+C to stop the dashboard.