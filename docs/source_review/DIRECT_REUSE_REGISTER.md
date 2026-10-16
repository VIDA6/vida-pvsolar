# Direct Reuse Register

DIRECT_REUSE means use through an explicit pinned dependency/wrapper after compatibility/security review. It does not authorize copying donor internals into Vida Core.

| Source | Final class | Decision / purpose |
|---|---|---|
| pvanalytics | **DIRECT_REUSE** | Optional wrapper in app/services/pv_data_quality.py or app/platform/analytics.py delegating to the library, with feature flags and evidence metadata. |
| rdtools | **DIRECT_REUSE** | Optional advanced analytics wrapper, separate from core deterministic yield; expose model/version/data-quality evidence. |
