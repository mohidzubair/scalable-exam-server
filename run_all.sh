#!/usr/bin/env bash
# Reproduces every loopback experiment and the unit tests.
set -euo pipefail
cd "$(dirname "$0")"
ulimit -n 20000
python3 -m unittest discover -s tests -v
rm -rf results
python3 experiments/run.py ALL | tee results_log.txt
python3 experiments/make_charts.py
echo "Results in results/ and charts in results/charts/"
