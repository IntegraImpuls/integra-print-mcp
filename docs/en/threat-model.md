# Threat model

The asset is a print job: its raster, its copy count, and the fact of sending it.

The model is not a person. Chat text, `confirmed=true`, a code, and a phrase in a tool argument are not consent. Elicitation is a card from a client the server already trusts. The server cannot prove a human pressed a button inside an untrusted client.

The fallback and the paper-out record are browser pages. The confirm cookie and the accept cookie are HttpOnly and SameSite Strict, each scoped to one token. `X-Studio-Mcp` cannot confirm either page.

PDF bytes are untrusted. `pdfguard` rejects active names, encryption, and files over 8 MiB. Bytes inside a content stream are not treated as actions. The server does not fetch a URL, so a link in an argument is not a file the server retrieves.

The network peer is the trust boundary. There is no studio password. Default allow is loopback. Extra CIDRs are operator configuration, not a shipped office list.

File-backend behavior in this tree is VERIFIED. Resistance to a hostile public internet is UNSUPPORTED.

See [../security/model.md](../security/model.md).
