# Model switching

Press `m` in the dashboard. A popup lists the models; `↑` `↓` or `1`–`9` choose, `Enter` confirms. If a request is running, the popup
asks for a second `Enter`, because loading another model stops it.

`imon doctor` prints which backend it found.

## llama-swap

If llama-swap is running on one of the candidate ports (or at `[engine] swap_url`), the popup lists the models it serves.
Confirming unloads the current model and sends a one-token request for the chosen one, which makes llama-swap load it.
If llama-swap requires an API key, put it in a file and set `[engine] api_key_file`.

## Commands

For any other setup, list the models and the command that makes each one the running model:

```toml
[switch]
backend = "command"

[[switch.models]]
name = "Qwen4 IQ4_XS"
command = "systemctl --user restart llama-iq4"

[[switch.models]]
name = "Qwen4 XL"
command = "systemctl --user restart llama-xl"
```

Add `match = "IQ4_XS"` (text from the running model's file name or quantisation) and, if two engines serve the same model,
`engine = "llamacpp"` or `"strata"`, and the popup marks the entry that is loaded now.

The command runs in the background through your shell. It must stop the old engine and start the new one; two services that conflict
with each other (`Conflicts=` in systemd) do that without any script.

## Vibed Strata

The Vibed Strata server takes a JSON config per model. Point the dashboard at the folder and give it a restart command with `{config}`:

```toml
[switch]
strata_config_dir = "~/strata/configs"
strata_command = "~/strata/switch.sh {config}"
```

Each `*.json` in the folder becomes one entry, named by its `display_name`.

## From another program

The running dashboard listens on a local socket. `imon control model-picker` opens (or closes) the popup, so a hotkey daemon can do it:

```bash
imon control model-picker
```

The socket is `$XDG_RUNTIME_DIR/inference-monitor/control.sock`, readable only by your user.
