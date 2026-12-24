# Linux server

Use a normal server account, not root. Bind `127.0.0.1` until you have decided which CIDR may connect. Put environment in `/etc/integra-print/studio.env`, mode 600. Do not commit that file.

Physical printing needs the `lp` group for the service user, and only after you accept that the user can submit jobs. Do not add broad device permissions "just in case".
