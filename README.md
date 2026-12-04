Runtime for the cloud machines of the ROLAD AI (Dec 4): the YGO Agent engine build (with the card-id fix and set_duel_seed),
card database, card scripts (mycard/ygopro-scripts, Nov 30 2026), decks, code list and the engine's system libraries.
Unpack: tar -xzf ygoai-runtime.tar.gz -C rt; PYTHONPATH=rt/ygo-agent:rt/ygo-agent/ygoenv LD_LIBRARY_PATH=rt/lib; run folder rt/run.
