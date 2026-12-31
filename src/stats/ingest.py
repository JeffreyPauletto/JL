#!/usr/bin/env python3
"""Add an offline app export (Races -> Export, japanorama-<tag>-<date>.txt) to the online Season records (19 Dec 2026).

    python3 stats/ingest.py <export file> [...]
    python3 stats/ingest.py --saves          (since app 1.12) the races the app saved on the repo's `saves` branch
For each race not already here: unpack its audit bundle into races/<race>/audit, re-verify it here with its own
verify.py (refuses a race that does not verify), keep the result record and luck record, then rebuild the pages.
Races from the `saves` branch come without the audit bundle: the app verified each one when it was closed out, and only
Jeff's own token can write there. A clone of the branch is read from /tmp; the remote is the app repo's.

Players and seasons (export format 2, app 1.4): Jeff's Season 1 (and every race in a format 1 file) is the online
season here: stats/db/results + stats/att_*.json, pages statspage/season.html and statspage/achievements_built.html
(publish to the Season Records and Achievements artifacts). Any other player or season is kept apart in
stats/seasons/<player>/<season>/ with its own pages there (season.html, achievements.html).
"""
import base64, glob, io, json, os, runpy, shutil, subprocess, sys, tempfile, zipfile, contextlib
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MAIN = ('jeff', 'main')


def part_dir(pid, sid):
    return HERE if (pid, sid) == MAIN else os.path.join(HERE, 'seasons', pid, sid)


def have(race):
    return bool(glob.glob(os.path.join(HERE, 'db', 'results', race + '.json')) +
                glob.glob(os.path.join(HERE, 'seasons', '*', '*', 'db', 'results', race + '.json')))


def build_part(d, who, season):
    """build_stats, compute, records, achievements in a season folder of its own, then its two pages."""
    for s in ('build_stats.py', 'compute.py', 'records.py', 'achievements.py'):
        shutil.copy(os.path.join(HERE, s), os.path.join(d, s))
    json.dump({'who': who, 'season': season, 'baseline': False}, open(os.path.join(d, 'profile.json'), 'w'), ensure_ascii=False)
    for s in ('build_stats.py', 'compute.py', 'records.py', 'achievements.py'):
        r = subprocess.run([sys.executable, s], cwd=d, capture_output=True, text=True)
        if r.returncode:
            sys.exit((r.stdout + r.stderr)[-2000:])
    P = os.path.join(ROOT, 'statspage')
    data = json.load(open(os.path.join(d, 'page_data.json')))
    html = (open(os.path.join(P, 'head.html')).read() + open(os.path.join(P, 'body.html')).read() + '<script>\nconst DATA='
            + json.dumps(data, ensure_ascii=False).replace('</', '<\\/') + ';\n' + open(os.path.join(P, 'script.js')).read() + '</script>\n')
    open(os.path.join(d, 'season.html'), 'w').write(html)
    ach = json.load(open(os.path.join(d, 'achievements.json')))
    t = open(os.path.join(P, 'achievements.html')).read()
    open(os.path.join(d, 'achievements.html'), 'w').write(t.replace('/*ACH_DATA*/', json.dumps(ach, ensure_ascii=False).replace('</', '<\\/')))


added, refused, touched, names = [], [], set(), {}
docs = []
for path in sys.argv[1:]:
    if path == '--saves':
        t = tempfile.mkdtemp(prefix='jl-saves-')
        subprocess.run(['git', 'clone', '-q', '--depth', '1', '--single-branch', '-b', 'saves', os.environ.get('JL_REPO', 'https://github.com/JeffreyPauletto/JL'), t], check=True)
        docs.append((True, {'races': sorted((json.load(open(f)) for f in glob.glob(os.path.join(t, 'races', '*.json'))), key=lambda e: e['result']['created'])}))
        shutil.rmtree(t)
    else:
        doc = json.load(open(path))
        assert doc.get('app') == 'japanorama-offline', path
        docs.append((False, doc))
for saved, doc in docs:
    for e in doc['races']:
        race = e['race']
        if not race.isalnum() or have(race):
            continue
        pid, sid = str(e.get('profile') or 'jeff'), str(e.get('season') or 'main')
        if not all(c.isalnum() or c == '-' for c in pid + sid):
            refused.append((race, 'bad player or season id'))
            continue
        if 'att' not in e or ('audit_zip' not in e and not saved):
            refused.append((race, 'no audit bundle or luck record'))
            continue
        a = os.path.join(ROOT, 'races', race, 'audit')
        if not saved:
            os.makedirs(a, exist_ok=True)
            zipfile.ZipFile(io.BytesIO(base64.b64decode(e['audit_zip']))).extractall(a)     # the zip holds the bundle root
            r = subprocess.run([sys.executable, '-I', 'verify.py'], cwd=os.path.join(a, 'engine'), capture_output=True, text=True)
            if 'VERIFIED' not in r.stdout + r.stderr:
                refused.append((race, (r.stdout + r.stderr)[-400:]))
                continue
        d = part_dir(pid, sid)
        os.makedirs(os.path.join(d, 'db', 'results'), exist_ok=True)
        json.dump(e['result'], open(os.path.join(d, 'db', 'results', race + '.json'), 'w'))
        json.dump(e['att'], open(os.path.join(d, 'att_%s.json' % race), 'w'))
        added.append((race, pid, sid))
        touched.add((pid, sid))
        names[(pid, sid)] = (e.get('pname') or pid, e.get('sname') or sid)
print('added', added, 'refused', refused)
for part in sorted(touched):
    if part == MAIN:
        print(subprocess.run([sys.executable, os.path.join(HERE, 'make.py')], capture_output=True, text=True).stdout.strip().split('\n')[-1])
    else:
        build_part(part_dir(*part), *names[part])
        print('built', part, '->', part_dir(*part))
