#!/usr/bin/env python3
"""Regenerate ports.py: translate every JP address build_patch.py uses into another release.

    python3 tools/make_ports.py <JP ROM> <other ROM> [<other ROM> ...]

Runs a full build of each other ROM with live translation (xlate.py, checked against the JP ROM)
for every build variant, recording the addresses into ports.py.
"""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE) if os.path.basename(HERE) == 'tools' else HERE
jp, others = sys.argv[1], sys.argv[2:]
VARIANTS = [{}, {'SFX_TEST': '1'}, {'SFX_TEST': '1', 'SFX_BASE': '46'},
            {'REDUX_TIMER': 'False', 'REDUX_DOUBLE_JUMP': 'True'},
            {'REDUX_LIFE_ICON': 'banana'}, {'REDUX_SPIKES_HURT': 'True'}]
with tempfile.TemporaryDirectory() as tmp:
    for rom in others:
        for v in VARIANTS:
            env = dict(os.environ, JP_REF=jp, WRITE_PORTS='1', **v)
            subprocess.run([sys.executable, os.path.join(ROOT, 'build_patch.py'), rom,
                            os.path.join(tmp, 'o.md'), os.path.join(tmp, 'o.ips')], env=env, check=True,
                           stdout=subprocess.DEVNULL)
print(open(os.path.join(ROOT, 'ports.py')).read())
