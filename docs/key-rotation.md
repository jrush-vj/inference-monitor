# Key rotation and live text: `imon gate`

The gate is a small proxy that sits in front of your engine.

```
client ──(current key)──▶ gate :8100 ──▶ engine :8080
```

- Clients send `Authorization: Bearer <key>` to the gate's port. Requests without a valid key get a `401`.
- The key rotates at a time of day you choose. The previous key keeps working for a grace period, so a client does not break at midnight.
- The current key is written to a state file readable only by you. The dashboard reads it to draw the QR code.
- The gate copies the streamed text of chat completions into a live file, which fills the dashboard's live-text panel.
- The client's key is not passed on to the engine.

```toml
[gate]
listen = "0.0.0.0:8100"
upstream = "http://127.0.0.1:8080"
rotate_at = "00:00"
grace_minutes = 60
state_file = "~/.local/state/inference-monitor/keys.json"
live_file = "~/.local/state/inference-monitor/live.json"

[qr]
enabled = true
payload = "url-key"
```

Run it with `imon gate`, for example as a systemd user service (see `examples/imon-gate.service`). Open the firewall for the gate's port only,
and keep the engine's own port on localhost.

## Notes

- Without the gate you can still show a QR code for a fixed key with `[qr] key_file`.
- The gate does not change the traffic; it does not log prompts or replies. The live file keeps the last 6000 characters of the current reply.
- It is a convenience for a home network, not a replacement for TLS. Put it behind your own HTTPS if you expose it beyond your LAN.

## Live text only (no keys)

To get the live-text panel without any key handling, run the gate on localhost with `auth = false`, and point your chat front end at it:

```toml
[gate]
auth = false
listen = "127.0.0.1:8096"
upstream = "http://127.0.0.1:8080"
live_file = "~/.local/state/inference-monitor/live.json"
```

Requests then pass through unchanged and the dashboard shows the reply as it streams. Only clients that use the gate's port feed the panel.
