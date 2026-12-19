#!/usr/bin/env python3
"""Add an offline app export (Races -> Export, japanorama-<tag>-<date>.txt) to the online Season records (19 Dec 2026).

    python3 stats/ingest.py <export file> [...]
For each race not already in stats/db/results: unpack its audit bundle into races/<race>/audit, re-verify it here with
its own verify.py (refuses a race that does not verify), keep the result record and luck record, then rebuild
statspage/season.html. Publish that to the Season Records artifact afterwards.
"""
import base64, io, json, os, subprocess, sys, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
added, refused = [], []
for path in sys.argv[1:]:
    doc = json.load(open(path))
    assert doc.get('app') == 'japanorama-offline', path
    for e in doc['races']:
        race = e['race']
        if not race.isalnum() or os.path.exists(os.path.join(HERE, 'db', 'results', race + '.json')):
            continue
        if 'audit_zip' not in e or 'att' not in e:
            refused.append((race, 'no audit bundle or luck record'))
            continue
        a = os.path.join(ROOT, 'races', race, 'audit')
        os.makedirs(a, exist_ok=True)
        zipfile.ZipFile(io.BytesIO(base64.b64decode(e['audit_zip']))).extractall(a)     # the zip holds the bundle root
        r = subprocess.run([sys.executable, '-I', 'verify.py'], cwd=os.path.join(a, 'engine'), capture_output=True, text=True)
        if 'VERIFIED' not in r.stdout + r.stderr:
            refused.append((race, (r.stdout + r.stderr)[-400:]))
            continue
        json.dump(e['result'], open(os.path.join(HERE, 'db', 'results', race + '.json'), 'w'))
        json.dump(e['att'], open(os.path.join(HERE, 'att_%s.json' % race), 'w'))
        added.append(race)
print('added', added, 'refused', refused)
if added:
    print(subprocess.run([sys.executable, os.path.join(HERE, 'make.py')], capture_output=True, text=True).stdout.strip().split('\n')[-1])
