#!/bin/sh
# Demo: prove all 7 diagnoses on deliberately broken skills, in seconds.
# Run from anywhere: sh examples/demo/demo.sh
# No real skills, no real ~/.claude.json, no claude binary needed — the
# fixtures are synthetic and run from a fresh temp dir each time.
# Invoked via python3, so it works on a raw clone with no setup step.
cd "$(dirname "$0")/../.."
python3 claude-unknown-skill demo --all
