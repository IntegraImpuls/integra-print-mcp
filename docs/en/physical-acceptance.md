# Physical acceptance

`print_physical_confirm` returns `accept_url`. It does not set `owner_verified`. It rejects `confirmed`, a phrase, and a copy count as tool arguments.

The human opens `/print/accept/<token>`. The cookie `vps_accept` is an HMAC of `accept:` plus the token. It is HttpOnly, SameSite Strict, and its path is only that token. A request that carries `X-Studio-Mcp` is rejected. The page says it does not send the job to a printer.

The human types the acceptance phrase on that page and enters how many copies actually came out. The page does not fill the phrase in. Zero copies are not stored as acceptance. Fewer copies than expected are a partial acceptance and do not set `paper_out_confirmed`. A full count sets `owner_verified` and does not print again.

File backend: VERIFIED. The page does not call a printer.
