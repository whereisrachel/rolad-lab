Runtime for the cloud machines of the ROLAD AI (Dec 4): the YGO Agent engine build (with the card-id fix and set_duel_seed),
Dec 24: run/decks/final-br.ydk is v8.1 + a third Ash Blossom (53 Main / 15 Extra); the 52-card list is in branch ygoai, decks-archive/.
card database, card scripts (mycard/ygopro-scripts, Nov 30 2026), decks, code list and the engine's system libraries.
Unpack: tar -xzf ygoai-runtime.tar.gz -C rt; PYTHONPATH=rt/ygo-agent:rt/ygo-agent/ygoenv LD_LIBRARY_PATH=rt/lib; run folder rt/run.
