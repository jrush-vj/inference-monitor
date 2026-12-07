# Changelog

## 0.1.0

First release.

- Terminal dashboard for llama.cpp (`llama-server`, llama-swap) and the Vibed Strata fork, found automatically.
- Square CPU tiles with performance and efficiency core labels, braille graphs, GPU, RAM and engine panels.
- Alerts, model switching popup (`m`), optional gate with rotating API keys, key QR code and live text.
- `imon doctor`, `imon init`, `imon control`.

## 0.1.1

- The model popup marks the loaded model for command backends (`match` and `engine` keys).

## 0.1.2

- Shorter labels on the spare CPU tiles so nothing is cut off; the live-text hint points at the right page.

## 0.1.3

- The gate reads a request body before refusing it, so a refused client sees the 401 instead of a reset connection.

## 0.1.4

- Live text follows the stream on every redraw, not once a second.
- `[gate] auth = false`: a keyless gate that only taps the streamed text for the live panel.

## 0.1.5

- Decoy QR code: `q` swaps the real key code for a decoy (a rickroll GIF by default); `[qr] decoy_url`, `decoy_default`, `imon control toggle-decoy`. With the QR panel on, quit with Ctrl-C.
