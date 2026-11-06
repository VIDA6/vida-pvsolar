# Equipment discovery and SolarSanj sources

`equipment_search` keeps the existing registry, access and non-calculation quota
policy. No new provider, production setting or automatic catalog write is added.

Lookup order:
1. Existing local equipment database, including persisted specifications/sources.
2. Supplied SolarSanj JSON catalogs, read as unverified records with source file,
   row index, content version, original value and explicit unit conversion.
3. Existing `VIDA_AI_WEB_SEARCH=openai` hosted search when local results are
   unavailable/unverified/incomplete, or `freshness=current` is requested.

The web path uses the same server key/base URL/model and the existing adapter.
One search finds cited sources, prioritizing official manufacturer pages and
datasheets. At most three cited HTTPS HTML/text/PDF documents are read, without
redirects, with public-host checks, a 2 MB download bound and bounded extraction.
A second model request extracts structured candidates from those documents.
Only exact quoted evidence, cited source URLs, known fields/units and positive
finite numeric values are accepted. Ambiguous model variants and unsupported
values must remain absent. No automatic unit inference is performed on web data.

Exact quotations and document-level identity checks are conservative filters,
not proof of manufacturer authenticity or correct table-column interpretation.
Every web/imported candidate remains `UNVERIFIED`, `design_eligible=false` and
requires administrator review through the existing catalog governance process.
No new approval endpoint or silent insertion is introduced. No candidate is
automatically copied to a design input.

Technical specifications and commercial offers are separate. Offers lacking
explicit seller, currency, market, date and conditions are omitted. The read
timestamp is not a price-validity date or stock confirmation. Datasheet links
must come from actual search citations, not model-invented URLs.

Disabled web, unreadable/blocked sources, invalid structured output and provider
errors return explicit lookup states without invented equipment. Valid local
results are retained when web fails. Page/file contents never authorize a tool.

The imported HTML pages are retrieved as visible-text reference passages, with
repository path, SHA-256 version prefix and an unverified label. Their JavaScript
is neither executed by the assistant nor treated as a calculation engine.

## Validation

Run `python -m pytest -q tests/test_equipment_web_lookup.py` and the existing
equipment/orchestrator tests. Network-bound provider tests are separate and
skipped unless an authorized key and `VIDA_AI_WEB_SEARCH_LIVE=1` are supplied.
Never use a disclosed key from chat history. Production settings are unchanged.

Upstream hosted-search contract:
https://developers.openai.com/api/docs/guides/tools-web-search

