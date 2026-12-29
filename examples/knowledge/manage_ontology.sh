#!/usr/bin/env bash
set -e
# Check knowledge records, then preview available schema migrations.
# The migration command only previews changes unless explicitly asked to apply them.
# Run from the repository root: bash examples/knowledge/manage_ontology.sh
research knowledge check
research knowledge migrate
