# Backup

The data directory (`STUDIO_DATA`, default `var/`) holds `studio.db`, uploaded images, user fonts and `session.key`. It is not part of the git tree.

Copy that directory while the service is stopped. Restore it to the same path, then start the service again. Do not copy a database from another organisation into a new install.

`session.key` signs the local session cookie. Replacing it signs everyone out. It is not a print permission.
