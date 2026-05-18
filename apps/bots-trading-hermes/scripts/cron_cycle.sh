#!/bin/bash
# Cron script — runs one engine cycle
# Called by Hermes cron job every 5-10 minutes

cd /Volumes/Almacen/Desarrollo/bots-trading-hermes

# Run the engine cycle
/opt/homebrew/bin/python3.11 run.py --mode cycle 2>&1

echo "---"
echo "Cycle completed at $(date)"
