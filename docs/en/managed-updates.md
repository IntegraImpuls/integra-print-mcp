# Managed releases (systemd)

This guide covers an optional operator-managed deployment using immutable release directories and a `current` symlink. It is a deployment supplement; the admin CLI is not included in the `v1.5.0` release archive. Install the separately reviewed CLI as a root-owned executable at `/usr/local/sbin/integra-print`, with its root-only configuration and operator-owned hooks. Do not run it directly against an unmanaged checkout or installation. The regular [upgrade guide](upgrade.md) remains the procedure for other deployments.

## Release flow

Keep one code source: `/opt/integra-print/releases/<release-id>/` contains the complete core tree at its top level, and `/opt/integra-print/current` points to the one selected directory. Configure systemd units to run code through `current`; keep the database, spool, authorization files, and other mutable state outside release directories. A staged release is not active until the symlink is switched.

`integra-print update --check` reports the latest stable GitHub release URL and archive SHA-256 from `SHA256SUMS`. Review that release and verify the digest through the approved operator process. Then run `integra-print update --dry-run --approve-sha256 HASH`; this checks the approved artifact, available disk space, active-job guard, and deployment preflight against a temporary extraction. Only after review, run `integra-print update --approve-sha256 HASH` to stage and activate the release. The CLI must fail closed when checks fail. It serializes operations with a lock, records history, stops configured services, repeats the active-job check, creates a backup, switches the link atomically, starts services, and runs health checks. A failed start or health check must restore the prior code link and restart the old release.

Use `rollback` to select the previous successfully activated release recorded by the CLI. Rollback restores code only. It must not restore or overwrite the database automatically. If a release requires a database migration, treat that as a separate reviewed change: the preflight hook must validate a copy of the database, the backup hook must create a separate backup, and the operator must define and verify any migration or data restore procedure. Never point a newer application at an incompatible schema; block activation when compatibility is uncertain.

## Hooks and confidentiality

The operator supplies deployment hooks for preflight, backup, active jobs, and health. Pass arguments as argv arrays without a shell. Preflight checks dependencies, configuration, and database compatibility on a copy. The active-job hook reports a boolean and must fail closed when it cannot determine job state. Backup writes outside the live data directory. Health checks the started services. Do not put credentials in hook arguments, command output, release manifests, history, or documentation. Keep `/etc/integra-print` and backups access-controlled; they may contain authorization material or customer data.

Keep the Studio and MCP services bound to loopback unless a separately reviewed access layer is configured. A direct stdio proxy may connect only to the loopback HTTP MCP endpoint; do not use it as a route to an arbitrary host or expose the endpoint publicly.

For backups and data recovery, see [backup](backup.md) and [restore](restore.md). For service setup, see [installation](installation.md).

## Operator contract

Use the [CLI](../../admin/integra-print) and adapt the [example configuration](../../admin/admin.example.json) before enabling it. Set the configuration file to root ownership and mode 0600 at `/etc/integra-print/admin.json`. Keep release directories and hook executables writable only by root. The runner passes `IP_RELEASE` (candidate), `IP_CURRENT` (link), `IP_DATA` and `IP_BACKUP` (backup parent). All hooks must exit successfully. Only the active job hook writes a single JSON object such as `{"active": false}` to stdout. Make a separate backup directory per invocation and verify restoration without starting services. The pip mode checks the runtime against requirements.txt. Debian mode requires a deployment-specific package and import check in preflight.

For initial staging use `sudo integra-print stage --archive FILE --sha256 HASH`. It prints a release path and leaves running services unchanged. Switch the service paths only after an isolated rehearsal, a tested backup and a queue check. Use `sudo integra-print version`, `status`, `doctor` and `backup` for routine checks. An archive hash from the same host detects corruption but is not a publisher signature.
