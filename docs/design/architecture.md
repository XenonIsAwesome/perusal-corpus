# Architecture

Carrier events arrive at the ingest service, which normalises them and stores
one row per scan. The gateway reads those rows.

- ingest owns writes
- gateway owns reads
- the web page talks only to the gateway
