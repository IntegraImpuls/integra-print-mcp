# Thermal printer

Verified device: TSC TE200, 203 dpi, direct thermal, 8 dots/mm.

The engine sends `SET RIBBON OFF`, `SIZE`, `DIRECTION`, `REFERENCE`, one `SHIFT`, a `BITMAP` and `PRINT 1,<copies>`. Gap detection commands are not sent as part of a normal job.

Install `backends/cups/tsclp` and a raw queue. Calibrate speed, density and shift on your own media. The numbers in `engine/formats.py` are examples from one printer.
