"""Offline referee (19 Dec 2026, Jeff's request: play without Claude, e.g. on flights).

Runs inside the offline app's Web Worker under Pyodide. It calls ref.py's own commands in-process (no subprocess),
so the logs, commitments, sealed state and audit bundles are exactly what the referee CLI writes, and verify.py checks
an offline race the same way as a refereed one. Not part of the committed engine (ENGINE_FILES).

  new_race(race)            ref.py new --level choose; export -> docs
  join(race, doc)           the page's race/jeffkey doc -> ref.py join, run, export -> docs
  orders(race, doc)         the page's race/orders doc -> ref.py orders, run, export -> docs
  rekey(race, doc)          the page's race/rekey doc -> ref.py rekey, export -> docs
  docs(race)                {'public': ..., 'jeff': {...ct...} or None, 'result': ... or None}
  finish(race)              after the race ends: reveal (audit bundle), luck record (att_<race>.json), season rebuild
  season_html()             rebuild the Season Records page from every result + att file -> html
"""
import contextlib, glob, importlib.util, io, json, os, runpy, shutil, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import oaep  # noqa: E402
oaep.install()
import ref  # noqa: E402

STATS = os.path.join(ROOT, 'persist', 'stats')          # result records + att files (persistent)
STATS_SRC = os.path.join(ROOT, 'stats')                  # the stats scripts shipped with the app
PAGE_SRC = os.path.join(ROOT, 'statspage')


class RefError(Exception):
    pass


def _ref(*args):
    """Run one ref.py command in-process; return its output, raise RefError when it fails."""
    out = io.StringIO()
    old = sys.argv
    sys.argv = ['ref.py'] + [str(a) for a in args]
    code = 0
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                ref.main()
            except SystemExit as e:
                code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
                if not isinstance(e.code, int) and e.code is not None:
                    print(e.code)
    finally:
        sys.argv = old
    text = out.getvalue()
    if code:
        raise RefError(text.strip()[-1500:])
    return text


def _prune(race):
    """export keeps every version of the public docs (public.v002.json ...); the app needs only the latest."""
    for f in glob.glob(os.path.join(ROOT, 'races', race, 'public', 'docs', '*.v[0-9]*.json')):
        os.remove(f)


def docs(race):
    d = os.path.join(ROOT, 'races', race, 'public', 'docs')
    rd = lambda n: json.load(open(os.path.join(d, n))) if os.path.exists(os.path.join(d, n)) else None
    j = rd('jeff.json')
    return {'public': rd('public.json'), 'jeff': ({'race': race, 'v': j.get('v'), 'ct': j['ct']} if j else None),
            'result': rd('result.json')}


def _doc_turn(race, cmd, doc):
    p = os.path.join(ROOT, 'races', race, 'incoming.json')
    json.dump(doc, open(p, 'w'))
    log = [_ref(cmd, '--race', race, '--doc-file', p)]
    if cmd != 'rekey':
        log.append(_ref('run', '--race', race))
    log.append(_ref('export', '--race', race))
    _prune(race)
    os.remove(p)
    return log


def new_race(race):
    t0 = time.time()
    log = [_ref('new', '--race', race, '--level', 'choose'), _ref('export', '--race', race)]
    _prune(race)
    return {'docs': docs(race), 'log': log, 'secs': round(time.time() - t0, 2)}


def join(race, doc):
    t0 = time.time()
    log = _doc_turn(race, 'join', doc)
    return {'docs': docs(race), 'log': log, 'secs': round(time.time() - t0, 2)}


def orders(race, doc):
    t0 = time.time()
    log = _doc_turn(race, 'orders', doc)
    return {'docs': docs(race), 'log': log, 'secs': round(time.time() - t0, 2)}


def rekey(race, doc):
    log = _doc_turn(race, 'rekey', doc)
    return {'docs': docs(race), 'log': log}


def phase(race):
    p = os.path.join(ROOT, 'races', race, 'public', 'docs', 'public.json')
    return json.load(open(p)).get('phase') if os.path.exists(p) else None


def finish(race):
    """Close a finished race out: audit bundle, luck record, and the race's place in the season."""
    t0 = time.time()
    a = os.path.join(ROOT, 'races', race, 'audit')
    if not os.path.isdir(a) or not os.path.exists(os.path.join(ROOT, 'races', race, 'jljn-%s-audit.zip' % race)):
        _ref('reveal', '--race', race)
    os.makedirs(os.path.join(STATS, 'db', 'results'), exist_ok=True)
    shutil.copy(os.path.join(ROOT, 'races', race, 'public', 'docs', 'result.json'),
                os.path.join(STATS, 'db', 'results', race + '.json'))
    att = os.path.join(STATS, 'att_%s.json' % race)
    if not os.path.exists(att):
        _hook(race, att)
    html = season_html()
    return {'secs': round(time.time() - t0, 2), 'html': html, 'ach_new': ach_first(race)}


def _hook(race, out_path):
    """stats/hook.py, in-process: replay the race with the audit bundle's own verify.py, recording every attempt's
    chance per try and tries rolled (the Season page's luck figures need them)."""
    import game
    vpath = os.path.join(ROOT, 'races', race, 'audit', 'engine', 'verify.py')
    spec = importlib.util.spec_from_file_location('verify_%s' % race, vpath)
    v = importlib.util.module_from_spec(spec)
    REC = {}
    orig = game.Game.sim_chal

    def sim(self, pl, cid, o, t, until, st):
        res = orig(self, pl, cid, o, t, until, st)
        c = self.D.chals[cid]
        REC[(pl, cid, t)] = {'pl': pl, 'cid': cid, 'name': c['name'], 't': t, 'until': until, 'at': self.P(pl)['at'],
                             'station': self.D.sname(self.P(pl)['at']), 'pref': self.D.pname(self.D.pref(self.P(pl)['at'])),
                             'site': o[0], 'access': o[1], 'att': o[2], 'p': o[3], 'label': o[4], 'retry': c['retry'],
                             'reward': c.get('reward'), 'res': None if res is None else {'ok': res[0], 'end': res[1], 'n': res[2]}}
        return res
    game.Game.sim_chal = sim
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            spec.loader.exec_module(v)
            try:
                v.main()
            except SystemExit:
                pass
    finally:
        game.Game.sim_chal = orig
    if 'VERIFIED' not in out.getvalue():
        raise RefError('the race did not verify:\n' + out.getvalue()[-1500:])
    json.dump(list(REC.values()), open(out_path, 'w'))
    return len(REC)


def verify(race):
    """Re-derive a finished race from its audit bundle; returns verify.py's last lines."""
    vpath = os.path.join(ROOT, 'races', race, 'audit', 'engine', 'verify.py')
    spec = importlib.util.spec_from_file_location('verifyonly_%s' % race, vpath)
    v = importlib.util.module_from_spec(spec)
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        spec.loader.exec_module(v)
        try:
            v.main()
        except SystemExit:
            pass
    return out.getvalue().strip().split('\n')[-3:]


def season_html():
    """stats/make.py without subprocesses: build_stats, compute, records in STATS, then the page."""
    for s in ('build_stats.py', 'compute.py', 'records.py', 'achievements.py'):
        shutil.copy(os.path.join(STATS_SRC, s), os.path.join(STATS, s))
    cwd = os.getcwd()
    os.chdir(STATS)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            for s in ('build_stats.py', 'compute.py', 'records.py', 'achievements.py'):
                runpy.run_path(s, run_name='__main__')
    finally:
        os.chdir(cwd)
    data = json.load(open(os.path.join(STATS, 'page_data.json')))
    P = PAGE_SRC
    html = (open(os.path.join(P, 'head.html')).read() + open(os.path.join(P, 'body.html')).read() + '<script>\nconst DATA='
            + json.dumps(data, ensure_ascii=False).replace('</', '<\\/') + ';\n' + open(os.path.join(P, 'script.js')).read()
            + '</script>\n')
    open(os.path.join(STATS, 'season.html'), 'w').write(html)
    ach = json.load(open(os.path.join(STATS, 'achievements.json')))
    open(os.path.join(STATS, 'achievements.html'), 'w').write(ach_page(ach, os.path.join(P, 'achievements.html')))
    return html


def ach_page(ach, template):
    """The Achievements page (19 Dec 2026): statspage/achievements.html with the data in place of its marker."""
    t = open(template).read()
    assert t.count('/*ACH_DATA*/') == 1
    return t.replace('/*ACH_DATA*/', json.dumps(ach, ensure_ascii=False).replace('</', '<\\/'))


def ach_cached():
    p = os.path.join(STATS, 'achievements.html')
    if not os.path.exists(p):
        season_html()
    return open(p).read()


def ach_first(race):
    """Names of the achievements first earned in this race (shown when the race is closed out)."""
    p = os.path.join(STATS, 'achievements.json')
    if not os.path.exists(p):
        return []
    return [a['name'] for a in json.load(open(p))['achievements'] if a['first'] == race]


def results():
    """Every result record the season counts (shipped j1-j24 plus finished offline races), for the Results tab."""
    out = []
    for f in sorted(glob.glob(os.path.join(STATS, 'db', 'results', '*.json'))):
        r = json.load(open(f))
        out.append(r.get('data', r) if 'teams' not in r else r)
    return out


def races():
    """Every race on this device: id, phase, level, day, winner."""
    out = []
    for d in sorted(glob.glob(os.path.join(ROOT, 'races', '*', 'public', 'docs', 'public.json'))):
        p = json.load(open(d))
        race = p.get('race')
        out.append({'race': race, 'phase': p.get('phase'), 'level': p.get('level'), 'day': p.get('day'),
                    'result': p.get('result'), 'created': os.path.getmtime(os.path.join(ROOT, 'races', race, 'public', 'commit.json'))
                    if os.path.exists(os.path.join(ROOT, 'races', race, 'public', 'commit.json')) else 0,
                    'finished_out': os.path.exists(os.path.join(STATS, 'att_%s.json' % race))})
    return out


# ---------------------------------------------------------------- app plumbing (worker.js calls these through call())
BASE = os.path.join(ROOT, 'baseline')                   # j1-j24 result records + att files, shipped with the app


def call(name, args_json):
    """worker.js -> one function, JSON in and out; a RefError comes back as {'error': text}."""
    try:
        return json.dumps({'ok': globals()[name](**json.loads(args_json or '{}'))}, ensure_ascii=False)
    except RefError as e:
        return json.dumps({'error': str(e)}, ensure_ascii=False)


def seed_baseline():
    """Copy any shipped result record or att file this device does not have yet (first launch, or a newer app)."""
    n = 0
    for sub, dst in (('results', os.path.join(STATS, 'db', 'results')), ('att', STATS)):
        os.makedirs(dst, exist_ok=True)
        for f in glob.glob(os.path.join(BASE, sub, '*.json')):
            t = os.path.join(dst, os.path.basename(f))
            if not os.path.exists(t):
                shutil.copy(f, t)
                n += 1
    return n


def next_race_id(tag):
    """Offline races are named by device: <tag><n>, e.g. a1, a2 on the phone and d1 on the desktop."""
    tag = ''.join(c for c in (tag or 'x').lower() if c.isalpha())[:3] or 'x'
    ns = [0]
    for d in glob.glob(os.path.join(ROOT, 'races', tag + '*')) + glob.glob(os.path.join(STATS, 'db', 'results', tag + '*.json')):
        b = os.path.basename(d).split('.')[0]
        if b[len(tag):].isdigit():
            ns.append(int(b[len(tag):]))
    return '%s%d' % (tag, max(ns) + 1)


def _ensure_engine(race):
    """An app update can bring a new engine mid-race. ref.py refuses to run on an engine the race did not commit to
    unless it is switched openly; this does that switch (ref.py rules), which first replays the race's whole log with
    the new engine and refuses if any of it would come out differently."""
    st = json.load(open(os.path.join(ROOT, 'races', race, 'sealed', 'state.json')))
    m = st['meta']
    if m['data_sha'] != ref.Data(ROOT).sha:
        raise RefError('This race was started with game data that this version of the app no longer has, so it can '
                       'not continue here. Start a new race.')
    want = m.get('engine_now', m['engine_sha'])
    if ref.engine_sha() != want:
        try:
            return _ref('rules', '--race', race, '--note', 'The app was updated; the new rules engine replays this '
                        'race identically, so it takes over from here.')
        except RefError as e:
            raise RefError('The app was updated, and the new rules engine would change what already happened in this '
                           'race, so it can not take over. ' + str(e))


_join, _orders, _rekey = join, orders, rekey


def join(race, doc):            # noqa: F811
    return _join(race, doc)


def orders(race, doc):          # noqa: F811
    _ensure_engine(race)
    return _orders(race, doc)


def rekey(race, doc):           # noqa: F811
    _ensure_engine(race)
    return _rekey(race, doc)


def bot_orders(race, key_b64):
    """Tests: Jeff's next orders chosen by the hard bot, sealed with his key exactly as the page seals them."""
    import base64, hashlib, game, bot
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    st = json.load(open(os.path.join(ROOT, 'races', race, 'sealed', 'state.json')))['game']
    g = game.Game(game.Data(ROOT), game.Rand(b'x' * 32), st)
    P = g.P('jeff')
    bot.ME = 'jeff'
    try:
        o = bot.turn(g, 'hard', hashlib.sha256(b'offline-test|' + race.encode()).digest())
    finally:
        bot.ME = 'claude'
    o.update({'seq': P['oseq'] + 1, 't': P['decision_t'], 'race': race})
    iv = os.urandom(12)
    blob = base64.b64encode(iv + AESGCM(base64.b64decode(key_b64)).encrypt(
        iv, json.dumps(o, ensure_ascii=False).encode(), ('JLJN|%s|orders' % race).encode())).decode()
    return {'race': race, 'seq': o['seq'], 'blob': blob, 't': P['decision_t'], 'at': 0}


def export_results(device=''):
    """Every finished race this device has closed out (its own and imported), with what the Season page and an
    independent check need: the result record, the luck record and the audit bundle (base64 zip)."""
    import base64
    out = []
    for f in sorted(glob.glob(os.path.join(STATS, 'db', 'results', '*.json'))):
        race = os.path.basename(f)[:-5]
        if os.path.exists(os.path.join(BASE, 'results', race + '.json')):
            continue                                    # shipped with the app: Claude already has it
        e = {'race': race, 'result': json.load(open(f))}
        a = os.path.join(STATS, 'att_%s.json' % race)
        if os.path.exists(a):
            e['att'] = json.load(open(a))
        z = os.path.join(ROOT, 'races', race, 'jljn-%s-audit.zip' % race)
        if os.path.exists(z):
            e['audit_zip'] = base64.b64encode(open(z, 'rb').read()).decode()
        out.append(e)
    return {'app': 'japanorama-offline', 'v': 1, 'device': device, 'exported': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
            'races': out}


def import_results(doc):
    """Another device's export: add its races to this device's season (results and luck records only)."""
    if not isinstance(doc, dict) or doc.get('app') != 'japanorama-offline':
        raise RefError('That file is not a Japanorama export.')
    added = []
    for e in doc.get('races', []):
        race = e.get('race', '')
        if not race.isalnum() or 'result' not in e or 'att' not in e:
            continue
        p = os.path.join(STATS, 'db', 'results', race + '.json')
        if os.path.exists(p) or os.path.isdir(os.path.join(ROOT, 'races', race)):
            continue
        json.dump(e['result'], open(p, 'w'))
        json.dump(e['att'], open(os.path.join(STATS, 'att_%s.json' % race), 'w'))
        added.append(race)
    return {'added': added, 'html': season_html() if added else None}


def season_cached():
    p = os.path.join(STATS, 'season.html')
    return open(p).read() if os.path.exists(p) else season_html()


def delete_race(race):
    """Delete a race that never finished (a finished one stays: it is part of the season)."""
    if not race.isalnum() or phase(race) == 'finished':
        raise RefError('Only an unfinished race can be deleted.')
    shutil.rmtree(os.path.join(ROOT, 'races', race))
    return True
