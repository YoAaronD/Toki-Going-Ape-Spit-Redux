# Toki: Going Ape Spit Redux

A gameplay patch for **Toki: Going Ape Spit** on the Sega Mega Drive / Genesis. It works with both releases: *Toki: Going Ape Spit (USA, Europe)* and the Japanese *JuJu Densetsu (Japan) (En)*.

## Changes

| | Original | Redux |
|---|---|---|
| Walk speed | 1.0 px/frame | 1.5 px/frame (shoes and underwater still add ×1.5 on top) |
| Walk animation | fixed rate | sped up to match the walk speed (no foot sliding) |
| Running | — | tap left or right twice (second tap within 0.2 s) and hold to run at 2.25 px/frame; letting go or taking a hit ends it. Shoes stack on top. Toki drops to all fours and gallops (the crawl frames `$10`–`$14`, one every 4 ticks), and holds a stretched pose (`$13`) in the air (`RUN`, `RUN_SPEED`, `RUN_WINDOW`, `RUN_GALLOP`) |
| Health | one hit kills | enemies and projectiles: dies on the **3rd** hit in a life; hearts carry over between stage sections and levels; when you lose a life they stay as they were through the death animation and refill when you respawn |
| After a hit | — | **5 s** of invincibility, with Toki blinking, plus the enemy apes' "oof" (voice 3) |
| Knockback | — | hops away from the hit, tumbling through two poses from the death animation, and control comes back on landing (no knockback underwater) |
| Double jump | — | optional: one extra jump in mid-air, recharged on landing (`DOUBLE_JUMP`, off by default) |
| Battery save | — | the game saves to cartridge save RAM whenever you reach a new section. Once there's a save, **CONTINUE** appears at the top of the title menu and starts from the furthest section you've reached, with that section's score and lives (never fewer than a new game's). Boss arenas don't move the save. 1-player games only; Monkey Biz runs and the demo never save. Works anywhere that supports Mega Drive save RAM: EverDrive, MiSTer, emulators, repro carts with SRAM. Without save RAM the game plays as before (`SAVES`). |
| Monkey Biz | — | practice mode on the title menu (just above OPTIONS). Its own screen: **STAGE** 1–9, **AREA** 1/2/3/**BOSS** (the boss arena is each stage's hidden 4th start point), **WEAPON** (NORMAL, BOUNCE, BIG, FLAME, 3-WAY, WIDE, BURST, shown with the HUD's weapon icon), START, EXIT. Up/down picks a row, left/right changes it (Start/A/C also steps a value), B goes back. Practice runs never save and don't set the top score or enter the ranking |
| Spikes and pits | instant death | still instant death (optional `SPIKES_HURT`: visible spikes cost a heart and bounce you, and a deadly floor below the top of the HUD still counts as a pit) |
| Star / shoes | 1024 frames | 2048 frames |
| Spit weapons | 40 ticks | 80 ticks |
| Level timer | counts down, time over = death | kept (`TIMER`); time over refills your hearts along with the lost life |
| Bounce-shot crash | firing the bounce shot while standing on a slope can freeze the game on an `ADDRESS ERROR` screen | fixed: on a slope the shot launches as it would on flat ground (`FIX_BOUNCE_SLOPE=False` puts the original crash back) |
| HUD | — | **heart life bar** after the clock (spent hearts go grey); weapon icon moved right to make room |

Debug invincibility behaves as before.

## Applying

The easiest way is the **[online patcher](https://yoaarond.github.io/Toki-Going-Ape-Spit-Redux/)**. Drop in your ROM (a zip is fine): it detects the release, applies the right patch and verifies the result. It all runs in your browser, and nothing is uploaded.

Or pick the patch for your ROM and apply it yourself with any IPS patcher (Floating IPS, Lunar IPS, RomPatcher.js). The header checksum is already fixed.

| Your ROM | CRC32 | Patch | Patched CRC32 |
|---|---|---|---|
| Toki - Going Ape Spit (USA, Europe) | `7362C3F4` | `patch/Toki Redux - Toki - Going Ape Spit (USA, Europe).ips` | `35BE558F` |
| JuJu Densetsu (Japan) (En) | `D09B1EF1` | `patch/Toki Redux - JuJu Densetsu (Japan) (En).ips` | `B1C4CB76` |

Each release also has a `(no save)` patch, the same thing without the battery save. The online patcher has checkboxes for the battery save and running.

IPS patches don't check which ROM they're applied to, so check your ROM's CRC32 first: the wrong patch on the wrong ROM will break the game.

No ROMs are included in this repo.

## Building

```
python3 build_patch.py <your ROM> out.md out.ips
```

The script recognises the release by its CRC32. Addresses in `build_patch.py` are written for the JP ROM; for the USA/Europe ROM each one is translated through `ports.py`.

All the settings are at the top of `build_patch.py`. The heart artwork is in `heart_art.py` as a 16×16 grid of palette indices, so it's easy to edit by hand. Set `LIFE_ICON = 'banana'` to use the game's banana sprite instead.


`SAVES`, `RUN`, `RUN_SPEED`, `RUN_WINDOW`, `RUN_GALLOP`, `FIX_BOUNCE_SLOPE`, `TIMER`, `MONKEY_BIZ`, `DOUBLE_JUMP`, `SPIKES_HURT`, `PIT_LINE`, `LIFE_ICON`, `HUD_COL`, `HURT_VOICE`, `WALK_SPEED`, `MAX_HITS`, `IFRAMES`, `HURT_SFX`, `SPIKE_BOUNCE`, `KNOCK_HOP`, `KNOCK_TIME`, `KNOCK_POSE2`, `KNOCK_MIN`, `STAR_TIME`, `SHOES_TIME`, `WEAPON_TIME`

Settings can also be overridden from the environment as `REDUX_<NAME>`, for example `REDUX_TIMER=False`.

The script checks the original bytes at every hook before patching, so an unexpected ROM fails loudly instead of being corrupted.

## Supporting other releases

The two releases run the same code, shifted around: about `+$1A` near the start, growing to `+$66A` by `$1F000`, then `+$2000` in the sprite data. The graphics banks from `$44000` up, the RAM layout and the free space at `$7D5B2` are identical.

- `xlate.py` translates a JP address by finding short byte windows around it in the other ROM. It skips windows that contain pointers, since those differ between releases, and only accepts a single, unambiguous offset.
- `tools/make_ports.py <JP ROM> <other ROM>` builds every variant (all settings plus the sound tests) with live translation, and records each address it used into `ports.py`.
- `build_patch.py` then uses `ports.py`, so building for the USA/Europe ROM doesn't need the JP ROM.

To add a release, add its CRC32 to `VERSIONS` in `build_patch.py` and run `make_ports.py`.

## How it works

All addresses below are for the JP ROM; see `ports.py` for the USA/Europe equivalents.


New code lives in free space at `$7D600` (the ROM is `$FF`-padded from `$7D5B2`).

**RAM:** unused fields of the player object (`$FF1CD4`):

| Address | Offset | Use |
|---|---|---|
| `$FF1D2C` | `88(a0)` | i-frame timer |
| `$FF1D2E` | `90(a0)` | hits taken this life |
| `$FF1D30` | `92(a0)` | knockback timer |
| `$FF1D32` | `94(a0)` | knockback direction |
| `$FF0002` | — | the game's cheat byte: bit 0 level select, bit 1 weapon select; bit 6 = CONTINUE pending, bit 7 = Monkey Biz (ours) |
| `$FFE000`–`$FFE05F` | — | ours, in RAM the game never touches (`$FFD690`–`$FFEFFF`): last section seen, save state, run detector, and an 80-byte copy of the save |

**Save RAM** (odd bytes from `$200001`, declared in the header at `$1B0`): `'TOKI'`, version, has-continue, a 27-bit visited-section mask, the game's own 68-byte checkpoint record for player 1 (`$FF1BD4`), and a checksum. A blank, missing or corrupted save reads as no save.
| `$FF1B83` | — | air jump used (borrows the timer's seconds byte, so `DOUBLE_JUMP` needs `TIMER=False` for now) |

**Hooks into the original code:**

| Address | What |
|---|---|
| `$9882` | double jump: lets one fresh jump press through while airborne (the game normally masks it at `$989A`) |
| `$9BEA` | horizontal speed from the d-pad (knockback overrides input; running uses `RUN_SPEED`) |
| `$9D5C` | enemy body contact → `HURT` (knocked away from the enemy) |
| `$A888` / `$A9DE` / `$ABE6` | floor / ceiling / wall spike tiles → `KILL` (resets hearts). Pits use the same deadly-floor tiles (`$58`, `$59`, `$73`, `$75`). With `SPIKES_HURT`, the floor handler checks the screen line: at or below `PIT_LINE` (the HUD) it's a pit, otherwise `HURT` + bounce |
| `$1B4C6` | object/projectile hit → `HURT` |
| `$2820` | object-area clear (section changes) keeps the hit count |
| `$93FA` | after a death: hearts refill at respawn (just before the lives decrement) |
| `$EBFE` | bounce-shot spawn: Toki's angle is rounded to a $40 step before the angle-table lookup (original bug: on a slope the angle is e.g. $28, the word-table index goes odd and the 68000 takes an address error) |
| `$77FE`, `$78A8`, `$7792`, `$7CBE` | title menu built from a list: 1 PLAYER START, 2 PLAYER START, MONKEY BIZ, OPTIONS, with CONTINUE added at the top when the cartridge has a save. Chosen when the menu is drawn; the cursor wrap and the idle demo index follow the item count |
| `$91B0` | 1P/2P game loop, every frame: the double-tap run detector (d-pad at `$FFF4E4`, timed in frames), the Monkey Biz weapon once play begins (`$FF1B89`, timer `$FF1B88` = `$1E` like the game's weapon select), and on reaching a new section (state `$28`, player 1, not Monkey Biz), mark it visited and, if it's the furthest yet, store the checkpoint record (`$12066`) and write the save |
| `$9236` | game start, before the game loads its checkpoint record (`$11FAC`): a Monkey Biz start writes the chosen stage/area into it; CONTINUE copies the saved record in |
| `$783A` | title menu (state `$18`), in place of the Start check: Start on MONKEY BIZ opens the Monkey Biz screen in the menu area; while open it reads up/down (the game's own cursor code, with 5 rows), left/right, Start/A/C and B. START fades out and the menu dispatch begins a 1P game |
| `$9762`, `$8E14` | Monkey Biz runs skip the top score and the ranking |
| `$11CD4` | HUD: after the FOOD digits, draws the heart life bar at column 17 (tiles `$5D8–$5DF` at VRAM `$BB00`, the gap between the item tiles and the sprite table; the background is sprite-palette slot 5, pure black, so the HUD stays black) |
| `$57E8` | HUD weapon icon moved from column 21 to 24 |
| (`TIMER=False`) | `$11DEC` stops the countdown, `$11C60` draws the hearts in place of the clock, `$562C` / `$5654` blank `TIME` / `x:xx` |
| `$11F7E` | time over → kill (also resets hits; unreachable now) |
| `$A1B8` | per-frame tick: i-frame blink, knockback timer |
| `$9EA6` | animation select: keeps tileset 3 loaded during knockback, and tileset 1 (all-fours) while running on the walk table |
| `$9F3E` | walk animation rate (only while the d-pad is held, so the standing pose stays put) |
| `$A312` | player sprite draw: swaps in the tumble pose (`$29` → `$2C`, mirrored `$6C` / `$6F`) or, while running, the gallop frame, **only while drawing**, so terrain collision keeps using the normal frame's box |
| `$A2B2` / `$A2C4` / `$11380` | power-up durations |

The original kill routine is `$ABF0`.

## Sound test builds

`SFX_TEST=1 python3 build_patch.py ...` builds a sound-finder ROM: every hit plays the next sound-effect ID and shows it on the HUD (`SFX_BASE=46` starts at 47). Voices are separate and play through `$40D4`; the game's own options-menu **VOICE** test uses the same numbers.

## Tools

- `docs/index.html`: the online patcher (GitHub Pages). Rebuild it after changing patches: `python3 tools/make_patcher.py <JP ROM> <USA/Europe ROM>`

- `tools/dis68k.py`: small 68000 disassembler (`python3 tools/dis68k.py rom start end`)
- `tools/render_frames.py`: renders player sprite frames straight from the ROM (includes the game's LZ-style decompressor from `$3548`)
- `tools/gg.py`: Genesis Game Genie decoder
