# Label formats

| Id | Size | Dots | Example profile |
|---|---|---|---|
| `THERMO-ECO-100x50` | 100×50 mm | 800×400 | SPEED 4, DENSITY 8, SHIFT −9,17 |
| `THERMO-ECO-75x120` | 75×120 mm | 600×960 | SPEED 4, DENSITY 8, SHIFT 0,0 |

Factory comparison, not the example profile: SPEED 5, DENSITY 8, SHIFT 0,0, GAP assumed 3 mm.

`media_set` records which roll the operator installed. It does not read the gap sensor. A new label's size does not change the record. A mismatch blocks `print_prepare` with `print_block=roll`.
