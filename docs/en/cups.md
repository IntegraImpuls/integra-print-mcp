# CUPS

Install CUPS from your distribution. Add a queue in the CUPS web UI or with `lpadmin` yourself.

For the thermal printer, the device URI uses the `tsclp` backend from `backends/cups/tsclp`. Install that file as the CUPS backend `tsclp`, owned by root, executable by the CUPS backend user only. The backend writes the job once to the usblp node. It does not call `fsync` on the character device: that call returns `EINVAL` and is not a failed write.

For an A4 printer, use the vendor or Gutenprint driver your distribution ships. This repository does not include those binaries.

Set `STUDIO_TRANSPORT=cups` and `STUDIO_LP` to the `lp` binary only when the queues exist. Until then the studio refuses physical jobs.
