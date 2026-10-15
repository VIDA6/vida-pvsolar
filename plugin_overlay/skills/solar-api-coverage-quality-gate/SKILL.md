---
name: solar-api-coverage-quality-gate
description: Probe Google Solar API coverage and imagery quality before using Google-derived roof geometry or shading in engineering.
---
# Solar API Coverage & Quality Gate

For each coordinate:
1. probe Building Insights with the intended quality level;
2. record returned imagery quality and imagery date;
3. if needed, probe a lower accepted quality level;
4. classify whether the source is suitable for screening, preliminary design or detailed geometry support.

Google Solar API imagery quality may be HIGH, MEDIUM or BASE.
Do not equate provider imagery quality with survey-grade accuracy.

Example internal classes:
- G1: source supports high-detail roof screening
- G2: moderate-detail preliminary geometry
- G3: basic screening only
- G4: no usable Solar API result

Always keep provider quality and engineering accuracy class separate.
