"""Architecture numbers from a GGUF header, used to size the KV cache and describe the model."""

from __future__ import annotations

import glob
import os
import re
import struct

_cache: dict = {}

TYPES = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i", 6: "<f", 7: "<?", 10: "<Q", 11: "<q", 12: "<d"}
KV_BYTES = {"f32": 4, "f16": 2, "bf16": 2, "int8": 1, "q8": 34 / 32, "q8_0": 34 / 32, "q5_1": 24 / 32, "q5_0": 22 / 32, "q4_1": 20 / 32, "q4_0": 18 / 32, "q4": 18 / 32}


def gguf_info(path: str) -> dict:
    if not path:
        return {}
    if path in _cache:
        return _cache[path]
    info: dict = {}
    try:
        with open(path, "rb") as f:
            rd = lambda fmt: struct.unpack(fmt, f.read(struct.calcsize(fmt)))  # noqa: E731

            def s() -> str:
                (n,) = rd("<Q")
                return f.read(n).decode("utf8", "replace")

            def val(t: int):
                if t == 8:
                    return s()
                if t == 9:
                    (et,) = rd("<I")
                    (n,) = rd("<Q")
                    a = [val(et) for _ in range(n)]
                    return a if n <= 64 else None
                return rd(TYPES[t])[0]

            f.read(4)
            rd("<I")
            rd("<Q")
            (nk,) = rd("<Q")
            for _ in range(nk):
                k = s()
                (t,) = rd("<I")
                v = val(t)
                if "tokenizer" not in k and "chat_template" not in k and not isinstance(v, list):
                    info[k] = v
    except (OSError, struct.error, KeyError):
        pass
    arch = info.get("general.architecture", "")
    g = lambda k, d=0: info.get(f"{arch}.{k}", d)  # noqa: E731
    layers, interval = g("block_count"), g("full_attention_interval", 1) or 1
    info["_arch"] = arch
    info["_layers"] = layers
    info["_attn_layers"] = max(1, layers // interval) if layers else 0
    info["_kv_heads"], info["_klen"], info["_vlen"] = g("attention.head_count_kv"), g("attention.key_length"), g("attention.value_length")
    info["_experts"], info["_experts_used"] = g("expert_count"), g("expert_used_count")
    _cache[path] = info
    return info


def kv_bytes_per_token(info: dict, ktype: str, vtype: str) -> float:
    return info.get("_attn_layers", 0) * info.get("_kv_heads", 0) * (info.get("_klen", 0) * KV_BYTES.get(ktype, 2) + info.get("_vlen", 0) * KV_BYTES.get(vtype, 2))


def model_size(path: str) -> int:
    """Total bytes of a model, counting every shard of a split GGUF."""
    if not path:
        return 0
    m = re.match(r"(.*)-\d+-of-\d+\.gguf$", path)
    files = sorted(glob.glob(m.group(1) + "-*-of-*.gguf")) if m else [path]
    return sum(os.path.getsize(f) for f in files if os.path.exists(f))
