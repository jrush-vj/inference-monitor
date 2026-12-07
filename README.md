# inference-monitor

A terminal dashboard for local LLM inference. It watches the engine, the GPU, the CPU and the memory, and lays itself
out to fit what it finds. It supports **llama.cpp** (`llama-server`, with or without llama-swap) and the **Vibed Strata**
fork out of the box.

```
 Model: Qwen4-35B-A3B  UD-IQ4_XS  …gguf     GENERATING   Time: 19:01:18   Vibed Strata 0.1.60   up 0d 10h 46m
┌ LLM DETAILS ───────────┐┌ CPU CORES ──────────┐┌ GPU STATS ────────────────────────────────┐
│ tokens/s, context,      ││ ▏P0 ▏P1 ▏P2 ▏P3 ▏P4 ││ VRAM bar, expert cache, power, thermals    │
│ experts, speculative,   ││ ▏ 0%▏ 0%▏ 0%▏ 0%▏10% ││                                            │
│ launch arguments        ││ … square tiles …      │├ RAM STATS ────────────────────────────────┤
├ GRAPHS ─────────────────┴┴─────────────────────┬┴┬ LIVE TEXT ────────────────┬ API KEY (QR) ──┤
```

## What it shows

- **Speed and state**: decode tokens per second, the phase (reading prompt, generating, idle), context fill, KV cache.
- **Engine details**: launch arguments, speculative decoding (MTP) acceptance, expert-cache hit rate and slots (Vibed Strata),
  CPU-offloaded expert layers (llama.cpp).
- **CPU** as a square grid of tiles, one per thread, coloured by load. Performance and efficiency cores on Intel hybrid CPUs are
  labelled `P0 … E7`. Threads the engine is running on are marked.
- **GPU**: NVIDIA (through `nvidia-smi`) or AMD (through sysfs). VRAM split into weights and KV cache, power, clocks, fan, throttle reasons.
- **Memory**: how much of the model sits in the page cache, swap, memory pressure, SSD read rate, page faults.
- **Graphs** drawn with braille dots (a smooth filled area or a line), or blocks, or one-line sparklines.
- **Alerts** in the header: GPU too hot, SSD busy, the model does not fit the page cache, RAM pressure.
- **Model switching**: press `m`, pick a model, press Enter. Works with llama-swap, or with commands you configure.
- **API key QR code** (optional): scan it with your phone or your own app. Keys can rotate on a schedule through the optional gate.
  Press `q` to swap it for a decoy code (a rickroll by default), so a visitor who scans your screen gets that instead of your key.

## Install

Needs Python 3.11 or newer on Linux.

```bash
pipx install git+https://github.com/jrush-vj/inference-monitor
# or:  uv tool install git+https://github.com/jrush-vj/inference-monitor
imon doctor      # says what it found: CPU, GPU, engine, model switching
imon             # the dashboard. q quits.
```

There is nothing to configure for the common cases: start `llama-server` or the Vibed Strata server on the same machine and run `imon`.
For anything else, `imon init` writes an example config to `~/.config/inference-monitor/config.toml`
(see [docs/configuration.md](docs/configuration.md)).

## Keys

| Key | Action |
|---|---|
| `m` | Open the model popup. `↑` `↓` or `1`–`9` choose, `Enter` confirms, `Esc` cancels. |
| `q` | With the QR panel on: swap the real QR code for the decoy (and back). Otherwise: quit. |
| `Ctrl-C` | Quit. |

If a request is running when you confirm, the popup asks you to press Enter a second time, because switching stops it.

## Model switching

See [docs/model-switching.md](docs/model-switching.md). In short:

- **llama-swap**: found automatically, or set `[engine] swap_url`.
- **Vibed Strata** (and anything else): point `[switch] strata_config_dir` at a folder of the server's JSON configs and give a restart command.
- Other programs can open the popup with `imon control model-picker` (a local socket), for example from a hotkey daemon.

## Key rotation and live text (optional)

`imon gate` runs a small proxy in front of your engine. Clients use the gate's port with the current API key; the gate forwards to the
engine. The key rotates on a schedule (the old key keeps working for a grace period), the dashboard shows it as a QR code, and the gate
feeds the live-text panel with the streamed reply. See [docs/key-rotation.md](docs/key-rotation.md).

## Development

```bash
git clone https://github.com/jrush-vj/inference-monitor && cd inference-monitor
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest
imon --once --size 184x52   # draw one frame and exit
```

## Branches

`main` holds release-ready versions and is the only branch published here. Tags such as `v0.1.0` mark releases.

## Licence

Apache License 2.0. See [LICENSE](LICENSE).
