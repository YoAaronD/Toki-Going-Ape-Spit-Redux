#!/usr/bin/env python3
"""Build docs/index.html: the in-browser patcher, with every patch in patch/ embedded.

    python3 tools/make_patcher.py <JP ROM> <USA/Europe ROM>

The ROMs are only used to work out each patch's expected output CRC32; they are not embedded.
"""
import base64, json, os, subprocess, sys, zlib
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import heart_art

def apply_ips(rom, ips):
    out = bytearray(rom); p = 5
    while True:
        off = int.from_bytes(ips[p:p+3], 'big'); p += 3
        if off == 0x454F46: return bytes(out)
        n = int.from_bytes(ips[p:p+2], 'big'); p += 2
        if n == 0:
            rl = int.from_bytes(ips[p:p+2], 'big'); out[off:off+rl] = bytes([ips[p+2]]) * rl; p += 3
        else:
            out[off:off+n] = ips[p:p+n]; p += n

# Patcher options -> build settings. Every combination is built and embedded (each IPS is a few KB).
OPTIONS = [('SAVES', 'Battery save'), ('RUN', 'Double-tap run')]
import itertools, tempfile
versions = []
for rom_path in sys.argv[1:]:
    rom = open(rom_path, 'rb').read()
    crc = zlib.crc32(rom)
    # identify the release from build_patch.py's VERSIONS table
    import re
    src = open(os.path.join(ROOT, 'build_patch.py')).read()
    table = dict(re.findall(r"0x([0-9A-F]{8}): \('\w+', '([^']+)'\)", src))
    name = table.get('%08X' % crc)
    if not name: raise SystemExit('unrecognised ROM %s' % rom_path)
    variants = {}
    for combo in itertools.product((1, 0), repeat=len(OPTIONS)):
        key = 'o' + ''.join(map(str, combo))
        env = dict(os.environ, **{'REDUX_' + k: ('True' if on else 'False') for (k, _), on in zip(OPTIONS, combo)})
        with tempfile.TemporaryDirectory() as td:
            subprocess.run([sys.executable, os.path.join(ROOT, 'build_patch.py'), rom_path,
                            os.path.join(td, 'out.md'), os.path.join(td, 'out.ips')], env=env, check=True, capture_output=True)
            ips = open(os.path.join(td, 'out.ips'), 'rb').read()
        if all(combo):   # the default build must match the published patch
            assert ips == open(os.path.join(ROOT, 'patch', 'Toki Redux - %s.ips' % name), 'rb').read(), 'patch/ is stale: rebuild it'
        out = apply_ips(rom, ips)
        variants[key] = {'out': '%08X' % zlib.crc32(out), 'ips': base64.b64encode(ips).decode()}
    versions.append({'name': name, 'crc': '%08X' % crc, 'variants': variants})

build = subprocess.run(['git', '-C', ROOT, 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True).stdout.strip() or 'local'
html = open(os.path.join(HERE, 'patcher_template.html')).read()
html = (html.replace('__VERSIONS__', json.dumps(versions))
            .replace('__HEART__', json.dumps(heart_art.HEART))
            .replace('__BUILD__', build)
            .replace('__OPTIONS__', json.dumps([label for _, label in OPTIONS])))
os.makedirs(os.path.join(ROOT, 'docs'), exist_ok=True)
open(os.path.join(ROOT, 'docs', 'index.html'), 'w').write(html)
for v in versions:
    for k, x in v['variants'].items(): print('%-40s %s  options %s -> %s' % (v['name'], v['crc'], k, x['out']))
