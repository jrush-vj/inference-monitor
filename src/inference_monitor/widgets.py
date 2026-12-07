"""Drawing helpers with no rich dependency, so they are easy to test: graphs, CPU tile layout and the QR code."""

from __future__ import annotations

import math

BLOCKS = " ▁▂▃▄▅▆▇█"
# dot bits of a braille cell: [column][row from the top]
BRAILLE = ((0x01, 0x02, 0x04, 0x40), (0x08, 0x10, 0x20, 0x80))


def downsample(values, n: int) -> list:
    """The last values fitted to n slots: left-padded with None when short, averaged in buckets when long."""
    vals = list(values)
    if len(vals) <= n:
        return [None] * (n - len(vals)) + vals
    out = []
    for i in range(n):
        a, b = i * len(vals) // n, max(i * len(vals) // n + 1, (i + 1) * len(vals) // n)
        chunk = vals[a:b]
        out.append(sum(chunk) / len(chunk))
    return out


def block_rows(values: list, height: int, vmax: float) -> list[str]:
    levels, rows = height * 8, []
    for r in range(height - 1, -1, -1):
        line = ""
        for v in values:
            if v is None:
                line += " "
                continue
            cell = round(min(max(v, 0) / vmax, 1) * levels) - r * 8
            line += BLOCKS[max(0, min(8, cell))]
        rows.append(line)
    return rows


def braille_rows(values2: list, height: int, vmax: float, area: bool = True, limit: float | None = None) -> list[str]:
    """values2 holds two samples per character. area fills below the curve, otherwise a connected line is drawn.
    limit draws a dotted horizontal line at that value where the curve does not cover it."""
    width, dots = len(values2) // 2, height * 4

    def level(v: float | None) -> int:
        return -1 if v is None else round(min(max(v, 0) / vmax, 1) * (dots - 1))

    lv = [level(v) for v in values2]
    grid = [[0] * width for _ in range(height)]
    lim = [[0] * width for _ in range(height)]

    def put(g, col: int, lvl: int) -> None:
        top = dots - 1 - lvl
        g[top // 4][col // 2] |= BRAILLE[col % 2][top % 4]

    for c, l in enumerate(lv):
        if l < 0:
            continue
        if area:
            for k in range(l + 1):
                put(grid, c, k)
        else:
            start = lv[c - 1] if c > 0 and lv[c - 1] >= 0 else l
            for k in range(min(start, l), max(start, l) + 1):
                put(grid, c, k)
    if limit is not None and 0 <= limit <= vmax:
        ll = level(limit)
        for c in range(0, width * 2, 2):
            put(lim, c, ll)
    rows = []
    for y in range(height):
        rows.append("".join(chr(0x2800 + (grid[y][x] or lim[y][x])) if (grid[y][x] or lim[y][x]) else " " for x in range(width)))
    return rows


def has_dots(rows: list[str]) -> list[list[bool]]:
    return [[bool(ord(ch) & 0xFF) and ord(ch) >= 0x2800 for ch in row] for row in rows]


def tile_plan(n: int, width: int, height: int) -> dict | None:
    """The biggest square-looking tile that lets n cores form a square grid inside width x height characters.
    A terminal character is about twice as tall as it is wide, so 7 x 3 and 5 x 2 look square."""
    if n <= 0:
        return None
    side = math.ceil(math.sqrt(n))
    for tw, th in ((7, 3), (5, 2), (3, 1)):
        if side * tw <= width and side * th <= height:
            return {"cols": side, "rows": side, "tw": tw, "th": th, "spare": side * side - n}
    return None


def center(text: str, n: int) -> str:
    text = text[:n]
    left = (n - len(text)) // 2
    return " " * left + text + " " * (n - len(text) - left)


def qr_rows(payload: str, quiet: int = 2) -> list[str]:
    """A QR code as half-block characters (two modules per character row). Light modules are drawn as blocks, so the code
    reads correctly with the usual dark terminal background."""
    import segno

    matrix = [list(row) for row in segno.make(payload, error="l", micro=False).matrix]
    n = len(matrix)
    total = n + quiet * 2

    def dark(r: int, c: int) -> bool:
        r, c = r - quiet, c - quiet
        return 0 <= r < n and 0 <= c < n and bool(matrix[r][c])

    rows = []
    for r in range(0, total, 2):
        line = ""
        for c in range(total):
            top = not dark(r, c)
            bottom = not dark(r + 1, c) if r + 1 < total else True
            line += "█" if top and bottom else "▀" if top else "▄" if bottom else " "
        rows.append(line)
    return rows
