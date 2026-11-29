# Toki: Going Ape Spit Redux

A gameplay patch for **Toki: Going Ape Spit** on the Sega Mega Drive / Genesis, built against the Japanese release *JuJu Densetsu (Japan) (En)*.

## Changes

| | Original | Redux |
|---|---|---|
| Walk speed | 1.0 px/frame | 1.5 px/frame (shoes and underwater still add ×1.5 on top) |
| Walk animation | fixed rate | sped up to match the walk speed (no foot sliding) |
| Health | one hit kills | enemies and projectiles: dies on the **3rd** hit in a life; hearts carry over between stage sections and levels, and refill when you lose a life |
| After a hit | — | **5 s** of invincibility, with Toki blinking, plus the enemy apes' "oof" (voice 3) |
| Knockback | — | hops away from the hit, tumbling through two poses from the death animation, and control comes back on landing (no knockback underwater) |
| Double jump | — | optional: one extra jump in mid-air, recharged on landing (`DOUBLE_JUMP`, off by default) |
| Spikes and pits | instant death | still instant death (optional `SPIKES_HURT`: visible spikes cost a heart and bounce you, and a deadly floor below the top of the HUD still counts as a pit) |
| Star / shoes | 1024 frames | 2048 frames |
| Spit weapons | 40 ticks | 80 ticks |
| Level timer | counts down, time over = death | kept (`TIMER`); time over refills your hearts along with the lost life |
| HUD | — | **heart life bar** after the clock (spent hearts go grey); weapon icon moved right to make room |

There's no time limit. Debug invincibility behaves as before.

## Applying

1. Start with **JuJu Densetsu (Japan) (En)**:
   - CRC32 `D09B1EF1`
   - SHA-1 `1a94cde6392d385271797a6b21ad0eaad920a8da`
2. Apply `patch/Toki - Going Ape Spit Redux (JuJu Densetsu JP-En).ips` with any IPS patcher (Floating IPS, Lunar IPS, RomPatcher.js).
3. Expected result: CRC32 `47A714D2`. The header checksum is already fixed.

No ROMs are included in this repo.

## Building

```
python3 build_patch.py "JuJu Densetsu (Japan) (En).md" out.md out.ips
```

All the settings are at the top of `build_patch.py`. The heart artwork is in `heart_art.py` as a 16×16 grid of palette indices, so it's easy to edit by hand. Set `LIFE_ICON = 'banana'` to use the game's banana sprite instead.


`TIMER`, `DOUBLE_JUMP`, `SPIKES_HURT`, `PIT_LINE`, `LIFE_ICON`, `HUD_COL`, `HURT_VOICE`, `WALK_SPEED`, `MAX_HITS`, `IFRAMES`, `HURT_SFX`, `SPIKE_BOUNCE`, `KNOCK_HOP`, `KNOCK_TIME`, `KNOCK_POSE2`, `KNOCK_MIN`, `STAR_TIME`, `SHOES_TIME`, `WEAPON_TIME`

The script checks the original bytes at every hook before patching, so a ROM that's the wrong version fails loudly instead of being corrupted.

## How it works

New code lives in free space at `$7D600` (the ROM is `$FF`-padded from `$7D5B2`).

**RAM:** unused fields of the player object (`$FF1CD4`):

| Address | Offset | Use |
|---|---|---|
| `$FF1D2C` | `88(a0)` | i-frame timer |
| `$FF1D2E` | `90(a0)` | hits taken this life |
| `$FF1D30` | `92(a0)` | knockback timer |
| `$FF1D32` | `94(a0)` | knockback direction |
| `$FF1B83` | — | air jump used (borrows the timer's seconds byte, so `DOUBLE_JUMP` needs `TIMER=False` for now) |

**Hooks into the original code:**

| Address | What |
|---|---|
| `$9882` | double jump: lets one fresh jump press through while airborne (the game normally masks it at `$989A`) |
| `$9BEA` | horizontal speed from the d-pad (knockback overrides input) |
| `$9D5C` | enemy body contact → `HURT` (knocked away from the enemy) |
| `$A888` / `$A9DE` / `$ABE6` | floor / ceiling / wall spike tiles → `KILL` (resets hearts). Pits use the same deadly-floor tiles (`$58`, `$59`, `$73`, `$75`). With `SPIKES_HURT`, the floor handler checks the screen line: at or below `PIT_LINE` (the HUD) it's a pit, otherwise `HURT` + bounce |
| `$1B4C6` | object/projectile hit → `HURT` |
| `$2820` | object-area clear (section changes) keeps the hit count |
| `$11CD4` | HUD: after the FOOD digits, draws the heart life bar at column 17 (tiles `$5D8–$5DF` at VRAM `$BB00`, the gap between the item tiles and the sprite table; the background is sprite-palette slot 5, pure black, so the HUD stays black) |
| `$57E8` | HUD weapon icon moved from column 21 to 24 |
| (`TIMER=False`) | `$11DEC` stops the countdown, `$11C60` draws the hearts in place of the clock, `$562C` / `$5654` blank `TIME` / `x:xx` |
| `$11F7E` | time over → kill (also resets hits; unreachable now) |
| `$A1B8` | per-frame tick: i-frame blink, knockback timer |
| `$9EA6` | animation select: keeps tileset 3 loaded during knockback |
| `$9F3E` | walk animation rate (only while the d-pad is held, so the standing pose stays put) |
| `$A312` | player sprite draw: swaps in the tumble pose (`$29` → `$2C`, mirrored `$6C` / `$6F`) **only while drawing**, so terrain collision keeps using the normal frame's box |
| `$A2B2` / `$A2C4` / `$11380` | power-up durations |

The original kill routine is `$ABF0`.

## Sound test builds

`SFX_TEST=1 python3 build_patch.py ...` builds a sound-finder ROM: every hit plays the next sound-effect ID and shows it on the HUD (`SFX_BASE=46` starts at 47). Voices are separate and play through `$40D4`; the game's own options-menu **VOICE** test uses the same numbers.

## Tools

- `tools/dis68k.py`: small 68000 disassembler (`python3 tools/dis68k.py rom start end`)
- `tools/render_frames.py`: renders player sprite frames straight from the ROM (includes the game's LZ-style decompressor from `$3548`)
- `tools/gg.py`: Genesis Game Genie decoder
