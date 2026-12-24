# Remote access

This release has no TLS and no web login. Safe remote use is your proxy: TLS, authentication, and a hop that you list in `INTEGRA_PRINT_ALLOW`.

Binding `0.0.0.0` without that proxy exposes an unauthenticated studio to every peer that can route to the port. Do not do that on a public interface.

`PRINT_PUBLIC_BASE` must be the URL a person can open for the confirmation page. Use a name you control, such as `https://print.example.com`.
