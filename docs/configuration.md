# Configuration

The config file is TOML at `~/.config/inference-monitor/config.toml` (or `$XDG_CONFIG_HOME/inference-monitor/config.toml`,
or the path in `$INFERENCE_MONITOR_CONFIG`, or `--config PATH`). Every setting has a default, and a missing file is fine.
`imon init` writes an annotated example.

## `[engine]`

| Key | Default | Meaning |
|---|---|---|
| `kind` | `"auto"` | `auto`, `llamacpp` or `strata`. Auto tries the Vibed Strata server, then `llama-server`. |
| `url` | `""` | Base URL of the engine's HTTP server. Empty means look at the ports in `candidates`. |
| `candidates` | `[8080, 8081, 8090, 8091, 8092, 8095, 8000, 10101]` | Local ports to probe. |
| `swap_url` | `""` | llama-swap base URL. Empty means probe the candidates. |
| `api_key_file` | `""` | A file holding the key llama-swap expects (the last word of the file is used). Only needed for model switching. |

llama.cpp is found by looking for a running `llama-server` process, which also gives the launch arguments. For a `llama-server` on
another machine set `url`; you lose the launch arguments and the process memory numbers.

## `[display]`

| Key | Default | Meaning |
|---|---|---|
| `accent` | `"green"` | `green`, `amber`, `cyan` or `red`. |
| `cpu_tiles` | `"auto"` | `auto` makes the smallest square grid that fits; `strips` draws one wide strip per core. |
| `cpu_colours` | `"status"` | Tile colours: `status` (green, amber, red by load), `heat` (a ramp) or `pe` (amber performance, teal efficiency cores). |
| `cpu_spare` | `["avg","power","freq","legend","temp"]` | What the spare squares show when the core count does not fill the grid: `avg`, `temp`, `power`, `freq`, `legend`, `threads`. |
| `graph_style` | `"area"` | `area`, `line` (braille), `blocks` or `spark` (one line each). |
| `graph_window` | `"2m"` | `30s`, `2m` or `10m`. |
| `graphs` | `["tps","power","util","vram","cpupw","plat","cpu","gputemp"]` | Any of `tps power util vram cpupw plat disk cpu gputemp hit mtp ctx`. |
| `chips` | `["engine","uptime"]` | Header chips: `engine`, `mode`, `uptime`, `context`. |
| `mode_file` | unset | A file whose first line the `mode` chip shows. |

## `[alerts]`

`rules` is a list of `hot` (GPU at or above `gpu_temp`), `ssd` (above `ssd_mbs` MB/s), `cache` (the page cache is smaller than the model
while a request runs), `ram` (memory pressure above `pressure` percent) and `swap` (more than 1 GiB in use).

## `[qr]`

| Key | Default | Meaning |
|---|---|---|
| `enabled` | `false` | Show the key QR panel. |
| `payload` | `"url-key"` | `url-key` (`http://host:port#key`), `key` or `json` (`{"u": "…/v1", "k": "…"}`). |
| `public_url` | `""` | The address other devices use. Empty means this machine's LAN address and the gate's or engine's port. |
| `key_file` | `""` | A fixed key, when you do not use the gate. |
| `mask` | `true` | Show only the first and last characters of the key under the code. |
| `decoy_url` | a rickroll GIF | The address the decoy code holds. Press `q` to swap it in. Keep it short: a long address makes a bigger code that may not fit the panel (about 60 characters fit). |
| `decoy_default` | `false` | Start with the decoy showing. |

The decoy panel keeps the title and a masked key line, and hides the rotation countdown. A faint dot after the key line tells you the decoy is up.
`imon control toggle-decoy` does the same swap from another program, for example a hotkey.

## `[gate]`, `[switch]`, `[live]`, `[control]`

See [key-rotation.md](key-rotation.md) and [model-switching.md](model-switching.md). `[live] file` is a JSON file with
`reasoning`, `answer`, `done` and `model`, for the live-text panel; the gate writes one for you.
`[control] socket` moves the control socket from its default under `$XDG_RUNTIME_DIR`.
