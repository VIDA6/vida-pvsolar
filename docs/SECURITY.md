# Security

- Never commit API keys, service-account JSON, inverter passwords, serial-derived passwords, or cloud tokens.
- Put secrets in your hosting platform's environment variables.
- Set `VIDA_API_TOKEN` for a public backend.
- Restrict CORS when the consuming origin is known.
- Google Solar API keys should be restricted in Google Cloud to the required API and appropriate application/server restriction.
- The telemetry layer is read-only. No Modbus/MQTT write or inverter control endpoint is included.
- Do not expose local inverter LANs directly to the public internet for this backend.
