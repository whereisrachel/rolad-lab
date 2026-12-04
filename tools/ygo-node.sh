#!/bin/bash
# YGO Agent node on the Oracle servers (Dec 4). Kept tiny on purpose: it keeps ~/ygoai in sync with branch "ygoai" of the lab
# repo and runs node/run.sh from there (setup, night training, planning). Updates go to branch ygoai, never through this file.
export HOME=/home/ubuntu
D=$HOME/ygoai; R=https://github.com/whereisrachel/rolad-lab.git
while true; do
  if [ ! -d "$D/.git" ]; then rm -rf "$D"; git clone -q --depth 1 -b ygoai "$R" "$D" || { sleep 120; continue; }; fi
  git -C "$D" fetch -q --depth 1 origin ygoai && git -C "$D" reset -q --hard FETCH_HEAD
  if [ -f "$D/node/run.sh" ]; then bash "$D/node/run.sh"; else sleep 600; fi
  sleep 20
done
