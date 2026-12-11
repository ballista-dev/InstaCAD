# Overhaul dogfood models (2026-12-10)

Models built for `docs/research/overhaul-2026-12/`. They are evidence for the friction log, not polished examples.
Each one builds with InstaCAD 0.1.6. They are not in `tests/test_examples.py`.

| File | What | Known limits |
|---|---|---|
| `gear_train.py` | Three spur gears (12, 30, 20 teeth, module 1.5) on a plate with axle pins. The `turn` parameter turns all three in mesh | The measured tooth gap is 0.14 mm with `centre_extra` 0.4 (0.05 mm with 0.15). No InstaCAD check reports this gap |
| `rc_car.py` | Chassis, 4 wheels, 2 axles, MG996R steering servo, motor cradle, battery tray, 608 bearings | No steering linkage or drive gears. The motor and battery are envelopes with typed-in sizes. The chassis is 212 mm long |
| `watch_movement.py` | Simplified watch movement: barrel, centre, third, fourth and escape wheels, pallet fork, balance, hands | Schematic escapement. Tooth mesh phase is not solved, so `check_interference` reports 5 small overlaps (4 tooth pairs, and the escape wheel with the fork). Credits are in the file |
| `esp32_enclosure.py` | Case and lid for an ESP32 dev board with 4 M3 screws | Board size is nominal |
| `codex_phone_stand.py` | Written by Codex (`codex exec`, gpt-6-sol) in 1 min 57 s. Codex could not build it: the InstaCAD call was refused in `exec` mode | Built and looked at afterwards from Claude Code: one valid solid |
