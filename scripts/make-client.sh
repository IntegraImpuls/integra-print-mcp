#!/bin/sh
# Print a new bearer token once, and the SHA-256 to store in auth.json.
# The token is not written to disk by this script.
set -eu
token=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
hash=$(printf '%s' "$token" | python3 -c 'import hashlib,sys; print(hashlib.sha256(sys.stdin.read().encode()).hexdigest())')
echo "Store this token outside the repository. It is shown once."
echo "token=$token"
echo "sha256=$hash"
echo "Put only the sha256 into the clients file. See examples/auth.json.example."
