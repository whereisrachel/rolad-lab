#!/bin/bash
# YGO Agent node on the Oracle servers, stage 1 (Dec 4): note this server's specs in the shared AI log (the hub's own
# data folder on this server), then wait for the next update of branch ygoai.
cd "$(dirname "$0")"
L=/home/ubuntu/rolad-lab/data/ygo/log.txt; mkdir -p "$(dirname $L)"
W="oracle-$(hostname | tr -cd 'A-Za-z0-9-' | cut -c1-20)"
S="arch $(uname -m), $(nproc) cores ($(lscpu | sed -n 's/^Model name: *//p' | head -1)), RAM $(free -m | awk '/Mem/{print $2" MB, avail "$7" MB"}'), disk free $(df -h /home | awk 'NR==2{print $4}'), $(lsb_release -ds 2>/dev/null), python $(python3 --version 2>&1 | cut -d' ' -f2), load $(cut -d' ' -f1-3 /proc/loadavg)"
echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $W: specs: $S" >> $L
echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $W: busiest: $(ps -eo pcpu,comm --sort=-pcpu | sed -n 2,5p | awk '{printf "%s %s%%; ", $2, $1}')" >> $L
sleep 3600
