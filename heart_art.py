# 16x16 heart for the HUD life bar.
# Palette-3 indices (level 1): 9 = dark outline, 3 = red-orange, 4 = light grey shine.
# '.' = background: filled with BG (palette-3 slot 5, pure black $000 -- the sprite palette
#       at $127E) so the HUD stays black; colour 0 would show the stage through the HUD
HEART = [
    "................",
    "..9999....9999..",
    ".933339..933339.",
    "9344333993333339",
    "9343333333333339",
    "9333333333333339",
    "9333333333333339",
    ".93333333333339.",
    "..933333333339..",
    "...9333333339...",
    "....93333339....",
    ".....933339.....",
    "......9339......",
    ".......99.......",
    "................",
    "................",
]
# spent heart: red -> light grey, shine -> light grey, outline kept
GREY = {'3': '4', '4': '4'}
BG = 5


def grid(rows, grey=False):
    g = []
    for r in rows:
        assert len(r) == 16, (r, len(r))
        g.append([BG if ch == '.' else int((GREY.get(ch, ch) if grey else ch), 16) for ch in r])
    assert len(g) == 16
    return g


def tiles(rows, grey=False):
    """Encode as 4 Mega Drive tiles in sprite (column-major) order: TL, BL, TR, BR."""
    g = grid(rows, grey)
    out = bytearray()
    for cx, cy in ((0, 0), (0, 8), (8, 0), (8, 8)):
        for r in range(8):
            for c in range(0, 8, 2):
                out.append((g[cy + r][cx + c] << 4) | g[cy + r][cx + c + 1])
    return bytes(out)
