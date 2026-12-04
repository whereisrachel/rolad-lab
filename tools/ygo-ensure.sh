#!/bin/bash
# Called by autoupdate.sh every 10 min (Dec 4): makes sure the always-on YGO Agent node service exists and runs.
# The service itself (tools/ygo-node.sh) keeps ~/ygoai in sync with branch ygoai and runs node/run.sh from there.
U=/etc/systemd/system/ygo-node.service
WANT='[Unit]
Description=YGO Agent node (night trainer / planner for the ROLAD AI)
After=network-online.target

[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu
ExecStart=/bin/bash /home/ubuntu/rolad-lab/tools/ygo-node.sh
Restart=always
RestartSec=60
KillMode=control-group
TimeoutStopSec=120

[Install]
WantedBy=multi-user.target'
if [ "$(cat $U 2>/dev/null)" != "$WANT" ]; then
  echo "$WANT" | sudo tee $U > /dev/null && sudo systemctl daemon-reload && sudo systemctl enable -q ygo-node && sudo systemctl restart ygo-node
  echo "$(date -Is) ygo-node service installed/updated"
fi
systemctl is-active -q ygo-node || { sudo systemctl start ygo-node; echo "$(date -Is) ygo-node started"; }
# the old line-library builder only gets what the AI leaves over
for p in $(pgrep -f 'libbuild.mjs|worker.mjs --hub' 2>/dev/null); do renice -n 19 -p $p > /dev/null 2>&1; done
exit 0
