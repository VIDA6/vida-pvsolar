# RC2 → v1.1.0-rc1 changeset

The v1.0.0-rc2 package remains the locked deployable engineering baseline.
This v1.1.0-rc1 candidate adds the professional-maturity governance layer.

Core PV/PV+BESS calculation engines, the original 21 MCP tool contracts and the
7 existing high-level MCP tools remain backward compatible. No MCP tool was
added for feature-count inflation.

New source modules / major additions:

- `app/platform/professional.py`: expanded professional workflow and verification controls.
- `app/platform/lifecycle_records.py`: controlled EPC lifecycle records.
- `app/platform/maturity_catalog.py`: exact 145 + 256 requirement catalogs.
- `tests/test_professional_maturity.py`: professional workflow verification.
- `tests/test_lifecycle_records.py`: lifecycle control verification.
- `tests/test_maturity_catalog.py`: 401-item completeness checks.
- `scripts/professional_audit.py`: burden-of-proof, status-boundary, secret and version audit.
- generated Master Engineering, Professional Maturity and implementation-proof matrices.

No production push, merge, deployment, URL mutation, credential change or
production-plugin change was performed.
