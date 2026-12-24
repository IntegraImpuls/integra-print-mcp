# Authorization

`scripts/make-client.sh` prints a token and its SHA-256. Store the token in the client. Store only the hash in `auth.json`.

Scopes are in [the security model](../security/model.md). A prepare scope cannot execute. An execute scope still needs a token that prepare issued.

Do not create a shared token for every assistant.
