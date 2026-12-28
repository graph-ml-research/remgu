#!/usr/bin/env bash
set -e

# Run from the repository root:
# bash examples/research_discovery/manage_papers.sh https://arxiv.org/abs/2501.00663

# 1. Add a scientific paper.
PAPER_ID=$(research add "$1")
echo "Added paper: $PAPER_ID"

# 2. Configure a local LLM (Ollama).
# Ollama must be running and llama3.1 must be installed.
research llm configure \
    --provider ollama \
    --provider-type ollama \
    --base-url http://localhost:11434 \
    --model llama3.1 \
    --task paper_extraction

# 3. Analyze the paper with the LLM.
# The result is a proposal, not an automatic ontology update.
PROPOSAL_ID=$(research extract "$PAPER_ID")
echo "Created proposal: $PROPOSAL_ID"

# 4. Review the extracted knowledge.
research proposal show "$PROPOSAL_ID"

# Copy the "payload" section into proposal-payload.yaml.
# Edit concepts, methods, claims, results and relations.
# Keep only the payload itself, without the outer proposal fields.
"${EDITOR:-vi}" proposal-payload.yaml

# 5. Save the reviewed changes and update the ontology.
research proposal edit "$PROPOSAL_ID" proposal-payload.yaml
research proposal accept "$PROPOSAL_ID" --reviewer student

# 6. Validate the ontology.
research knowledge check
research search "$(research proposal show "$PROPOSAL_ID" | head -n 1)"
