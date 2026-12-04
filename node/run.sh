#!/bin/bash
# YGO Agent node, stage 1 (Dec 4): report this server's specs to the shared log, then wait for the next update.
cd "$(dirname "$0")"
W="oracle-$(hostname | tr -cd 'A-Za-z0-9-' | cut -c1-20)"
S="arch $(uname -m), $(nproc) cores ($(lscpu | sed -n 's/^Model name: *//p' | head -1)), RAM $(free -m | awk '/Mem/{print $2" MB, avail "$7" MB"}'), disk free $(df -h /home | awk 'NR==2{print $4}'), $(lsb_release -ds 2>/dev/null), python $(python3 --version 2>&1 | cut -d' ' -f2), uv $(command -v uv >/dev/null && echo yes || echo no), load $(cut -d' ' -f1-3 /proc/loadavg)"
python3 hub.py log "$W" "specs: $S"
python3 hub.py log "$W" "busiest: $(ps -eo pcpu,comm --sort=-pcpu | sed -n 2,5p | awk '{printf "%s %s%%; ", $2, $1}')"
sleep 600
