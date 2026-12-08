#!/usr/bin/env python3
"""Toki: Going Ape Spit / JuJu Densetsu (Japan) (En) -- gameplay patch builder.

Changes:
  1. Faster walking speed (base speed x WALK_SPEED; shoes / underwater x1.5 still stack on top)
  2. Toki survives hits: dies on the MAX_HITS-th hit within one life
  3. 5 seconds of invincibility (blinking) after a hit
  4. Power-ups (star, shoes, weapon spit) last twice as long
  5. Walk animation sped up to match the new walk speed
  7. Level timer kept (TIMER=True; time over = death and refills hearts) - or disabled with TIMER=False
  9. Double jump (DOUBLE_JUMP, off by default)
 12. MONKEY BIZ practice mode on the title menu (pause: hold B = stage select, hold C = weapon select)
 10. Hearts persist across section changes; after a death they stay as they were through the
     death animation and refill when Toki respawns
 11. Spikes and pits kill instantly (SPIKES_HURT=False). With SPIKES_HURT=True, visible
     spikes cost a heart instead, and a deadly floor below the top of the HUD still counts as a pit
  8. HUD life bar: three hearts after the clock (weapon icon moved right), greyed out as you take hits
  6. Knockback on a non-fatal hit: hop away from the hit, tumbling through
     death-animation poses $29 -> $2C (tileset 3), control returns on landing

RAM used (unused fields in the player object at $FF1CD4):
  $FF1D2C = 88(a0) : i-frame timer (frames)
  $FF1D2E = 90(a0) : hits taken this life
  $FF1D30 = 92(a0) : knockback timer (frames)
  $FF1D32 = 94(a0) : knockback direction (-1 / +1)
"""
import struct, sys, os

def opt(name, default):
    """Setting, overridable from the environment as REDUX_<NAME> (used by tools/make_ports.py)."""
    v = os.environ.get('REDUX_' + name)
    if v is None: return default
    return {'True': True, 'False': False}.get(v, v)

# ---------------- tunables ----------------
RUN         = opt('RUN', True)          # double-tap left/right to run
RUN_SPEED   = 0x00024000   # 16.16 px/frame while running (1.5x the Redux walk)
RUN_WINDOW  = 12           # frames between release and the second tap
RUN_PREV, RUN_LAST, RUN_T, RUN_ON = 0xFFE004, 0xFFE005, 0xFFE006, 0xFFE007   # free RAM (see SV_SHADOW)
RUN_PH      = 0xFFE008     # word: gallop animation tick
MENU_HAS    = 0xFFE00B     # byte: title menu has CONTINUE
MENU_N      = 0xFFE00C     # word: title menu item count (= idle demo index)
MBM_ON      = 0xFFE00E     # byte: Monkey Biz screen open
MBM_STG, MBM_AREA, MBM_WPN, MBM_PEND = 0xFFE060, 0xFFE061, 0xFFE062, 0xFFE063   # choices; PEND = start pending
MBM_SAVEC, MBM_SAVEN = 0xFFE064, 0xFFE066   # main menu cursor / item count while the Monkey Biz screen is open
MBM_BUF     = 0xFFE070     # 154 bytes: Monkey Biz screen text (descriptor + 9 rows x 16)
MB_WEAPONS  = ['NORMAL', 'BOUNCE', 'BIG', 'FLAME', '3-WAY', 'WIDE', 'BURST']   # $FF1B89 = 0-6
MB_AREAS    = ['1', '2', '3', 'BOSS']   # area 4 = the stage's boss arena (4th start point, flag $0100)
RUN_GALLOP  = opt('RUN_GALLOP', True)   # draw the run with the all-fours frames $10-$14 (tileset 1)
GALLOP_TICKS = 4           # ticks per gallop frame (fixed: the code divides with lsr #2)
WALK_SPEED  = 0x00018000   # 16.16 px/frame. Original = $00010000 (1.0). 1.5x = $18000
MAX_HITS    = 3            # die on the 3rd hit (original game = 1)
IFRAMES     = 300          # 5 s at 60 Hz
HURT_SFX    = 3            # sound played on a non-fatal hit
HURT_VOICE  = True         # True: HURT_SFX is a VOICE (options-menu voice test, via $40D4); 3 = enemy ape "oof"
                           # False: HURT_SFX is a regular sound effect (via $40BC)
SPIKES_HURT = opt('SPIKES_HURT', False)        # False: spikes (and pits) kill instantly, like the original game
                           # True:  spikes cost a heart (+ bounce off floor spikes); pits still kill
PIT_LINE    = 0xC0         # deadly floor touched at/below this screen line (top of the HUD) = pit: instant death
SPIKE_BOUNCE = 0xFFFA0000  # y velocity when bounced off floor spikes (-6.0 = normal jump)
STAR_TIME   = 0x0800       # original $0400
SHOES_TIME  = 0x0800       # original $0400
WEAPON_TIME = 0x50         # original $28
KNOCK_HOP   = 0xFFFC0000   # y velocity of the knockback hop (-4.0, same as an enemy stomp)
KNOCK_TIME  = 40           # max knockback frames (ends early on landing)
KNOCK_POSE2 = 10           # frames of pose $29 before switching to $2C
KNOCK_MIN   = 8            # knockback lasts at least this many frames
DOUBLE_JUMP = opt('DOUBLE_JUMP', False)        # one extra jump in mid-air (resets on landing)
DJ_FLAG     = 0xFF1B83     # 'air jump used' byte: only free when TIMER is off (it's the timer's seconds byte)
MONKEY_BIZ  = opt('MONKEY_BIZ', True)   # title-menu practice mode: pause-menu stage/weapon select, no scores
MB_FLAG     = 0xFF0002     # byte: bit 0 level select, bit 1 weapon select (the game's own cheat bits), bit 6 continue pending, bit 7 Monkey Biz
SV_SHADOW   = 0xFFE000     # word: last section seen in play (index+1, 0 = none)   ($FFD690-$FFEFFF is never used by the game)
SV_STATE    = 0xFFE002     # byte: 0 save not read yet, 1 save RAM present, 2 no save RAM
SV_BUF      = 0xFFE010     # 80 bytes: 'TOKI', ver, has-continue, visited bits (long), checkpoint record (68), checksum (word)
SRAM        = 0x200001     # odd bytes
LIFE_ICON   = opt('LIFE_ICON', 'heart')      # 'heart' (custom art in heart_art.py) or 'banana' (fruit frame $231)
SAVES       = opt('SAVES', True)        # battery save (SRAM): CONTINUE on the title menu, Monkey Biz only warps to places you've been
FIX_BOUNCE_SLOPE = opt('FIX_BOUNCE_SLOPE', True)  # False: keep the original bounce-shot-on-a-slope ADDRESS ERROR crash
TIMER       = opt('TIMER', True)         # keep the level timer (time over = death, which also refills hearts)
HUD_COL     = 17 if TIMER else 12   # HUD column of the first heart: after the clock, or where TIME was
ICON_COL    = 24 if TIMER else 21   # weapon icon column (original 21) - moved right to make room
assert not (TIMER and DOUBLE_JUMP), 'DJ_FLAG lives in the timer RAM: pick another free byte first'
BANANA_VRAM = 0xBB00       # tiles $5D8-$5DF: free gap between item tiles ($5C0-$5D7) and the sprite table ($BC00)
import os
SFX_TEST    = os.environ.get('SFX_TEST') == '1'   # sound-finder build: each hit plays the next sound id
if SFX_TEST:
    SFX_BASE = int(os.environ.get('SFX_BASE', '0'))
    MAX_HITS = 18 if SFX_BASE else 45; IFRAMES = 45
FREE        = 0x07D600     # free space (ROM is $FF-padded from $7D5B2)
# ------------------------------------------

class Asm:
    def __init__(self, org):
        self.org = org; self.b = bytearray(); self.labels = {}; self.fix = []
    @property
    def pc(self): return self.org + len(self.b)
    def L(self, name): self.labels[name] = self.pc
    def w(self, *ws):
        for x in ws: self.b += struct.pack('>H', x & 0xFFFF)
    def l(self, x): self.b += struct.pack('>I', x & 0xFFFFFFFF)
    def bcc_s(self, op, lab):   # op = high byte e.g. 0x66 bne
        self.fix.append(('s', len(self.b), lab)); self.w(op << 8)
    def bcc_w(self, op, lab):
        self.w(op << 8); self.fix.append(('w', len(self.b), lab)); self.w(0)
    def lea_lab(self, lab, reg):   # lea (label).l,aN
        self.w(0x41F9 | (reg << 9)); self.fix.append(('l', len(self.b), lab)); self.l(0)
    def dbf(self, reg, lab): self.w(0x51C8 | reg); self.fix.append(('w', len(self.b), lab)); self.w(0)
    def jmp(self, a): self.w(0x4EF9); self.l(T(a))
    def jsr(self, a): self.w(0x4EB9); self.l(T(a))
    def done(self):
        for kind, off, lab in self.fix:
            tgt = self.labels[lab]
            if kind == 'l':
                self.b[off:off+4] = struct.pack('>I', tgt); continue
            if kind == 's':
                disp = tgt - (self.org + off + 2)
                assert -128 <= disp <= 127 and disp != 0, (lab, disp)
                self.b[off+1] = disp & 0xFF
            else:
                disp = tgt - (self.org + off)
                assert -32768 <= disp <= 32767
                self.b[off:off+2] = struct.pack('>h', disp)
        return bytes(self.b)

BNE, BEQ, BCC, BRA, BSR = 0x66, 0x67, 0x64, 0x60, 0x61
BMI, BPL, BLS = 0x6B, 0x6A, 0x63

# ---- banana graphics: fruit frame $231 = tiles $64-$67 of the item set at $57C94
def _decomp(rom, a):
    hdr = struct.unpack('>H', rom[a:a+2])[0]; a += 2
    n = hdr & 0x3FFF; sh = 4 - (hdr >> 14); mask = (1 << sh) - 1; out = bytearray()
    for _ in range(n + 1):
        fl = rom[a]; a += 1
        for bit in range(8):
            if fl & (0x80 >> bit):
                b = rom[a]; a += 1; src = len(out) - (b >> sh) - 1
                for i in range((b & mask) + 1): out.append(out[src + i])
            else:
                out.append(rom[a]); a += 1
    return bytes(out)
def _grey(tiles):
    # yellow(1)->light grey(4), highlight(4)->4, shade(8)->outline(9)
    m = {1: 4, 4: 4, 8: 9}
    out = bytearray()
    for b in tiles:
        hi, lo = b >> 4, b & 15
        out.append((m.get(hi, hi) << 4) | m.get(lo, lo))
    return bytes(out)
_src = open(sys.argv[1], 'rb').read() if len(sys.argv) > 1 else None

# ---- which release are we patching? Addresses in this file are JuJu Densetsu (JP) addresses;
#      for other releases each one is translated through ports.py (generated by tools/make_ports.py
#      from both ROMs), or live via xlate.py when JP_REF=<path to the JP ROM> is set.
import zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
VERSIONS = {
    0xD09B1EF1: ('jp', 'JuJu Densetsu (Japan) (En)'),
    0x7362C3F4: ('us', 'Toki - Going Ape Spit (USA, Europe)'),
}
TARGET, TARGET_NAME = 'jp', VERSIONS[0xD09B1EF1][1]
if _src:
    _crc = zlib.crc32(_src)
    if _crc not in VERSIONS:
        raise SystemExit('Unrecognised ROM (CRC32 %08X). Supported: %s' % (
            _crc, ', '.join('%s %08X' % (n, c) for c, (_, n) in VERSIONS.items())))
    TARGET, TARGET_NAME = VERSIONS[_crc]
USED = set()
if TARGET == 'jp':
    _T = lambda x: x
elif os.environ.get('JP_REF'):
    from xlate import Xlate
    _T = Xlate(open(os.environ['JP_REF'], 'rb').read(), _src)
else:
    from ports import PORTS
    def _T(x):
        try: return PORTS[TARGET][x]
        except KeyError: raise SystemExit('ports.py has no %s address for $%X - run tools/make_ports.py' % (TARGET, x))
def T(x):
    """JP ROM address -> address in the ROM being patched (RAM and our own code pass through)."""
    if x >= FREE: return x
    USED.add(x)
    return _T(x)
BANANA_TILES = b''
if _src:
    if LIFE_ICON == 'banana':
        _t = _decomp(_src, T(0x57C94) + 4)[4*32:8*32]
        _t = bytes(((b >> 4 or 5) << 4) | ((b & 15) or 5) for b in _t)   # opaque black background (slot 5)
        BANANA_TILES = _t + _grey(_t)
    else:
        import os
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import heart_art
        BANANA_TILES = heart_art.tiles(heart_art.HEART) + heart_art.tiles(heart_art.HEART, grey=True)
    assert len(BANANA_TILES) == 256

a = Asm(FREE)
# ---- HURT: a0 = player. Replaces calls to the kill routine $ABF0 for damage sources.
a.L('HURT')
a.w(0x7001)                                 # moveq #1,d0       knock right...
a.w(0x0828, 0x0001, 0x0037)                 # btst #1,55(a0)    ...unless facing right
a.bcc_s(BEQ, 'HURT_D0')
a.w(0x70FF)                                 # moveq #-1,d0
a.L('HURT_D0')                              # d0.w = knockback direction
a.w(0x0839, 0x0002); a.l(0xFF0000)          # btst #2,($FF0000).l   debug invincibility
a.bcc_w(BNE, 'KILLRAW')
a.w(0x0C79, 0x2710); a.l(0xFF00D8)          # cmpi.w #$2710,($FF00D8).l
a.bcc_w(BEQ, 'KILLRAW')
a.w(0x0828, 0x0000, 0x0036)                 # btst #0,54(a0)   already dying?
a.bcc_s(BNE, 'RET')
a.w(0x4A68, 0x0058)                         # tst.w 88(a0)     invincible?
a.bcc_s(BNE, 'RET')
a.w(0x5268, 0x005A)                         # addq.w #1,90(a0)
a.w(0x0C68, MAX_HITS, 0x005A)               # cmpi.w #MAX,90(a0)
a.bcc_s(BCC, 'KILL')                        # bhs -> kill
a.w(0x317C, IFRAMES, 0x0058)                # move.w #IFRAMES,88(a0)
a.w(0x0C39, 0x0002); a.l(0xFF1B8A)          # cmpi.b #2,($FF1B8A).l  underwater: no knockback
a.bcc_s(BEQ, 'NOKNOCK')
a.w(0x3140, 0x005E)                         # move.w d0,94(a0)  direction
a.w(0x317C, KNOCK_TIME, 0x005C)             # move.w #T,92(a0)
a.w(0x217C); a.l(KNOCK_HOP); a.w(0x0024)    # move.l #hop,36(a0)
a.w(0x0268, 0xC402, 0x0036)                 # andi.w #$C402,54(a0)
a.w(0x0068, 0x0001, 0x0036)                 # ori.w #1,54(a0)   airborne
a.L('NOKNOCK')
a.w(0x48E7, 0x7F7E)                         # movem.l d1-d7/a1-a6,-(sp)
if SFX_TEST:
    a.w(0x3028, 0x005A)                     # move.w 90(a0),d0   sound id = hit count (+ base)
    if SFX_BASE: a.w(0x0640, SFX_BASE)      # addi.w #base,d0
else:
    a.w(0x7000 | (HURT_SFX & 0xFF))         # moveq #sfx,d0
a.jsr(0x40D4 if (HURT_VOICE and not SFX_TEST) else 0x40BC)   # play voice / sound effect
a.w(0x4CDF, 0x7EFE)                         # movem.l (sp)+,d1-d7/a1-a6
a.L('RET'); a.w(0x4E75)                     # rts
a.L('KILL')
a.w(0x4268, 0x0058)                         # clr.w 88(a0)   i-frames off; hits kept, so the HUD shows
                                            #                them through the death animation (reset in RESPAWN)
a.w(0x42A8, 0x005C)                         # clr.l 92(a0)   reset knockback
a.L('KILLRAW')
a.jmp(0xABF0)                               # original kill routine

# ---- enemy body contact (was jsr $ABF0 at $9D5C, then fell into death cleanup)
a.L('ENEMYHIT')
a.w(0x7001)                                 # moveq #1,d0
a.w(0x3E28, 0x0018)                         # move.w 24(a0),d7   (d7 is reloaded at $9D6A path? saved below)
a.w(0xBE6D, 0x0018)                         # cmp.w 24(a5),d7
a.bcc_s(0x6C, 'EH_DIR')                     # bge: player right of enemy -> +1
a.w(0x70FF)                                 # moveq #-1,d0
a.L('EH_DIR')
a.w(0x3E39); a.l(0xFF00D8)                  # move.w ($FF00D8).l,d7  restore d7 as original code had it
a.bcc_w(BSR, 'HURT_D0')
a.w(0x0828, 0x0000, 0x0036)                 # btst #0,54(a0)
a.bcc_s(BNE, 'EH_DEAD')
a.w(0x588F)                                 # addq.l #4,sp
a.jmp(0x9D6A)                               # resume normal update
a.L('EH_DEAD'); a.w(0x4E75)

# ---- floor spikes (was bsr $ABF0 at $A888)
a.L('SPIKEFLOOR')
if SPIKES_HURT:
    a.w(0x3028, 0x001C)                     # move.w 28(a0),d0      feet y
    a.w(0x9079); a.l(0xFF1BC8)              # sub.w ($FF1BC8).l,d0  - camera y = screen line
    a.w(0x0C40, PIT_LINE)                   # cmpi.w #PIT_LINE,d0
    a.bcc_s(0x6D, 'SF_SPIKE')               # blt: visible -> spikes
    a.bcc_w(BSR, 'KILL')                    # out of sight -> pit: instant death
    a.bcc_s(BRA, 'SF_CHECK')
    a.L('SF_SPIKE')
    a.bcc_w(BSR, 'HURT')
else:
    a.bcc_w(BSR, 'KILL')                    # spikes and pits: instant death (resets hearts)
a.L('SF_CHECK')
a.w(0x0828, 0x0000, 0x0036)                 # btst #0,54(a0)
a.bcc_s(BEQ, 'SF_ALIVE')
a.jmp(0xA3FC)
a.L('SF_ALIVE')
a.w(0x0C39, 0x0002); a.l(0xFF1B8A)          # cmpi.b #2,($FF1B8A).l  underwater stage
a.bcc_s(BNE, 'SF_BOUNCE')
a.jmp(0xA6DC)                               # treat as solid floor
a.L('SF_BOUNCE')
a.w(0x217C); a.l(SPIKE_BOUNCE); a.w(0x0024) # move.l #v,36(a0)
a.w(0x0268, 0xC402, 0x0036)                 # andi.w #$C402,54(a0)
a.w(0x0068, 0x0001, 0x0036)                 # ori.w #1,54(a0)   airborne
a.jmp(0xA3FC)

# ---- ceiling spikes (was bsr $ABF0 / bra $A9BE at $A9DE)
a.L('SPIKECEIL')
a.bcc_w(BSR, 'HURT' if SPIKES_HURT else 'KILL'); a.jmp(0xA9BE)
# ---- wall spikes (was bsr $ABF0 / bra $AB60 at $ABE6)
a.L('SPIKEWALL')
a.bcc_w(BSR, 'HURT' if SPIKES_HURT else 'KILL'); a.jmp(0xAB60)

# ---- per-frame tick (hooked at $A1B8: tst.w 82(a0) / beq.s $A1F6)
a.L('TICK')
a.w(0x4A68, 0x0058)                         # tst.w 88(a0)
a.bcc_s(BEQ, 'STAR')
a.w(0x0250, 0xF7FF)                         # andi.w #$F7FF,(a0)  visible
a.w(0x5368, 0x0058)                         # subq.w #1,88(a0)
a.bcc_s(BEQ, 'STAR')
a.w(0x0828, 0x0002, 0x0059)                 # btst #2,89(a0)  (timer bit 2 -> 4-frame blink)
a.bcc_s(BEQ, 'STAR')
a.w(0x0050, 0x0800)                         # ori.w #$800,(a0)  hide sprite
a.L('STAR')
a.w(0x4A68, 0x005C)                         # tst.w 92(a0)
a.bcc_s(BEQ, 'STAR2')
a.w(0x5368, 0x005C)                         # subq.w #1,92(a0)
a.bcc_s(BEQ, 'STAR2')
a.w(0x0828, 0x0000, 0x0037)                 # btst #0,55(a0)   airborne?
a.bcc_s(BNE, 'STAR2')
a.w(0x0C68, KNOCK_TIME-KNOCK_MIN, 0x005C)   # cmpi.w #T-MIN,92(a0)
a.bcc_s(0x62, 'STAR2')                      # bhi: too early to end
a.w(0x4268, 0x005C)                         # clr.w 92(a0)    landed: knockback over
a.L('STAR2')
a.w(0x4A68, 0x0052)                         # tst.w 82(a0)  star timer (original test)
a.bcc_s(BNE, 'TK_RET')
a.w(0x588F)                                 # addq.l #4,sp
a.jmp(0xA1F6)
a.L('TK_RET'); a.w(0x4E75)

# ---- walk speed (hooked at $9BEA: move.w 0(a3),d7 / swap d7)
a.L('SPEED')
a.w(0x3E2B, 0x0000)                         # move.w 0(a3),d7   d-pad left/right (-1/0/1)
a.w(0x4A68, 0x005C)                         # tst.w 92(a0)
a.bcc_s(BEQ, 'SP_IN')
if RUN: a.w(0x4239); a.l(RUN_ON)            # knockback ends a run
a.w(0x3E28, 0x005E)                         # move.w 94(a0),d7  knockback direction
a.L('SP_IN')
a.w(0x4A47)                                 # tst.w d7
a.bcc_s(BEQ, 'SP_ZERO')
a.bcc_s(0x6B, 'SP_NEG')                     # bmi
if RUN:
    a.w(0x4A39); a.l(RUN_ON)
    a.bcc_s(BEQ, 'SP_WP')
    a.w(0x2E3C); a.l(RUN_SPEED); a.w(0x4E75)
    a.L('SP_WP')
a.w(0x2E3C); a.l(WALK_SPEED); a.w(0x4E75)   # move.l #spd,d7 / rts
a.L('SP_NEG')
if RUN:
    a.w(0x4A39); a.l(RUN_ON)
    a.bcc_s(BEQ, 'SP_WN')
    a.w(0x2E3C); a.l(-RUN_SPEED); a.w(0x4E75)
    a.L('SP_WN')
a.w(0x2E3C); a.l(-WALK_SPEED); a.w(0x4E75)
a.L('SP_ZERO')
a.w(0x7E00, 0x4E75)                         # moveq #0,d7 / rts

# ---- walk animation rate (hooked at $9F3E: addq.w #1,d7 / move.b (a2),d0 / ext.w d0)
# Walk cycle table is at $9F68 (a2 = $9F69 here). Original: +1 tick/frame, 8 ticks per cell.
# Normal walk: +1.5/frame on average (matches 1.5x speed).
# Shoes or underwater stage (extra x1.5 speed): +2/frame.
a.L('ANIM')
a.w(0x5247)                                 # addq.w #1,d7
a.w(0xB5FC); a.l(T(0x9F69))                 # cmpa.l #walk-table,a2
a.bcc_s(BNE, 'AN_DONE')
a.w(0x4A6B, 0x0000)                         # tst.w 0(a3)   d-pad left/right held?
a.bcc_s(BEQ, 'AN_DONE')                     # no: standing pose (game parks counter at 6)
a.w(0x4A68, 0x0050)                         # tst.w 80(a0)  shoes?
a.bcc_s(BNE, 'AN_EXTRA')
if RUN:
    a.w(0x4A39); a.l(RUN_ON)                # running: fast cycle too
    a.bcc_s(BNE, 'AN_EXTRA')
a.w(0x0C39, 0x0002); a.l(0xFF1B8A)          # cmpi.b #2,($FF1B8A).l
a.bcc_s(BEQ, 'AN_EXTRA')
a.w(0x0828, 0x0000, 0x0047)                 # btst #0,71(a0)  every other frame
a.bcc_s(BEQ, 'AN_DONE')
a.L('AN_EXTRA')
a.w(0x5247)                                 # addq.w #1,d7
a.L('AN_DONE')
a.w(0x1012, 0x4880, 0x4E75)                 # move.b (a2),d0 / ext.w d0 / rts

# ---- animation select (hooked at $9EA6: moveq #0,d0 / move.b (a2)+,d0 / cmp.w 62(a0),d0)
# During knockback keep tileset 3 (death poses) in VRAM and skip normal animation.
a.L('ANIMSEL')
a.w(0x4A68, 0x005C)                         # tst.w 92(a0)
a.bcc_s(BNE, 'AS_HURT')
if RUN and RUN_GALLOP:   # running on the walk table: keep tileset 1 (all-fours frames) loaded
    a.w(0x4A39); a.l(RUN_ON)
    a.bcc_s(BEQ, 'AS_NORM')
    a.w(0xB5FC); a.l(T(0x9F68))             # cmpa.l #walk-table,a2
    a.bcc_s(BNE, 'AS_NORM')
    a.w(0x528A)                             # addq.l #1,a2   (skip the table's tileset byte)
    a.w(0x7001)                             # moveq #1,d0
    a.w(0xB068, 0x003E, 0x4E75)             # cmp.w 62(a0),d0 / rts   -> game uploads tileset 1 if needed
    a.L('AS_NORM')
a.w(0x7000, 0x101A, 0xB068, 0x003E, 0x4E75) # moveq #0,d0 / move.b (a2)+,d0 / cmp.w 62(a0),d0 / rts
a.L('AS_HURT')
a.w(0x588F)                                 # addq.l #4,sp
a.w(0x7003)                                 # moveq #3,d0
a.w(0xB068, 0x003E)                         # cmp.w 62(a0),d0
a.bcc_s(BEQ, 'AS_OK')
a.w(0x3140, 0x003E)                         # move.w d0,62(a0)
a.jsr(0x124A8)                              # queue tileset 3 upload
a.L('AS_OK')
a.jmp(0x9FE8)

# ---- player sprite draw (hooked at $A312: jsr $27A2)
# Swap in the tumble pose only for drawing; collision keeps using the normal frame.
a.L('DRAW')
a.w(0x4A68, 0x005C)                         # tst.w 92(a0)
a.bcc_s(BNE, 'DR_HURT')
if RUN and RUN_GALLOP:   # tileset 1 (all-fours) loaded but a walk frame selected = running: draw the gallop
    a.w(0x0C68, 0x0001, 0x003E)             # cmpi.w #1,62(a0)
    a.bcc_s(BNE, 'DR_PLAIN')
    a.w(0x3228, 0x0002)                     # move.w 2(a0),d1
    a.w(0x0C41, 0x0043)                     # cmpi.w #$43,d1
    a.bcc_s(0x6D, 'DR_NM')                  # blt
    a.w(0x0441, 0x0043)                     # subi.w #$43,d1   mirrored set
    a.L('DR_NM')
    a.w(0x0C41, 0x0010)                     # cmpi.w #$10,d1
    a.bcc_s(0x6D, 'DR_RUN')                 # blt: not a crawl frame
    a.w(0x0C41, 0x0018)                     # cmpi.w #$18,d1
    a.bcc_s(0x6F, 'DR_PLAIN')               # ble: a real crawl frame ($10-$18): leave it
    a.L('DR_RUN')                           # any other pose with tileset 1 loaded = running: gallop
    a.w(0x2F08)                             # move.l a0,-(sp)
    a.w(0x3F28, 0x0002)                     # move.w 2(a0),-(sp)
    a.w(0x3039); a.l(RUN_PH)                # move.w RUN_PH,d0
    a.w(0x5240)                             # addq.w #1,d0
    a.w(0x0C40, GALLOP_TICKS * 5)           # cmpi.w #ticks*5,d0
    a.bcc_s(BNE, 'DR_PH')
    a.w(0x7000)
    a.L('DR_PH')
    a.w(0x33C0); a.l(RUN_PH)                # move.w d0,RUN_PH
    a.w(0xE448)                             # lsr.w #2,d0   (GALLOP_TICKS = 4)
    a.w(0x0640, 0x0010)                     # addi.w #$10,d0
    a.w(0x0C41, 0x000F)
    a.bcc_s(BNE, 'DR_GO')
    a.w(0x7013)                             # moveq #$13,d0    hold the stretched pose in the air
    a.L('DR_GO')
    a.w(0x0C68, 0x0043, 0x0002)             # cmpi.w #$43,2(a0)   facing left?
    a.bcc_s(0x6D, 'DR_GF')                  # blt
    a.w(0x0640, 0x0043)                     # addi.w #$43,d0
    a.L('DR_GF')
    a.w(0x3140, 0x0002)                     # move.w d0,2(a0)
    a.jsr(0x27A2)
    a.w(0x301F, 0x205F, 0x3140, 0x0002, 0x4E75)   # restore frame / a0
    a.L('DR_PLAIN')
a.jmp(0x27A2)
a.L('DR_HURT')
a.w(0x2F08)                                 # move.l a0,-(sp)
a.w(0x3F28, 0x0002)                         # move.w 2(a0),-(sp)
a.w(0x7029)                                 # moveq #$29,d0
a.w(0x0C68, KNOCK_TIME-KNOCK_POSE2, 0x005C) # cmpi.w #T-P2,92(a0)
a.bcc_s(0x62, 'DR_P1')                      # bhi: still first pose
a.w(0x702C)                                 # moveq #$2C,d0
a.L('DR_P1')
a.w(0x4A68, 0x005E)                         # tst.w 94(a0)    knocked left = facing right
a.bcc_s(0x6B, 'DR_FACE')                    # bmi
a.w(0x0640, 0x0043)                         # addi.w #$43,d0  mirrored set
a.L('DR_FACE')
a.w(0x3140, 0x0002)                         # move.w d0,2(a0)
a.jsr(0x27A2)
a.w(0x301F)                                 # move.w (sp)+,d0
a.w(0x205F)                                 # movea.l (sp)+,a0
a.w(0x3140, 0x0002)                         # move.w d0,2(a0)
a.w(0x4E75)

# ---- HUD life bar: drawn after the FOOD counter (hook at $11CD4), or in place of the timer draw
a.L('LIFE2')
a.jsr(0x31AC)                               # the FOOD digits this call replaced
# ...falls straight through into LIFEBAR
# 3 bananas (frame $231 tiles) in HUD rows 25-26; spent ones drawn grey.
def vcmd(addr): return 0x40000000 | ((addr & 0x3FFF) << 16) | (addr >> 14)
BT = BANANA_VRAM // 32
if SFX_TEST:
    a.L('LIFEBAR')
    a.w(0x48E7, 0xFFFE)                     # movem.l d0-d7/a0-a6,-(sp)
    a.lea_lab('SFXDESC', 1)                 # lea SFXDESC,a1  -> becomes 'lea ...,a1'? fixed below
    a.w(0x2C59)                             # movea.l (a1)+,a6
    a.w(0x3611)                             # move.w (a1),d3
    a.w(0x7C00)                             # moveq #0,d6
    a.w(0x3C39); a.l(0xFF1D2E)              # move.w ($FF1D2E).l,d6
    if SFX_BASE: a.w(0x0646, SFX_BASE)      # addi.w #base,d6
    a.jsr(0x43E4)                           # binary -> BCD
    a.jsr(0x31AC)                           # draw 2 digits
    a.w(0x4CDF, 0x7FFF)                     # movem.l (sp)+,d0-d7/a0-a6
    a.w(0x4E75)
    a.L('SFXDESC'); a.l(0xA000 + 26*128 + 13*2); a.w(0x8000)
    a.L('LIFEBAR_REAL')
a.L('LIFEBAR' if not SFX_TEST else 'LIFEBAR_UNUSED')
a.w(0x40E7)                                 # move sr,-(sp)
a.w(0x48E7, 0xF0E0)                         # movem.l d0-d3/a0-a2,-(sp)
a.w(0x46FC, 0x2700)                         # move #$2700,sr
a.w(0x43F9); a.l(0xC00004)                  # lea $C00004,a1
a.w(0x45F9); a.l(0xC00000)                  # lea $C00000,a2
a.w(0x22BC); a.l(vcmd(BANANA_VRAM))         # move.l #cmd,(a1)
a.lea_lab('BANANAS', 0)                     # lea BANANAS,a0
a.w(0x703F)                                 # moveq #63,d0
a.L('LB_UP'); a.w(0x2498)                   # move.l (a0)+,(a2)
a.w(0x51C8); a.fix.append(('w', len(a.b), 'LB_UP')); a.w(0)   # dbf d0,LB_UP
a.w(0x7200 | MAX_HITS)                      # moveq #MAX,d1
a.w(0x9279); a.l(0xFF1D2E)                  # sub.w ($FF1D2E).l,d1   bananas left
for row, (t0, t1) in ((25, (0, 2)), (26, (1, 3))):
    a.w(0x22BC); a.l(vcmd(0xA000 + row*128 + HUD_COL*2))   # move.l #cmd,(a1)
    a.w(0x7400)                             # moveq #0,d2   banana index
    lab = f'LB_R{row}'; a.L(lab)
    a.w(0x363C, 0xE000 | (BT + 0))          # move.w #yellow base,d3
    a.w(0xB441)                             # cmp.w d1,d2
    a.bcc_s(0x6D, lab + 'Y')                # blt: still have it
    a.w(0x363C, 0xE000 | (BT + 4))          # grey base
    a.L(lab + 'Y')
    a.w(0x3003); a.w(0x0640, t0); a.w(0x3480)   # move.w d3,d0 / addi.w #t0,d0 / move.w d0,(a2)
    a.w(0x3003); a.w(0x0640, t1); a.w(0x3480)   # right column
    a.w(0x5242)                             # addq.w #1,d2
    a.w(0x0C42, MAX_HITS)                   # cmpi.w #MAX,d2
    a.bcc_s(0x6D, lab)                      # blt
a.w(0x4CDF, 0x070F)                         # movem.l (sp)+,d0-d3/a0-a2
a.w(0x46DF)                                 # move (sp)+,sr
a.w(0x4E75)
a.L('BANANAS')
a.b += BANANA_TILES

# ---- double jump (hooked at $9882: move.w 54(a0),d0 / btst #2,d0)
# The game clears the jump-press bit whenever Toki isn't on the ground ($989A).
# Let one fresh press through per airtime.
a.L('DJ')
a.w(0x3028, 0x0036)                         # move.w 54(a0),d0
a.w(0x0800, 0x0002)                         # btst #2,d0        on ground?
a.bcc_s(BNE, 'DJ_GROUND')
a.w(0x082C, 0x0004, 0x0001)                 # btst #4,1(a4)     jump just pressed?
a.bcc_s(BEQ, 'DJ_BLOCK')
a.w(0x4A39); a.l(DJ_FLAG)                   # tst.b flag        already used?
a.bcc_s(BNE, 'DJ_BLOCK')
a.w(0x4A68, 0x005C)                         # tst.w 92(a0)      in knockback?
a.bcc_s(BNE, 'DJ_BLOCK')
a.w(0x0828, 0x0000, 0x0036)                 # btst #0,54(a0)    dying?
a.bcc_s(BNE, 'DJ_BLOCK')
a.w(0x13FC, 0x0001); a.l(DJ_FLAG)           # move.b #1,flag
a.w(0x588F)                                 # addq.l #4,sp
a.jmp(0x989E)                               # skip the mask -> jump code runs
a.L('DJ_BLOCK')
a.w(0x44FC, 0x0004)                         # move #4,ccr  (Z=1 -> caller masks the press)
a.w(0x4E75)
a.L('DJ_GROUND')
a.w(0x4239); a.l(DJ_FLAG)                   # clr.b flag
a.w(0x0800, 0x0002)                         # btst #2,d0   (restore Z=0)
a.w(0x4E75)

# ---- keep the hit count across section changes (hooked at $2820, the object-area clear)
# The game wipes $FF1CD4-$FF43D2 (player + all objects) when it redraws for a new section,
# which used to refill the hearts. Death already resets the count via KILL.
a.L('CLEARKEEP')
a.w(0x3F39); a.l(0xFF1D2E)                  # move.w ($FF1D2E).l,-(sp)   hits taken
a.w(0x41F9); a.l(0xFF1CD4)                  # lea $FF1CD4,a0
a.w(0x43F9); a.l(0xFF43D2)                  # lea $FF43D2,a1
a.w(0x7000)                                 # moveq #0,d0
a.L('CK_LOOP')
a.w(0x10C0)                                 # move.b d0,(a0)+
a.w(0xB1C9)                                 # cmpa.l a1,a0
a.bcc_s(BNE, 'CK_LOOP')
a.w(0x33DF); a.l(0xFF1D2E)                  # move.w (sp)+,($FF1D2E).l
a.w(0x4E75)

# ---- hearts refill when Toki respawns, not the moment he dies
# (hooked at $93FA: jsr $12276, the lives decrement that only runs after a death)
a.L('RESPAWN')
a.w(0x4279); a.l(0xFF1D2E)                  # clr.w ($FF1D2E).l   hits taken -> full hearts
a.jmp(0x12276)                              # lives - 1, as before

# ---- Monkey Biz: practice mode on the title menu
# Item 3 on the title menu (the idle demo moves from index 3 to 4). Starts a 1-player game with the
# game's own pause-menu level select (hold B) and weapon select (hold C) switched on; scores are
# kept out of the top score and the ranking. Starting a normal game switches it all off again.
def text_row(t): return t.ljust(16)[:16].encode('ascii')
# title menu: items in order. With a save on the cartridge, CONTINUE is added at the top.
MENU_PLAIN = ['1P', '2P'] + (['MB'] if MONKEY_BIZ else []) + ['OPT']
MENU_CONT = ['CONT'] + MENU_PLAIN
_names = {'1P': '1 PLAYER START', 'CONT': 'CONTINUE', '2P': '2 PLAYER START', 'MB': 'MONKEY BIZ', 'OPT': 'OPTIONS'}
def menu_text(items):
    rows = []
    for k in items: rows += ['  ' + _names[k], '']
    rows = rows[:-1]
    a.l(0x0000C79A); a.w(0x8000, 0x000F, len(rows) - 1)   # VRAM, attr, width-1, rows-1
    a.b += b''.join(text_row(t) for t in rows)
a.L('MENUTEXT'); menu_text(MENU_PLAIN)
a.L('MENUTEXT_C'); menu_text(MENU_CONT)
a.L('MENUSEL')                              # $77FE: pick the menu text (and item count) for this cartridge
a.w(0x4239); a.l(MENU_HAS)                  # clr.b MENU_HAS
a.w(0x33FC, len(MENU_PLAIN)); a.l(MENU_N)   # move.w #n,MENU_N
a.lea_lab('MENUTEXT', 1)                         # lea MENUTEXT,a1
if SAVES:
    a.bcc_w(BSR, 'SV_ENSURE')
    a.w(0x0C39, 0x0001); a.l(SV_STATE)
    a.bcc_s(BNE, 'MS_X')
    a.w(0x4A39); a.l(SV_BUF + 5)            # has a continue point?
    a.bcc_s(BEQ, 'MS_X')
    a.w(0x13FC, 0x0001); a.l(MENU_HAS)
    a.w(0x33FC, len(MENU_CONT)); a.l(MENU_N)
    a.lea_lab('MENUTEXT_C', 1)                   # lea MENUTEXT_C,a1
    a.L('MS_X')
a.w(0x4E75)
a.L('MENUWRAP')                             # $7CBE: wrap the cursor to the current item count
a.bcc_s(BPL, 'MW_POS')
a.w(0x3039); a.l(MENU_N); a.w(0x5340, 0x4E75)    # move.w MENU_N,d0 / subq.w #1,d0 / rts
a.L('MW_POS')
a.w(0xB079); a.l(MENU_N)                    # cmp.w MENU_N,d0
a.bcc_s(0x6D, 'MW_X')                       # blt
a.w(0x7000)
a.L('MW_X')
a.w(0x4E75)
a.L('MENUDEMO')                             # $7792: idle demo index = item count
a.w(0x33F9); a.l(MENU_N); a.l(0xFF0238)     # move.w MENU_N,($FF0238).l
a.w(0x4E75)
a.L('MENU')                                 # replaces the title menu dispatch at $78A8
if MONKEY_BIZ:
    a.w(0x4A39); a.l(MBM_ON)                # Monkey Biz screen: START was chosen
    a.bcc_s(BEQ, 'MN_MAIN')
    a.w(0x4239); a.l(MBM_ON)
    a.w(0x0239, 0x003C); a.l(MB_FLAG)       # andi.b #$3C,MB_FLAG   (no cheat bits, no continue)
    a.w(0x0039, 0x0080); a.l(MB_FLAG)       # ori.b #$80,MB_FLAG    Monkey Biz run
    a.w(0x13FC, 0x0001); a.l(MBM_PEND)      # start at the chosen place
    a.jmp(0x78C8)                           # 1 player start
    a.L('MN_MAIN')
a.w(0x3039); a.l(0xFF0238)                  # move.w ($FF0238).l,d0
a.w(0xB079); a.l(MENU_N)                    # cmp.w MENU_N,d0   idle demo?
a.bcc_s(BNE, 'MN_NOTDEMO')
a.jmp(0x7914)
a.L('MN_NOTDEMO')
a.w(0x0839, 0x0007); a.l(MB_FLAG)           # btst #7,(MB_FLAG).l   coming from Monkey Biz?
a.bcc_s(BEQ, 'MN_GO')
a.w(0x0239, 0x003C); a.l(MB_FLAG)           # andi.b #$3C,(MB_FLAG).l   level/weapon select, MB, continue off
a.L('MN_GO')
_act = {'1P': (None, 0x78C8), 'CONT': (0x40, 0x78C8), '2P': (None, 0x78E4), 'MB': (0x80, 0x78C8), 'OPT': (None, 0x7900)}
def dispatch(items, tag):
    for _i, _k in enumerate(items):
        a.w(0x0C40, _i)                     # cmpi.w #i,d0
        a.bcc_s(BNE, 'MN_%s%d' % (tag, _i + 1))
        _or, _tgt = _act[_k]
        if _or: a.w(0x0039, _or); a.l(MB_FLAG)   # ori.b #flags,(MB_FLAG).l
        a.jmp(_tgt)
        a.L('MN_%s%d' % (tag, _i + 1))
    a.jmp(0x78C8)
a.w(0x4A39); a.l(MENU_HAS)
a.bcc_w(BNE, 'MN_C')
dispatch(MENU_PLAIN, 'P')
a.L('MN_C')
dispatch(MENU_CONT, 'C')
if MONKEY_BIZ:
    # ---- Monkey Biz screen (title menu state $18, hooked at the Start check $783A)
    _mb_rows = ['  STAGE', '', '  AREA', '', '  WEAPON', '', '  START', '', '  EXIT']
    a.L('MBM_TPL')
    a.l(0x0000C79A); a.w(0x8000, 0x000F, len(_mb_rows) - 1)
    a.b += b''.join(text_row(t) for t in _mb_rows)
    a.L('MBM_BLANK')                        # clears all 9 rows (the main menu is shorter)
    a.l(0x0000C79A); a.w(0x8000, 0x000F, len(_mb_rows) - 1)
    a.b += b' ' * (16 * len(_mb_rows))
    a.L('MBM_ANAMES'); a.b += b''.join(n.ljust(6).encode('ascii') for n in MB_AREAS)
    # the HUD's weapon icons: 24 tiles at the head of the block at $57AA2 (tiles $5C0-$5D7 in play),
    # uploaded to the same VRAM slots (unused on the title) with the stage 1 HUD colours in palette line 2
    _icons = _decomp(_src, T(0x57AA2))[:24 * 32] if _src else bytes(24 * 32)
    a.L('MBM_ICONS'); a.b += _icons
    a.L('MBM_IPAL'); a.w(0x000, 0x0EE, 0x08E, 0x04E, 0xCCC, 0x000, 0x4AC, 0x28A, 0x068, 0x024, 0x4AC, 0x068, 0x002, 0x0EE, 0x08E, 0x0A0)
    a.L('MBM_ITAB')                         # per weapon: 2x2 tile words, row by row (as the HUD table at $57F2)
    for t in (None, 0x5D4, 0x5C0, 0x5D0, 0x5CC, 0x5C8, 0x5C4):
        a.w(*((0, 0, 0, 0) if t is None else (0xC000 | t, 0xC000 | (t + 2), 0xC000 | (t + 1), 0xC000 | (t + 3))))
    def _vdpw(addr): return 0x40000000 | ((addr & 0x3FFF) << 16) | (addr >> 14)
    _ICON_AT = 0xC79A + 4 * 0x80 + 17 * 2   # WEAPON row, just right of the name
    a.L('MBM_PUTICON')                      # a0 -> 4 tile words
    a.w(0x40E7, 0x46FC, 0x2700)             # move sr,-(sp) / move #$2700,sr
    a.w(0x23FC); a.l(_vdpw(_ICON_AT)); a.l(0xC00004)
    a.w(0x33D8); a.l(0xC00000); a.w(0x33D8); a.l(0xC00000)
    a.w(0x23FC); a.l(_vdpw(_ICON_AT + 0x80)); a.l(0xC00004)
    a.w(0x33D8); a.l(0xC00000); a.w(0x33D8); a.l(0xC00000)
    a.w(0x46DF, 0x4E75)                     # move (sp)+,sr / rts
    a.L('MBM_LOADICONS')                    # tiles + colours, when the screen opens
    a.w(0x48E7, 0x80C0)                     # movem.l d0/a0-a1,-(sp)
    a.lea_lab('MBM_IPAL', 0)
    a.w(0x43F9); a.l(0xFFF040); a.w(0x700F) # palette buffer line 2 (unused on the title)
    a.L('ML_P'); a.w(0x32D8); a.dbf(0, 'ML_P')
    a.w(0x40E7, 0x46FC, 0x2700)
    a.w(0x23FC); a.l(_vdpw(0x5C0 * 32)); a.l(0xC00004)
    a.lea_lab('MBM_ICONS', 0)
    a.w(0x303C, 24 * 8 - 1)                 # move.w #191,d0
    a.L('ML_T'); a.w(0x23D8); a.l(0xC00000); a.dbf(0, 'ML_T')
    a.w(0x46DF)
    a.w(0x4CDF, 0x0301)
    a.w(0x4E75)
    a.L('MBM_WNAMES'); a.b += b''.join(n.ljust(6).encode('ascii') for n in MB_WEAPONS)
    a.L('MBM_DRAW')                         # build the screen text in RAM and draw it
    a.w(0x48E7, 0xC0C0)                     # movem.l d0-d1/a0-a1,-(sp)
    a.lea_lab('MBM_TPL', 0)
    a.w(0x43F9); a.l(MBM_BUF)
    a.w(0x704C)                             # moveq #76,d0   (77 words)
    a.L('MD_CP'); a.w(0x32D8); a.dbf(0, 'MD_CP')             # move.w (a0)+,(a1)+
    a.w(0x1039); a.l(MBM_STG); a.w(0x0600, 0x0031)           # stage + '1'
    a.w(0x13C0); a.l(MBM_BUF + 10 + 0 * 16 + 10)
    for lab, var, row in (('MBM_ANAMES', MBM_AREA, 2), ('MBM_WNAMES', MBM_WPN, 4)):
        a.lea_lab(lab, 0)
        a.w(0x7000, 0x1039); a.l(var); a.w(0xC0FC, 0x0006, 0xD0C0)   # moveq #0,d0 / move.b var,d0 / mulu #6,d0 / adda.w d0,a0
        a.w(0x43F9); a.l(MBM_BUF + 10 + row * 16 + 10)
        a.w(0x7005)
        a.L('MD_N%d' % row); a.w(0x12D8); a.dbf(0, 'MD_N%d' % row)
    a.w(0x43F9); a.l(MBM_BUF)
    a.jsr(0x30B2)                           # draw text descriptor (a1)
    a.w(0x7000, 0x1039); a.l(MBM_WPN); a.w(0xE748)   # weapon * 8
    a.lea_lab('MBM_ITAB', 0); a.w(0xD0C0)
    a.bcc_w(BSR, 'MBM_PUTICON')
    a.w(0x4CDF, 0x0303)
    a.w(0x4E75)

    a.L('MBM_INPUT')                        # replaces jsr $7B00 (title menu Start check)
    a.w(0x48E7, 0xE0C0)                     # movem.l d0-d2/a0-a1,-(sp)
    a.w(0x4A39); a.l(MBM_ON)
    a.bcc_w(BNE, 'MI_ON')
    # main menu: Start on MONKEY BIZ opens the screen
    a.w(0x0839, 0x0007); a.l(0xFFF4E1)      # btst #7,(pressed).l   Start
    a.bcc_w(BEQ, 'MI_ORIG')
    a.w(0x7002); a.w(0xD039); a.l(MENU_HAS) # moveq #2,d0 / add.b MENU_HAS,d0   MONKEY BIZ row
    a.w(0xB079); a.l(0xFF0238)              # cmp.w cursor,d0
    a.bcc_w(BNE, 'MI_ORIG')
    a.w(0x700D); a.jsr(0x40BC)              # select sound
    a.w(0x33F9); a.l(0xFF0238); a.l(MBM_SAVEC)
    a.w(0x33F9); a.l(MENU_N); a.l(MBM_SAVEN)
    a.w(0x13FC, 0x0001); a.l(MBM_ON)
    a.w(0x4279); a.l(0xFF0238)              # cursor on STAGE
    a.w(0x33FC, 0x0005); a.l(MENU_N)        # 5 rows
    a.bcc_w(BSR, 'MBM_LOADICONS')
    a.bcc_w(BSR, 'MBM_DRAW')
    a.bcc_w(BRA, 'MI_X')
    a.L('MI_ORIG')
    a.w(0x4CDF, 0x0307)
    a.jmp(0x7B00)
    a.L('MI_ON')                            # Monkey Biz screen open
    a.w(0x0839, 0x0004); a.l(0xFFF4E1)      # B: back
    a.bcc_w(BNE, 'MI_EXIT')
    a.w(0x3039); a.l(0xFF0238)              # d0 = row
    a.w(0x1239); a.l(0xFFF4E1)
    a.w(0x0201, 0x00E0)                     # Start / A / C pressed?
    a.bcc_s(BEQ, 'MI_LR')
    a.w(0x0C40, 0x0003)
    a.bcc_s(BNE, 'MI_NS')
    a.w(0x700D); a.jsr(0x40BC)              # START: select sound, fade, then MENU starts the game
    a.w(0x33FC, 0x001C); a.l(0xFF00F0)
    a.bcc_w(BRA, 'MI_X')
    a.L('MI_NS')
    a.w(0x0C40, 0x0004)
    a.bcc_w(BEQ, 'MI_EXIT')
    a.w(0x7201)                             # on a value row: step it forward
    a.bcc_s(BRA, 'MI_STEP')
    a.L('MI_LR')
    a.w(0x3239); a.l(0xFFF4E8)              # left/right pressed: -1/0/+1
    a.bcc_w(BEQ, 'MI_X')
    a.L('MI_STEP')                          # d0 = row, d1 = step
    for row, var, n in ((0, MBM_STG, 9), (1, MBM_AREA, len(MB_AREAS)), (2, MBM_WPN, len(MB_WEAPONS))):
        a.w(0x0C40, row)
        a.bcc_s(BNE, 'MI_R%d' % row)
        a.w(0x1439); a.l(var); a.w(0xD401)  # move.b var,d2 / add.b d1,d2
        a.bcc_s(BPL, 'MI_P%d' % row)
        a.w(0x7400 | (n - 1))               # below 0: wrap to the last
        a.L('MI_P%d' % row)
        a.w(0x0C02, n)                      # cmpi.b #n,d2
        a.bcc_s(0x6D, 'MI_S%d' % row)       # blt
        a.w(0x7400)
        a.L('MI_S%d' % row)
        a.w(0x13C2); a.l(var)
        a.bcc_w(BSR, 'MBM_DRAW')
        a.bcc_w(BRA, 'MI_X')
        a.L('MI_R%d' % row)
    a.bcc_w(BRA, 'MI_X')
    a.L('MI_EXIT')                          # back to the main menu
    a.w(0x4239); a.l(MBM_ON)
    a.lea_lab('MBM_ITAB', 0)                # weapon 0 = no icon: clears it
    a.bcc_w(BSR, 'MBM_PUTICON')
    a.lea_lab('MBM_BLANK', 1)
    a.jsr(0x30B2)
    a.bcc_w(BSR, 'MENUSEL')                 # main menu text -> a1
    a.jsr(0x30B2)
    a.w(0x33F9); a.l(MBM_SAVEC); a.l(0xFF0238)
    a.w(0x33F9); a.l(MBM_SAVEN); a.l(MENU_N)
    a.L('MI_X')
    a.w(0x4CDF, 0x0307)                     # movem.l (sp)+,d0-d2/a0-a1
    a.w(0x4E75)

a.L('TOPSCORE')                             # replaces move.l ($FF000A).l,d0 at $9762
a.w(0x0839, 0x0007); a.l(MB_FLAG)           # btst #7,(MB_FLAG).l
a.bcc_s(BNE, 'TS_SKIP')
a.w(0x2039); a.l(0xFF000A)                  # move.l ($FF000A).l,d0
a.w(0x4E75)
a.L('TS_SKIP')
a.w(0x588F); a.jmp(0x977A)                  # skip the top-score update
a.L('RANKCHK')                              # replaces move.l ($FF1B7E).l,d1 at $8E14
a.w(0x0839, 0x0007); a.l(MB_FLAG)           # btst #7,(MB_FLAG).l
a.bcc_s(BNE, 'RK_SKIP')
a.w(0x2239); a.l(0xFF1B7E)                  # move.l ($FF1B7E).l,d1
a.w(0x4E75)
a.L('RK_SKIP')
a.w(0x588F)                                 # drop our return: return from the ranking routine
a.w(0x33FC, 0xFFFF); a.l(0xFF00C2)          # move.w #-1,($FF00C2).l   'no rank'
a.w(0x4E75)

# ---- fix an original-game crash: bounce shot fired while standing on a slope
# The bounce shot's launch angle comes from a word table indexed by (Toki's angle >> 5). The code
# assumes the angle is a multiple of $40, but on a slope it isn't (e.g. $28, $128), the index goes odd
# and the 68000 takes an ADDRESS ERROR. Round the angle down to its $40 step first (hooked at $EBFE).
a.L('BOUNCEANG')
a.w(0x0242, 0x01C0)                         # andi.w #$1C0,d2
a.w(0xEA4A)                                 # lsr.w #5,d2   -> even offset 0..14
a.w(0x2F0E)                                 # move.l a6,-(sp)
a.w(0x4DF9); a.l(T(0xEC40))                 # lea (angle table).l,a6
a.w(0x3436, 0x2000)                         # move.w 0(a6,d2.w),d2
a.w(0x2C5F)                                 # movea.l (sp)+,a6
a.w(0x4E75)

# ---- battery save (SAVES): one 80-byte record in save RAM (odd bytes from $200001)
#   0 'TOKI'  4 version  5 has-continue  6 visited sections (long, bit = stage*3+sub)
#   10 the game's own 68-byte checkpoint record for player 1 ($FF1BD4)  78 checksum
# Written whenever play reaches a new section (furthest section reached = the CONTINUE point;
# every section entered = unlocked in Monkey Biz). No save RAM -> the game plays as before.
if SAVES:
    a.L('SV_ENSURE')                        # read + validate save RAM once
    a.w(0x48E7, 0xF0C0)                     # movem.l d0-d3/a0-a1,-(sp)
    a.w(0x4A39); a.l(SV_STATE)              # tst.b SV_STATE
    a.bcc_w(BNE, 'SE_DONE')
    a.w(0x13FC, 0x0001); a.l(0xA130F1)      # move.b #1,($A130F1).l   save RAM on (harmless without a mapper)
    a.w(0x43F9); a.l(SRAM + 0x3FFE)         # lea (last save byte).l,a1
    a.w(0x1411)                             # move.b (a1),d2
    a.w(0x76A5)                             # moveq #-$5B,d3   ($A5)
    a.w(0x1283, 0x4E71)                     # move.b d3,(a1) / nop
    a.w(0x1211, 0xB203)                     # move.b (a1),d1 / cmp.b d3,d1   (no $A5 in the prefetch: open bus can't fake it)
    a.bcc_s(BNE, 'SE_NO')
    a.w(0x765A)                             # moveq #$5A,d3
    a.w(0x1283, 0x4E71, 0x1211, 0xB203)
    a.bcc_s(BNE, 'SE_NO')
    a.w(0x1282)                             # move.b d2,(a1)
    a.w(0x41F9); a.l(SRAM)                  # lea SRAM,a0
    a.w(0x43F9); a.l(SV_BUF)                # lea SV_BUF,a1
    a.w(0x704F)                             # moveq #79,d0
    a.L('SE_RD'); a.w(0x12D0, 0x5488); a.dbf(0, 'SE_RD')     # move.b (a0),(a1)+ / addq.l #2,a0
    a.w(0x0CB9); a.l(0x544F4B49); a.l(SV_BUF)                # cmpi.l #'TOKI',SV_BUF
    a.bcc_s(BNE, 'SE_FRESH')
    a.w(0x0C39, 0x0001); a.l(SV_BUF + 4)                     # cmpi.b #1,SV_BUF+4
    a.bcc_s(BNE, 'SE_FRESH')
    a.bcc_w(BSR, 'SV_SUM')
    a.w(0xB279); a.l(SV_BUF + 78)                            # cmp.w SV_BUF+78,d1
    a.bcc_s(BEQ, 'SE_OK')
    a.L('SE_FRESH')
    a.w(0x43F9); a.l(SV_BUF); a.w(0x7013)                    # lea SV_BUF,a1 / moveq #19,d0
    a.L('SE_CL'); a.w(0x4299); a.dbf(0, 'SE_CL')             # clr.l (a1)+
    a.w(0x23FC); a.l(0x544F4B49); a.l(SV_BUF)                # move.l #'TOKI',SV_BUF
    a.w(0x13FC, 0x0001); a.l(SV_BUF + 4)                     # move.b #1,SV_BUF+4
    a.L('SE_OK')
    a.w(0x13FC, 0x0001); a.l(SV_STATE)
    a.bcc_s(BRA, 'SE_DONE')
    a.L('SE_NO')
    a.w(0x13FC, 0x0002); a.l(SV_STATE)
    a.L('SE_DONE')
    a.w(0x4CDF, 0x030F)                     # movem.l (sp)+,d0-d3/a0-a1
    a.w(0x4E75)

    a.L('SV_SUM')                           # d1 = checksum of SV_BUF[0..77]   (uses d0,d2,a1)
    a.w(0x43F9); a.l(SV_BUF)
    a.w(0x7200, 0x7400, 0x704D)             # moveq #0,d1 / moveq #0,d2 / moveq #77,d0
    a.L('SS_L'); a.w(0x1419, 0xD242); a.dbf(0, 'SS_L')       # move.b (a1)+,d2 / add.w d2,d1
    a.w(0x0A41, 0x5AA5)                     # eori.w #$5AA5,d1
    a.w(0x4E75)

    a.L('SV_WRITE')                         # checksum + copy SV_BUF to save RAM   (uses d0-d2,a0,a1)
    a.bcc_w(BSR, 'SV_SUM')
    a.w(0x33C1); a.l(SV_BUF + 78)           # move.w d1,SV_BUF+78
    a.w(0x43F9); a.l(SV_BUF); a.w(0x41F9); a.l(SRAM); a.w(0x704F)
    a.L('SW_L'); a.w(0x1099, 0x5488); a.dbf(0, 'SW_L')       # move.b (a1)+,(a0) / addq.l #2,a0
    a.w(0x4E75)

    a.L('SAVEBODY')                         # every frame of the 1P/2P game loop (from FRAMEHOOK)
    a.w(0x0C79, 0x0028); a.l(0xFF00F0)      # cmpi.w #$28,($FF00F0).l   playing?
    a.bcc_w(BNE, 'SC_OUT')
    a.w(0x4A79); a.l(0xFF1B6C)              # tst.w ($FF1B6C).l   player 1 only
    a.bcc_w(BNE, 'SC_OUT')
    a.w(0x0839, 0x0000); a.l(0xFF00E7)      # btst #0,($FF00E7).l   2-player game?
    a.bcc_w(BNE, 'SC_OUT')
    a.w(0x0839, 0x0007); a.l(MB_FLAG)       # btst #7,MB_FLAG   not in Monkey Biz
    a.bcc_w(BNE, 'SC_OUT')
    a.w(0x0C39, 0x0003); a.l(0xFF1B8B)      # cmpi.b #3,sub   boss arena: not a save point
    a.bcc_w(BCC, 'SC_OUT')
    a.w(0x7000, 0x1039); a.l(0xFF1B8A)      # moveq #0,d0 / move.b stage,d0
    a.w(0xC0FC, 0x0003)                     # mulu #3,d0
    a.w(0x7200, 0x1239); a.l(0xFF1B8B)      # moveq #0,d1 / move.b sub,d1
    a.w(0xD041)                             # add.w d1,d0   section index
    a.w(0x0C40, 27)
    a.bcc_w(BCC, 'SC_OUT')
    a.w(0x5240, 0xB079); a.l(SV_SHADOW)     # addq.w #1,d0 / cmp.w SV_SHADOW,d0
    a.bcc_w(BEQ, 'SC_OUT')
    a.w(0x33C0); a.l(SV_SHADOW); a.w(0x5340)  # move.w d0,SV_SHADOW / subq.w #1,d0
    a.bcc_w(BSR, 'SV_ENSURE')
    a.w(0x0C39, 0x0001); a.l(SV_STATE)
    a.bcc_w(BNE, 'SC_OUT')
    a.w(0x2239); a.l(SV_BUF + 6); a.w(0x01C1); a.w(0x23C1); a.l(SV_BUF + 6)   # visited |= 1<<d0
    a.w(0x4A39); a.l(SV_BUF + 5)            # tst.b has-continue
    a.bcc_s(BEQ, 'SC_NEW')
    a.w(0x7200, 0x1239); a.l(SV_BUF + 16); a.w(0xC2FC, 0x0003)   # saved stage*3
    a.w(0x7400, 0x1439); a.l(SV_BUF + 17); a.w(0xD242)           # + saved sub
    a.w(0xB041)                             # cmp.w d1,d0
    a.bcc_s(BLS, 'SC_WR')                   # not further than the continue point: just the visited bit
    a.L('SC_NEW')
    a.jsr(0x12066)                          # the game's own 'store checkpoint record'
    a.w(0x41F9); a.l(0xFF1BD4); a.w(0x43F9); a.l(SV_BUF + 10); a.w(0x7243)   # lea record,a0 / lea buf,a1 / moveq #67,d1
    a.L('SC_CP'); a.w(0x12D8); a.dbf(1, 'SC_CP')
    a.w(0x4279); a.l(SV_BUF + 10 + 22)      # clr.w (record checkpoint position): start of the section
    a.w(0x13FC, 0x0001); a.l(SV_BUF + 5)
    a.L('SC_WR')
    a.bcc_w(BSR, 'SV_WRITE')
    a.L('SC_OUT')
    a.w(0x4E75)

    a.L('CONTLOAD')                         # CONTINUE -> load the saved record first
    a.w(0x08B9, 0x0006); a.l(MB_FLAG)       # bclr #6,MB_FLAG
    a.bcc_s(BEQ, 'CL_GO')
    a.w(0x48E7, 0xC0C0)                     # movem.l d0-d1/a0-a1,-(sp)
    a.bcc_w(BSR, 'SV_ENSURE')
    a.w(0x0C39, 0x0001); a.l(SV_STATE)
    a.bcc_s(BNE, 'CL_X')
    a.w(0x4A39); a.l(SV_BUF + 5)
    a.bcc_s(BEQ, 'CL_X')
    a.w(0x1239); a.l(0xFF1BD4 + 4)          # move.b (new game's lives),d1
    a.w(0x41F9); a.l(SV_BUF + 10); a.w(0x43F9); a.l(0xFF1BD4); a.w(0x7043)
    a.L('CL_CP'); a.w(0x12D8); a.dbf(0, 'CL_CP')
    a.w(0xB239); a.l(0xFF1BD4 + 4)          # cmp.b (saved lives),d1
    a.bcc_s(BLS, 'CL_X')                    # saved >= starting lives: keep
    a.w(0x13C1); a.l(0xFF1BD4 + 4)          # else continue with the starting lives
    a.L('CL_X')
    a.w(0x4CDF, 0x0303)                     # movem.l (sp)+,d0-d1/a0-a1
    a.L('CL_GO')
    a.jmp(0x11FAC)


if MONKEY_BIZ or SAVES:
    a.L('STARTLOAD')                        # game start ($9236), just before the game loads the checkpoint record
    if MONKEY_BIZ:
        a.w(0x4A39); a.l(MBM_PEND)
        a.bcc_s(BEQ, 'SL_C')
        a.w(0x13F9); a.l(MBM_STG); a.l(0xFF1BD4 + 6)    # record: stage
        a.w(0x13F9); a.l(MBM_AREA); a.l(0xFF1BD4 + 7)   #         area (3 = boss arena)
        a.w(0x4279); a.l(0xFF1BD4 + 22)                 #         from its start point
        a.jmp(0x11FAC)
        a.L('SL_C')
    if SAVES: a.bcc_w(BRA, 'CONTLOAD')
    else: a.jmp(0x11FAC)

if RUN or SAVES or MONKEY_BIZ:
    a.L('FRAMEHOOK')                        # $91B0: once per frame of the 1P/2P game loop
    a.w(0x48E7, 0xF8F0)                     # movem.l d0-d4/a0-a3,-(sp)
    if RUN:   # double-tap detector, timed in frames
        a.w(0x1039); a.l(0xFFF4E5)          # move.b (d-pad left/right: -1/0/1),d0
        a.w(0x1239); a.l(RUN_PREV)          # move.b RUN_PREV,d1
        a.w(0xB200)                         # cmp.b d0,d1
        a.bcc_s(BEQ, 'FH_SAME')
        a.w(0x4A01)                         # tst.b d1
        a.bcc_s(BEQ, 'FH_PRESS')
        a.w(0x13C1); a.l(RUN_LAST)          # released (or reversed): remember the direction
        a.w(0x4239); a.l(RUN_T)             # clr.b RUN_T
        a.w(0x4239); a.l(RUN_ON)            # letting go ends a run
        a.L('FH_PRESS')
        a.w(0x13C0); a.l(RUN_PREV)
        a.w(0x4A00)
        a.bcc_s(BEQ, 'FH_SAME')
        a.w(0xB039); a.l(RUN_LAST)          # cmp.b RUN_LAST,d0   same direction as the last tap?
        a.bcc_s(BNE, 'FH_SAME')
        a.w(0x0C39, RUN_WINDOW); a.l(RUN_T)
        a.bcc_s(BCC, 'FH_SAME')
        a.w(0x13FC, 0x0001); a.l(RUN_ON)    # run!
        a.L('FH_SAME')
        a.w(0x4A00)
        a.bcc_s(BNE, 'FH_RD')
        a.w(0x0C39, 0x00FF); a.l(RUN_T)     # count released frames (stop at 255)
        a.bcc_s(BEQ, 'FH_RD')
        a.w(0x5239); a.l(RUN_T)
        a.L('FH_RD')
    if MONKEY_BIZ:   # Monkey Biz start: hand over the chosen weapon once play begins
        a.w(0x4A39); a.l(MBM_PEND)
        a.bcc_s(BEQ, 'FH_NW')
        a.w(0x0C79, 0x0028); a.l(0xFF00F0)  # playing?
        a.bcc_s(BNE, 'FH_NW')
        a.w(0x4239); a.l(MBM_PEND)
        a.w(0x13F9); a.l(MBM_WPN); a.l(0xFF1B89)
        a.w(0x13FC, 0x001E); a.l(0xFF1B88)  # same timer the game's weapon select gives
        a.L('FH_NW')
    if SAVES:
        a.bcc_w(BSR, 'SAVEBODY')
    a.w(0x4CDF, 0x0F1F)                     # movem.l (sp)+,d0-d4/a0-a3
    a.w(0x4DF9); a.l(T(0x91C4))             # lea (game loop table).l,a6
    a.w(0x4E75)

code = a.done()
L = a.labels

# ---------------- hooks into original code ----------------
def jsr_b(t): return bytes.fromhex('4EB9') + struct.pack('>I', t)
def jmp_b(t): return bytes.fromhex('4EF9') + struct.pack('>I', t)
patches = [
    # addr, expected original bytes, new bytes, note
    (0x9BEA, '3E2B00004847', jsr_b(L['SPEED']), 'walk speed hook'),
    (0x9D5C, '4EB90000ABF0', jsr_b(L['ENEMYHIT']), 'enemy contact -> HURT'),
    (0xA888, '610003660828', jmp_b(L['SPIKEFLOOR']), 'floor spikes -> HURT + bounce'),
    (0xA9DE, '6100021060DA', jmp_b(L['SPIKECEIL']), 'ceiling spikes -> HURT'),
    (0xABE6, '610000086000', jmp_b(L['SPIKEWALL']), 'wall spikes -> HURT'),
    (0x1B4C6, '4EB90000ABF0', jsr_b(L['HURT']), 'object/projectile hit -> HURT'),
    (0x11F7E, '4EF90000ABF0', jmp_b(L['KILL']), 'time over: kill + reset hits'),
    (0xA1B8, '4A6800526738', jsr_b(L['TICK']), 'i-frame tick hook'),
    (0x9F3E, '524710124880', jsr_b(L['ANIM']), 'walk animation rate hook'),
    (0x9EA6, '7000101AB068', jsr_b(L['ANIMSEL']), 'anim select hook (knockback tileset)'),
    (0x9EAC, '003E', bytes.fromhex('4E71'), 'nop (rest of replaced cmp)'),
    (0xA312, '4EB9000027A2', jsr_b(L['DRAW']), 'player draw hook (tumble pose)'),
    *([(0x11CD4, '4EB9000031AC', jsr_b(L['LIFE2']), 'HUD: FOOD digits, then the life bar'),
       (0x57E8, '0000ACAA', struct.pack('>I', 0xAC80 + ICON_COL*2), 'HUD weapon icon position')]
      if TIMER else
      [(0x11C60, '43F900005788', jsr_b(L['LIFEBAR']), 'HUD: life bar instead of timer'),
       (0x11C66, '2C59', bytes.fromhex('6024'), 'bra.s $11C8C (skip old timer draw)'),
       (0x562C, '54494D45', b'    ', 'HUD label TIME -> blank'),
       (0x5654, '783A7878', b'    ', 'HUD x:xx -> blank')]),
    *([(0x9882, '302800360800', jsr_b(L['DJ']), 'double jump hook'),
       (0x9888, '0002', bytes.fromhex('4E71'), 'nop (rest of btst)')] if DOUBLE_JUMP else []),
    (0x2820, '41F900FF1CD4', jmp_b(L['CLEARKEEP']), 'object clear keeps hit count'),
    *([(0x77FE, '43F900004F86', jsr_b(L['MENUSEL']), 'title menu text (CONTINUE only with a save)'),
       (0x7792, '33FC000300FF0238', jsr_b(L['MENUDEMO']) + b'\x4E\x71', 'idle demo: menu index after the last item'),
       (0x7CBE, '6A00000470020C4000036B0000047000', jsr_b(L['MENUWRAP']) + b'\x4E\x71' * 5, 'title cursor wraps at the item count'),
       (0x78A8, '303900FF0238', jmp_b(L['MENU']), 'title menu dispatch')] if (MONKEY_BIZ or SAVES) else []),
    *([(0x9762, '203900FF000A', jsr_b(L['TOPSCORE']), 'Monkey Biz: no top score'),
       (0x8E14, '223900FF1B7E', jsr_b(L['RANKCHK']), 'Monkey Biz: no ranking entry')] if MONKEY_BIZ else []),
    (0x93FA, '4EB900012276', jsr_b(L['RESPAWN']), 'death -> respawn: refill hearts'),
    *([(0x91B0, '4DF9000091C4', jsr_b(L['FRAMEHOOK']), 'game loop, every frame: run detector, Monkey Biz weapon, save on reaching a new section')] if (RUN or SAVES or MONKEY_BIZ) else []),
    *([(0x9236, '4EB900011FAC', jsr_b(L['STARTLOAD']), 'game start: Monkey Biz start position / CONTINUE record')] if (SAVES or MONKEY_BIZ) else []),
    *([(0x783A, '4EB900007B00', jsr_b(L['MBM_INPUT']), 'title menu: the Monkey Biz screen')] if MONKEY_BIZ else []),
    *([(0xEBFE, 'EA4A343B203E', jsr_b(L['BOUNCEANG']), 'fix: bounce shot on a slope (address error)')] if FIX_BOUNCE_SLOPE else []),
    *([] if TIMER else [(0x11DEC, '4A39', bytes.fromhex('4E75'), 'timer countdown disabled (rts)')]),
    (0xA2B2, '0400', struct.pack('>H', SHOES_TIME), 'shoes duration'),
    (0xA2C4, '0400', struct.pack('>H', STAR_TIME), 'star duration'),
    (0x11380, '0028', struct.pack('>H', WEAPON_TIME), 'weapon duration'),
]

def _masked(b):
    """Blank out pointer-like longs (they legitimately differ between releases)."""
    b = bytearray(b)
    for i in range(0, len(b) - 3, 2):
        if 0x200 <= struct.unpack('>I', b[i:i+4])[0] < 0x80000: b[i:i+4] = bytes(4)
    return bytes(b)

def build(src, dst):
    rom = bytearray(open(src, 'rb').read())
    assert len(rom) == 0x80000
    assert rom[FREE-0x10:FREE+len(code)+0x10] == b'\xFF' * (len(code)+0x20), 'free space not free'
    for jp_addr, exp, new, note in patches:
        addr = T(jp_addr)
        exp = bytes.fromhex(exp)
        cur = bytes(rom[addr:addr+len(new)])
        assert len(exp) == len(new), (hex(jp_addr), note)
        assert _masked(cur) == _masked(exp), ('original code not found', TARGET, hex(addr), cur.hex(), exp.hex(), note)
        rom[addr:addr+len(new)] = new
    rom[FREE:FREE+len(code)] = code
    if SAVES:   # header: battery-backed save RAM, odd bytes $200001-$203FFF
        assert rom[0x1B0:0x1BC] == b' ' * 12, 'header save-RAM field not blank'
        rom[0x1B0:0x1BC] = b'RA\xF8\x20' + struct.pack('>II', 0x200001, 0x203FFF)
    s = sum(struct.unpack('>%dH' % ((len(rom)-0x200)//2), rom[0x200:])) & 0xFFFF
    rom[0x18E:0x190] = struct.pack('>H', s)
    open(dst, 'wb').write(rom)
    return rom

def ips(orig, new, path):
    out = bytearray(b'PATCH'); i = 0; n = len(orig)
    while i < n:
        if orig[i] == new[i]: i += 1; continue
        j = i
        while j < n and j - i < 0xFFFF and (orig[j] != new[j] or (j+1 < n and orig[j+1] != new[j+1] and j+1-i < 0xFFFF)):
            j += 1
        if i == 0x454F46: i -= 1   # avoid 'EOF' offset
        out += struct.pack('>I', i)[1:] + struct.pack('>H', j-i) + new[i:j]; i = j
    out += b'EOF'
    open(path, 'wb').write(out)

if __name__ == '__main__':
    src, dst, ipsp = sys.argv[1:4]
    orig = open(src, 'rb').read()
    new = build(src, dst)
    ips(orig, new, ipsp)
    print('target: %s (%s)  output CRC32 %08X' % (TARGET_NAME, TARGET, zlib.crc32(new)))
    if os.environ.get('WRITE_PORTS') and TARGET != 'jp':
        import ports_io
        ports_io.update(TARGET, {x: _T(x) for x in USED})
    print('code %06X-%06X (%d bytes)' % (FREE, FREE+len(code), len(code)))
    for k, v in sorted(L.items(), key=lambda x: x[1]): print(f'  {k:10s} {v:06X}')
    print('checksum %04X' % struct.unpack('>H', new[0x18E:0x190]))
