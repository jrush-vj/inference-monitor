# Security policy

## Reporting a vulnerability

Please use GitHub's private reporting: open the **Security** tab of this repository and choose **Report a vulnerability**.
Do not open a public issue for a security problem. You will get a reply within a few days, and a fix or a plan within two weeks for anything serious.

## What matters here

- **The gate** (`imon gate`) checks API keys, rotates them and writes them to a state file (mode `0600`). A way around the key check, a leak of
  a key to the engine, a log of prompts or keys, or a path that exposes the state file would be a security bug.
- **The QR panel** shows a key on screen. That is by design: anyone who can see the screen can scan it. The decoy (`q`) is a convenience, not a lock.
- **The control socket** is readable only by your user. It accepts three commands and nothing that changes files.

## What is out of scope

- The gate is for a home network. It does not provide TLS; put it behind your own HTTPS if you expose it further.
- Problems in llama.cpp, llama-swap or the Vibed Strata fork themselves. Please report those upstream.

## Supported versions

Only the latest release gets fixes.
