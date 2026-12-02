# Self-play loop

Best model: **value-v1.json** · next candidate: value-v2.json · rounds: 0

Each round (about every 4 hours, GitHub workflow selfplay.yml): fresh deals -> candidate vs best -> promote if > 2 SE -> retrain. Set "paused": true in state.json to stop.
