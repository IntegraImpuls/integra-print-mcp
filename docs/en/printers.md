# Printers

`tsc-te200` and `canon-mp495` are example profile ids carried from 1.3.0. They are not a certified device list.

An operator can add a printer in `STUDIO_DATA/printers.json`:

```json
{"printers":[{"id":"office-laser","name":"Office laser","kind":"document","queue":"Office-Laser"}]}
```

The id is lowercase letters, digits and hyphens. The queue is a CUPS name, not a path. The new id appears in `printers_list`. Its status is UNKNOWN. `document_prepare` and `print_prepare` still accept only the sample ids, so a configured printer is not a promise that a job will be sent.

| Path | Status |
|---|---|
| File backend, no printer | VERIFIED |
| CUPS queue | EXPERIMENTAL |
| USB raw TSPL | EXPERIMENTAL |
| Network printer | EXPERIMENTAL |
| TSPL generation used by the file backend | EXPERIMENTAL when a physical device is the target |

`media_set` records what the operator said is installed. It does not read a gap sensor and it does not print.

Example speed, density and shift values are examples from one calibration story. They are not factory defaults. Calibrate your own roll before any physical use.
