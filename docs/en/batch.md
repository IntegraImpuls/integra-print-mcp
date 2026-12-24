# Batch

`print_batch_create` stores up to 12 layouts and 200 copies for one printer and one media size. `print_batch_prepare` issues one permission for the whole batch. The person confirms that one token. `print_batch_execute` does not print copies that were already handed off.

On the file backend the status is `ACCEPTED_FILE`. That is handoff to disk, not paper-out. `paper_out_confirmed` stays false until the acceptance page records every expected copy.

`print_consent_refresh` voids an expired token and issues a new one for the same jobs. The old token does not print. There is no extension without a new confirmation.

A second execute with the same outcome does not create more jobs. Two concurrent executes on the file backend still leave one set of copies.

File backend: VERIFIED. A physical batch: EXPERIMENTAL.
