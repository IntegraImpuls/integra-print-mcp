# Roadmap

This list is intent. Shipped behavior is in the changelog. Status words in the compatibility matrix are the only status words.

## 1.4.1 — Document import and batches

Shipped in this release candidate, with the status in [docs/en/compatibility.md](docs/en/compatibility.md):

- Client PDF bytes, structural checks, A4 text, one-consent batches, consent refresh, and a physical acceptance page.
- File transport for those flows is covered by tests in this tree.

## 1.5 — External document providers

## 1.5 — External document providers

- A provider interface.
- Separate adapters for ERP, CRM, archives and accounting systems.
- No adapter is bundled in 1.3.0.

## 1.6 — Extended printer support

- More thermal printers, after a device is actually tested.
- More CUPS setups.
- Operator-defined media profiles and a documented calibration procedure.

## 1.7 — MCP client experience

- More reliable image delivery to clients that support it.
- MCP Apps and an interactive preview where the client allows it.
- Native confirmation on clients that implement it. The browser page remains the fallback.

## 2.0 — Distributed printing

- Several print servers and sites.
- Printer groups, a richer role model, and central audit.

A version in this list is not a promise of a date.
