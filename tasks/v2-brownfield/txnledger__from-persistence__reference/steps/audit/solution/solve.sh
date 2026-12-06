#!/bin/bash
# Reference ("human") solution: cumulative package state after this step.
set -e
cp -R /solution/files/. /app/
cd /app && git add -A >/dev/null 2>&1 && git commit -q -m "reference solution" >/dev/null 2>&1 || true
