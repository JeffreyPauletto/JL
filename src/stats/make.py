#!/usr/bin/env python3
"""Season Records page: add a finished race and rebuild (12 Dec 2026).

  python3 stats/make.py [race]
1. With a race: runs hook.py inside that race's audit bundle (races/<race>/audit, made by `ref.py reveal`) -> att_<race>.json,
   the chance per try and tries rolled of every challenge attempt (luck needs these; result records do not hold them).
2. Reads every result record in stats/db/results/ (refresh it first: ArtifactData list, collection results,
   out_dir stats/db, on the race page) that has an att file, and runs build_stats.py, compute.py, records.py.
3. Writes statspage/season.html (head + body + DATA + script). Publish it to the Season Records artifact
   (https://claude.ai/artifact/H55pyS5Viut6DZ19hT1RWh).
Check: rebuilt on 12 Dec 2026 from the conversation history after the workspace loss; with j1-j12 it reproduces the
published Version 5 data exactly (every field), so j13's figures use the same method.
"""
import json, os, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def run(args, cwd):
    r = subprocess.run([sys.executable] + args, cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        sys.exit((r.stdout + r.stderr)[-2000:])
    return r.stdout + r.stderr


if len(sys.argv) > 1:
    race = sys.argv[1]
    src = os.path.join(ROOT, 'races', race, 'audit')
    b = os.path.join(HERE, 'b_' + race)
    shutil.rmtree(b, ignore_errors=True)
    shutil.copytree(src, b)
    shutil.copy(os.path.join(HERE, 'hook.py'), os.path.join(b, 'engine', 'hook.py'))
    out = run(['-I', 'hook.py', os.path.join(HERE, 'att_%s.json' % race)], os.path.join(b, 'engine'))
    print(race, 'hook:', out.strip().split('\n')[-1])
    shutil.rmtree(b)
for s in ('build_stats.py', 'compute.py', 'records.py', 'achievements.py'):
    out = run([s], HERE)
print(out.strip().split('\n')[-1][:200])
data = json.load(open(os.path.join(HERE, 'page_data.json')))
P = os.path.join(ROOT, 'statspage')
html = (open(os.path.join(P, 'head.html')).read() + open(os.path.join(P, 'body.html')).read() + '<script>\nconst DATA='
        + json.dumps(data, ensure_ascii=False).replace('</', '<\\/') + ';\n' + open(os.path.join(P, 'script.js')).read() + '</script>\n')
open(os.path.join(P, 'season.html'), 'w').write(html)
# Achievements page (19 Dec 2026): publish statspage/achievements_built.html to the Achievements artifact
ach = json.load(open(os.path.join(HERE, 'achievements.json')))
t = open(os.path.join(P, 'achievements.html')).read()
open(os.path.join(P, 'achievements_built.html'), 'w').write(t.replace('/*ACH_DATA*/', json.dumps(ach, ensure_ascii=False).replace('</', '<\\/')))
print('races', [r['race'] for r in data['races']], 'W/L/T', data['wl'], '->', os.path.join(P, 'season.html'))
