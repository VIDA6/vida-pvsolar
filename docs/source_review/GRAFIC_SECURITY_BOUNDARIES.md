# Grafic / Report Studio Security Boundaries

Preserved rules:
- HTML/SVG text escaping
- no arbitrary external URL fetch during rendering
- no arbitrary filesystem path input
- bounded chart dimensions/data
- managed fonts only
- no JavaScript injection
- no invented engineering values
- no NOT_CHECKED -> PASS promotion
- no arbitrary font binaries

Report rendering is presentation-only and does not execute engineering calculations or shell commands.
