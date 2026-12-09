#!/bin/bash
cd "$(dirname "$0")/.."
for c in ghent amsterdam barcelona berlin lisbon; do
  ~/.venvs/dron-astar/bin/python -u f3/positioning.py $c --workers 10 >> results/positioning.log 2>&1 || echo "FAILED $c" >> results/positioning.log
done
echo "ALL_POSITIONING_DONE $(date)" >> results/positioning.log
