<p align="center">
  <img src="docs/assets/banner.svg" alt="inference-monitor: a terminal dashboard for local LLM inference" width="100%">
</p>

<p align="center">
  <a href="https://github.com/jrush-vj/inference-monitor/actions/workflows/ci.yml"><img src="https://github.com/jrush-vj/inference-monitor/actions/workflows/ci.yml/badge.svg" alt="tests"></a>
  <a href="https://github.com/jrush-vj/inference-monitor/releases"><img src="https://img.shields.io/github/v/release/jrush-vj/inference-monitor?color=7ee787" alt="latest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="Apache 2.0 licence"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-3776ab" alt="Python 3.11 or newer">
  <img src="https://img.shields.io/badge/platform-linux-lightgrey" alt="Linux">
  <a href="https://github.com/jrush-vj/inference-monitor/stargazers"><img src="https://img.shields.io/github/stars/jrush-vj/inference-monitor?style=social" alt="stars"></a>
</p>

<p align="center">
  <b>See what your local LLM is doing, in your terminal.</b><br>
  Speed, context, GPU, CPU, memory and the reply as it streams, laid out to fit your machine.<br>
  Works with <b>llama.cpp</b> and the <b>Vibed Strata</b> fork. Nothing to configure for the common case.
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#what-it-shows">Features</a> ·
  <a href="docs/configuration.md">Configuration</a> ·
  <a href="docs/model-switching.md">Model switching</a> ·
  <a href="docs/key-rotation.md">Key rotation and live text</a> ·
  <a href="CHANGELOG.md">Changelog</a> ·
  <a href="CONTRIBUTING.md">Contributing</a>
</p>

<p align="center">
  <img src="docs/assets/dashboard.svg" alt="The dashboard, drawn with sample data" width="100%"><br>
  <sub>The dashboard on a 184 × 52 terminal. Sample data, not a real machine.</sub>
</p>

## Why

Running a model on your own hardware means asking the same questions over and over. Is it reading the prompt or generating? How full is the context?
Why did decode speed halve? Is the model still in the page cache or is the SSD thrashing? `nvidia-smi` and `htop` answer a piece each.
`imon` puts the answers on one screen, and knows enough about the engine to explain them: expert-cache hit rate, speculative-decoding acceptance,
CPU-offloaded layers, launch arguments.

## What it shows

| Panel | Content |
|---|---|
| **Header** | Model, quantisation, state (reading prompt, generating, idle), engine and version, uptime, alerts. |
| **LLM details** | Decode speed in big digits, prompt progress, context fill, KV cache estimate, architecture, experts, speculative decoding, sampling, launch arguments, session totals. |
| **CPU cores** | A square grid of tiles, one per thread, coloured by load. Performance and efficiency cores on Intel hybrid CPUs are labelled `P0 … E7`. Threads the engine runs on are marked. |
| **GPU** | VRAM split into weights and KV cache, expert cache, power, clocks, fan, throttle reasons. NVIDIA through `nvidia-smi`, AMD through sysfs. |
| **RAM** | How much of the model sits in the page cache, swap, memory pressure, SSD read rate, page faults. |
| **Graphs** | Smooth braille area or line graphs (or blocks, or one-line sparklines) over 30 s, 2 min or 10 min. |
| **Live text** | The reply as it streams, reasoning and answer apart. Needs the [gate](docs/key-rotation.md). |
| **API key QR** | Optional. Scan your key and address with a phone. Press `q` to swap it for a decoy. |

It also **switches models** (`m`), draws **alerts** (GPU too hot, SSD busy, the model does not fit the page cache) and can run a small
**gate** in front of the engine that rotates API keys on a schedule.

## On real hardware

A Lenovo LOQ 15IRX9 (RTX 4060 8 GB) used as a home inference server, before and after. The key QR code is covered in the second photo.

<table>
  <tr>
    <td width="50%" align="center"><img src="docs/assets/lenovo-loq-before.jpg" alt="Before: a bare login prompt on the laptop screen"></td>
    <td width="50%" align="center"><img src="docs/assets/lenovo-loq-after.jpg" alt="After: inference-monitor full screen with the model loaded"></td>
  </tr>
  <tr>
    <td align="center"><b>Before</b><br><sub>A login prompt on a bare console. Nothing tells you what the model is doing.</sub></td>
    <td align="center"><b>After</b><br><sub><code>imon</code> full screen in a kitty terminal, with Qwen4-35B-A3B loaded.</sub></td>
  </tr>
</table>

## Supported

| | |
|---|---|
| **Engines** | [llama.cpp](https://github.com/ggml-org/llama.cpp) (`llama-server`, with or without [llama-swap](https://github.com/mostlygeek/llama-swap)), the [Vibed Strata](https://github.com/gebuzz-coder/Vibed-Strata-For-Gpu-Poor-) fork |
| **GPUs** | NVIDIA (tested). AMD through sysfs (written, not yet tested on real hardware). No GPU is fine. |
| **CPUs** | Any. Intel hybrid CPUs get performance and efficiency core labels. |
| **System** | Linux, Python 3.11 or newer. Windows and macOS are not supported. |

## Install

```bash
pipx install git+https://github.com/jrush-vj/inference-monitor
# or:  uv tool install git+https://github.com/jrush-vj/inference-monitor

imon doctor      # says what it found: CPU, GPU, engine, model switching
imon             # the dashboard
```

Start `llama-server` or the Vibed Strata server on the same machine and run `imon`. It finds the engine by itself.
For anything else, `imon init` writes an annotated config to `~/.config/inference-monitor/config.toml`
([all settings](docs/configuration.md)).

## Keys

| Key | Action |
|---|---|
| `m` | Open the model popup. `↑` `↓` or `1`–`9` choose, `Enter` confirms, `Esc` cancels. |
| `q` | With the QR panel on: swap the real QR code for the decoy, and back. Otherwise: quit. |
| `Ctrl-C` | Quit. |

## Model switching

Press `m`. With **llama-swap** the popup lists the models it serves. For everything else, list models and the command that makes each one
current. If a request is running, the popup asks you to press Enter twice, because switching stops it.
Details: [docs/model-switching.md](docs/model-switching.md). Other programs can open the popup with `imon control model-picker`.

## Key rotation, live text and the QR code

`imon gate` is an optional proxy in front of your engine. It checks an API key that **rotates on a schedule** (the old key keeps working for a grace
period), feeds the **live-text** panel from the streamed reply, and writes the current key where the dashboard can draw it as a **QR code**.
`auth = false` runs it as a keyless tap on localhost, only for the live text. Press `q` and the QR code becomes a decoy.
Details: [docs/key-rotation.md](docs/key-rotation.md).

## Configuration

Everything has a default. A few examples:

```toml
[display]
graph_style = "area"        # area | line | blocks | spark
cpu_tiles   = "auto"        # square tiles, or "strips"
chips       = ["engine", "uptime"]

[alerts]
rules = ["ssd", "cache", "hot"]

[qr]
enabled    = true
public_url = "http://192.168.1.20:8080"
key_file   = "~/.config/inference-monitor/api-key"
```

## How it works

```
  llama-server / Vibed Strata ──▶  engines/  ──┐
  /proc, /sys, nvidia-smi ──────▶  system.py ──┼──▶ monitor.py (1 s sampler, history) ──▶ ui.py (rich)
  imon gate (live text, keys) ──▶  live.json ──┘                       ▲
                                                       keys.py, control socket
```

Each engine has a small adapter that fills in one common state dictionary (`engines/base.py`), so panels never care which engine is running.
Adding an engine means writing one adapter. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Ideas

- [ ] AMD GPU testing on real hardware, Intel Arc
- [ ] Prometheus endpoint (`imon serve`) for Grafana users
- [ ] More engines: vLLM, Ollama
- [ ] A `--web` view of the same panels

Ideas and bug reports are welcome: [open an issue](https://github.com/jrush-vj/inference-monitor/issues/new/choose).

## Development

```bash
git clone https://github.com/jrush-vj/inference-monitor && cd inference-monitor
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest
imon --once --size 184x52     # draw one frame and exit
python tools/make_assets.py   # rebuild the banner and the screenshot
```

## Branches and releases

`main` holds release-ready versions and is the only branch published here. Releases are tagged (`v0.1.5`) and listed under
[Releases](https://github.com/jrush-vj/inference-monitor/releases).

## Acknowledgements

Built on [rich](https://github.com/Textualize/rich) and [segno](https://github.com/heuer/segno). Thanks to the llama.cpp and
llama-swap projects, and to the Vibed Strata fork for its `/metrics` endpoint.

## Licence

[Apache License 2.0](LICENSE).
