#!/usr/bin/env bash
# Configure the local Ollama model used by ReMgu.
# Start Ollama and run `ollama pull llama3.2` before this command.
# Run from the repository root: bash examples/knowledge/setup_llm.sh
research llm configure --provider local --provider-type ollama --base-url http://localhost:11434 --model llama3.2
