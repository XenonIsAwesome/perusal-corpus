# Lanternfish

Lanternfish is an invented parcel-tracking service. Every file, name and number in
this tree is fake: it exists so that code-review tools have something to review.

* `engine/` Rust: the filter and diff engine
* `services/ingest/` Python: carrier event ingestion
* `web/` TypeScript and CSS: the tracking page
* `gateway/` Go: the public API
* `native/` C++: the label codec
* `proto/` Protocol Buffers

The Rust sources under `engine/` are copied from Perusal (MIT, see `LICENSE`).
