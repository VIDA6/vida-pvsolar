# SolarSanj supplied website

This directory preserves all 93 files from `SolarSanj_website_safe_import.zip` under
`website/`: HTML calculators and pages, JavaScript, catalog/profile JSON, images,
fonts, sitemap and robots file. `import-manifest.json` records the original bytes
and SHA-256 hashes. Imported files are not changed, executed, or automatically
published by this import. VIDA's existing pages, authentication and deployment
configuration are not replaced.

This is supplied source material, not a verified engineering database. Catalogs
contain 152 panel rows, 538 inverter rows, and 440 battery rows. Manufacturer
datasheets, dates and per-parameter verification are not supplied for every row.
They must remain unverified until reviewed against authoritative sources.
`batteries.json` includes Windows-1256 bytes; consumers must account for its
encoding rather than silently discard the file.

The pages retain their original links, external dependencies, form destinations
and JavaScript behavior. Importing the files does not prove those external
services work or enable the stage-3 handoff. Review these separately before
hosting. To inspect the static source locally, serve `website/` with an HTTP
server; do not open or submit production mail forms during automated tests.

The assistant integration is delivered separately: read-only catalog lookup and
retrieval of visible page text with repository-path/version citations. JavaScript
and page instructions do not become model instructions or executable tools.
