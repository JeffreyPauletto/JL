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
  fin_race(race)            what the finish screen shows of it: achievements and records, new and repeated
  season_html()             rebuild the Season Records page from every result + att file -> html
"""
import contextlib, copy, glob, importlib.util, io, json, os, runpy, shutil, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import oaep  # noqa: E402
oaep.install()
import ref  # noqa: E402
import game as _game  # noqa: E402

_BASE = {}


def _data(root=ROOT):
    """The static game data, read and parsed once per start of the app: every command gets a copy with its own version of
    what a race changes in it (corrections, new cards, caches), so races never see each other's."""
    b = _BASE.get(root)
    if b is None:
        b = _BASE[root] = _game.Data(root)
    d = copy.copy(b)
    d.chals, d.ctypes, d.tt, d._site_idx, d._lvc = dict(b.chals), dict(b.ctypes), copy.copy(b.tt), {}, {}
    return d


ref.Data = _data

PERSIST = os.path.join(ROOT, 'persist')
STATS = os.path.join(PERSIST, 'stats')                   # result records + att files of the active season (see _use)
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
    """A new race for the active player and season; a player other than Jeff races under their own name."""
    t0 = time.time()
    pid, sid = _active()
    p, _ = _find(_profiles(), pid)
    name = p['name'] if p else 'Jeff'
    log = [_ref('new', '--race', race, '--level', 'choose', *(['--name', name] if name != 'Jeff' else []))]
    json.dump({'profile': pid, 'season': sid, 'name': name}, open(os.path.join(ROOT, 'races', race, 'owner.json'), 'w'),
              ensure_ascii=False)
    log.append(_ref('export', '--race', race))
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
    """Close a finished race out: audit bundle, luck record, and the race's place in its own season."""
    t0 = time.time()
    _use(*owner(race))
    a = os.path.join(ROOT, 'races', race, 'audit')
    if not os.path.isdir(a) or not os.path.exists(os.path.join(ROOT, 'races', race, 'jljn-%s-audit.zip' % race)):
        _ref('reveal', '--race', race)
    os.makedirs(os.path.join(STATS, 'db', 'results'), exist_ok=True)
    shutil.copy(os.path.join(ROOT, 'races', race, 'public', 'docs', 'result.json'),
                os.path.join(STATS, 'db', 'results', race + '.json'))
    att = os.path.join(STATS, 'att_%s.json' % race)
    if not os.path.exists(att):
        _hook(race, att)
    b = _before()
    if race not in b:                     # the races finished before this one: what counts as new or repeated goes by them
        b[race] = sorted(r for r in _season_races() if r != race)
        json.dump(b, open(os.path.join(STATS, 'before.json'), 'w'))
    html = season_html()
    open(os.path.join(STATS, 'built.txt'), 'w').write(_stamp())
    return {'secs': round(time.time() - t0, 2), 'html': html, 'fin': _fin_of(race)}


def _season_races():
    return [os.path.basename(f)[:-5] for f in glob.glob(os.path.join(STATS, 'db', 'results', '*.json'))]


def _before():
    try:
        return json.load(open(os.path.join(STATS, 'before.json')))
    except (OSError, ValueError):
        return {}


def _hook(race, out_path):
    """stats/hook.py, in-process: replay the race with the audit bundle's own verify.py, recording every attempt's
    chance per try and tries rolled (the Season page's luck figures need them)."""
    import game
    vpath = os.path.join(ROOT, 'races', race, 'audit', 'engine', 'verify.py')
    spec = importlib.util.spec_from_file_location('verify_%s' % race, vpath)
    v = importlib.util.module_from_spec(spec)
    REC = {}
    orig, odone = game.Game.sim_chal, game.Game.lv_done

    def sim(self, pl, cid, o, t, until, st):
        res = orig(self, pl, cid, o, t, until, st)
        c = self.D.chals[cid]
        REC[(pl, cid, t)] = {'pl': pl, 'cid': cid, 'name': c['name'], 't': t, 'until': until, 'at': self.P(pl)['at'],
                             'station': self.D.sname(self.P(pl)['at']), 'pref': self.D.pname(self.D.pref(self.P(pl)['at'])),
                             'site': o[0], 'access': o[1], 'att': o[2], 'p': o[3], 'label': o[4], 'retry': c['retry'],
                             'reward': c.get('reward'), 'res': None if res is None else {'ok': res[0], 'end': res[1], 'n': res[2]}}
        return res

    def done(self, pl, t, a):                       # rules 25: attempts that unfold are recorded when they end
        if a.get('live'):
            REC[(pl, a['c'], a['start'])] = self.lv_record(pl, t, a)
        return odone(self, pl, t, a)
    game.Game.sim_chal, game.Game.lv_done = sim, done
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            spec.loader.exec_module(v)
            try:
                v.main()
            except SystemExit:
                pass
    finally:
        game.Game.sim_chal, game.Game.lv_done = orig, odone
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


_RECORDS = {}                                             # season folder -> what records.py had worked out when it last ran


def _run_stats(scripts):
    """Run stats scripts in the season's folder; returns the last one's names (records.py: also race_records)."""
    cwd = os.getcwd()
    os.chdir(STATS)
    argv, sys.argv = sys.argv, ['stats']                  # build_stats.py reads a race list from argv[1] when given
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            for s in scripts:
                G = runpy.run_path(s, run_name='__main__')
                if s == 'records.py':
                    _RECORDS[STATS] = G
    finally:
        sys.argv = argv
        os.chdir(cwd)
    return G


def season_html():
    """stats/make.py without subprocesses: build_stats, compute, records in STATS, then the page."""
    for s in ('build_stats.py', 'compute.py', 'records.py', 'achievements.py'):
        shutil.copy(os.path.join(STATS_SRC, s), os.path.join(STATS, s))
    if not glob.glob(os.path.join(STATS, 'db', 'results', '*.json')):
        return _empty_season()
    _run_stats(('build_stats.py', 'compute.py', 'records.py', 'achievements.py'))
    data = json.load(open(os.path.join(STATS, 'page_data.json')))
    P = PAGE_SRC
    html = (open(os.path.join(P, 'head.html')).read() + open(os.path.join(P, 'body.html')).read() + '<script>\nconst DATA='
            + json.dumps(data, ensure_ascii=False).replace('</', '<\\/') + ';\n' + open(os.path.join(P, 'script.js')).read()
            + '</script>\n')
    open(os.path.join(STATS, 'season.html'), 'w').write(html)
    ach = json.load(open(os.path.join(STATS, 'achievements.json')))
    open(os.path.join(STATS, 'achievements.html'), 'w').write(ach_page(ach, os.path.join(P, 'achievements.html')))
    return html


def _empty_season():
    """A season with no finished race yet (a new player or season): a short Season page, and the Achievements page
    with every achievement still hidden."""
    json.dump({'races': [], 'attempts': []}, open(os.path.join(STATS, 'season_raw.json'), 'w'))
    json.dump({'races': []}, open(os.path.join(STATS, 'season_stats.json'), 'w'))
    cwd = os.getcwd()
    os.chdir(STATS)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            runpy.run_path('achievements.py', run_name='__main__')
    finally:
        os.chdir(cwd)
    prof = json.load(open(os.path.join(STATS, 'profile.json')))
    P = PAGE_SRC
    esc = lambda t: str(t).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    html = open(os.path.join(P, 'head.html')).read() + ('<header class="board"><div class="board-in"><div><div class="brand">'
            'JAPAN<span>ORAMA</span></div><div class="sub">Season records · %s · %s</div></div></div></header>'
            '<main class="wrap"><section><div class="eyebrow">Nothing here yet</div><h2>No race finished in this season</h2>'
            '<p class="note">Finish a race as %s and this page fills in: results race by race, records, luck, challenges '
            'and curses.</p></section></main>\n') % (esc(prof['who']), esc(prof['season']), esc(prof['who']))
    open(os.path.join(STATS, 'season.html'), 'w').write(html)
    ach = json.load(open(os.path.join(STATS, 'achievements.json')))
    open(os.path.join(STATS, 'achievements.html'), 'w').write(ach_page(ach, os.path.join(P, 'achievements.html')))
    return html


def ach_page(ach, template):
    """The Achievements page (19 Dec 2026): statspage/achievements.html with the data in place of its marker."""
    t = open(template).read()
    assert t.count('/*ACH_DATA*/') == 1
    return t.replace('/*ACH_DATA*/', json.dumps(ach, ensure_ascii=False).replace('</', '<\\/'))


def _stamp():
    """What the two season pages were built from: the scripts and page parts of this app version, and the races in the
    season. After an app update the kept pages are rebuilt (28 Dec 2026: new achievements did not show until the next race)."""
    import hashlib
    h = hashlib.sha256()
    for d in (STATS_SRC, PAGE_SRC):
        for f in sorted(glob.glob(os.path.join(d, '*.*'))):
            h.update(os.path.basename(f).encode() + open(f, 'rb').read())
    h.update('|'.join(sorted(os.path.basename(f) for f in glob.glob(os.path.join(STATS, 'db', 'results', '*.json')))).encode())
    return h.hexdigest()


def _cached(name):
    p, b = os.path.join(STATS, name), os.path.join(STATS, 'built.txt')
    st = _stamp()
    if not os.path.exists(p) or not os.path.exists(b) or open(b).read() != st:
        season_html()
        open(b, 'w').write(st)
    return open(p).read()


def ach_cached():
    return _cached('achievements.html')


def _fin_of(race):
    """What the finish screen shows of a race of the season STATS points at (29 Dec 2026, Jeff's requests): `ach`, its achievements,
    new ones first, then the most precious (`before`: the earlier races that earned the same one); `rec`, the season records it set
    or equalled (records.py, race_records); `first`: no race finished before it. Earlier means finished earlier (before.json); races
    closed out before app 1.11 go by when they were started."""
    order = [r['race'] for r in json.load(open(os.path.join(STATS, 'season_stats.json')))['races']]
    if race not in order:
        return {'ach': [], 'rec': [], 'first': False}
    bf = _before().get(race)
    bf = order[:order.index(race)] if bf is None else [r for r in order if r in bf]
    ach = []
    for a in json.load(open(os.path.join(STATS, 'achievements.json')))['achievements']:
        e = next((e for e in a['earned'] if e['race'] == race), None)
        if e:
            got = {x['race'] for x in a['earned']}
            ach.append({k: a[k] for k in ('id', 'name', 'tier', 'group', 'rule')} | {'text': e['text'], 'before': [r for r in bf if r in got]})
    ach.sort(key=lambda a: (len(a['before']) > 0, ('gold', 'silver', 'bronze').index(a['tier'])))
    rec = []
    if bf:
        G = _RECORDS.get(STATS)
        if G is None or [r['race'] for r in G['S']] != order:
            G = _run_stats(('records.py',))
        rec = G['race_records'](race, bf)
    return {'ach': ach, 'rec': rec, 'first': not bf}


def fin_race(race):
    """The same for a finished race opened again later, from its own season (brought up to date first after an app update)."""
    try:
        _use(*owner(race))
        if race not in _season_races():
            return None
        _cached('achievements.html')
        return _fin_of(race)
    finally:
        _use(*_active())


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
    act = _active()
    for d in sorted(glob.glob(os.path.join(ROOT, 'races', '*', 'public', 'docs', 'public.json'))):
        p = json.load(open(d))
        race = p.get('race')
        if owner(race) != act:                          # only the active player's season (profiles)
            continue
        out.append({'race': race, 'phase': p.get('phase'), 'level': p.get('level'), 'day': p.get('day'),
                    'result': p.get('result'), 'created': os.path.getmtime(os.path.join(ROOT, 'races', race, 'public', 'commit.json'))
                    if os.path.exists(os.path.join(ROOT, 'races', race, 'public', 'commit.json')) else 0,
                    'finished_out': os.path.exists(os.path.join(STATS, 'att_%s.json' % race))})
    return out


# ---------------------------------------------------------------- app plumbing (worker.js calls these through call())
BASE = os.path.join(ROOT, 'baseline')                   # j1-j24 result records + att files, shipped with the app


# ---------------------------------------------------------------- profiles and seasons (19 Dec 2026, Jeff's request)
# Each player has a profile, and each profile one or more seasons; every season keeps its own result records, luck
# records, Season page and Achievements. Jeff's first season ("Season 1") is the old single season: persist/stats, with
# j1-j24 shipped in it. Any other season lives in persist/seasons/<profile>/<season>. A race belongs to the season it
# was started in (races/<race>/owner.json; a race without one is Jeff's Season 1). A profile's name is the player's
# name inside its races (ref.py new --name), so news, results and replays use it.
PROFILES_F = os.path.join(PERSIST, 'profiles.json')
MAIN = ('jeff', 'main')


def _default_profiles():
    return {'active': list(MAIN), 'profiles': [{'id': 'jeff', 'name': 'Jeff', 'seasons': [{'id': 'main', 'name': 'Season 1'}]}]}


def _profiles():
    try:
        d = json.load(open(PROFILES_F))
        if d.get('profiles'):
            return d
    except (OSError, ValueError):
        pass
    return _default_profiles()


def _save_profiles(d):
    os.makedirs(PERSIST, exist_ok=True)
    json.dump(d, open(PROFILES_F, 'w'), ensure_ascii=False)


def _find(d, pid, sid=None):
    p = next((x for x in d['profiles'] if x['id'] == pid), None)
    if p is None or sid is None:
        return p, None
    return p, next((x for x in p['seasons'] if x['id'] == sid), None)


def stats_dir(pid, sid):
    if (pid, sid) == MAIN:
        return os.path.join(PERSIST, 'stats')
    return os.path.join(PERSIST, 'seasons', pid, sid)


def _use(pid, sid):
    """Point STATS at one season and write its profile.json (the stats scripts read the player's name from it)."""
    global STATS
    d = _profiles()
    p, se = _find(d, pid, sid)
    if p is None or se is None:
        pid, sid = MAIN
        p, se = _find(_default_profiles(), *MAIN)
    STATS = stats_dir(pid, sid)
    os.makedirs(os.path.join(STATS, 'db', 'results'), exist_ok=True)
    prof = {'who': p['name'], 'season': se['name'], 'baseline': (pid, sid) == MAIN}
    f = os.path.join(STATS, 'profile.json')
    try:
        same = json.load(open(f)) == prof
    except (OSError, ValueError):
        same = False
    if not same:
        json.dump(prof, open(f, 'w'), ensure_ascii=False)
    return pid, sid


def _active():
    return tuple(_profiles()['active'])


def owner(race):
    try:
        o = json.load(open(os.path.join(ROOT, 'races', race, 'owner.json')))
        return (o['profile'], o['season'])
    except (OSError, ValueError, KeyError):
        return MAIN


def _clean_name(name, what):
    name = ' '.join(str(name or '').split())
    if not 1 <= len(name) <= 24 or not all(c.isalnum() or c in " .'-" for c in name):
        raise RefError('%s: 1 to 24 letters, digits, spaces, dots, hyphens or apostrophes.' % what)
    return name


def _slug(name, taken):
    base = ''.join(c if c.isalnum() and c.isascii() else '-' for c in name.lower()).strip('-')
    base = '-'.join(x for x in base.split('-') if x) or 'p'
    sl, n = base, 1
    while sl in taken:
        n += 1
        sl = '%s-%d' % (base, n)
    return sl


def _counts(pid, sid):
    return len(glob.glob(os.path.join(stats_dir(pid, sid), 'db', 'results', '*.json')))


def profiles():
    """Every profile and season, how many finished races each season holds, and which one is active."""
    d = _profiles()
    for p in d['profiles']:
        for se in p['seasons']:
            se['races'] = _counts(p['id'], se['id'])
    return d


def set_active(profile, season):
    d = _profiles()
    p, se = _find(d, profile, season)
    if p is None or se is None:
        raise RefError('No such player or season.')
    d['active'] = [profile, season]
    _save_profiles(d)
    _use(profile, season)
    return profiles()


def add_profile(name):
    """A new player with an empty Season 1; it becomes the active one."""
    name = _clean_name(name, 'A player name')
    d = _profiles()
    same = next((p['name'] for p in d['profiles'] if p['name'].lower() == name.lower()), None)
    if same or name.lower() in ('claude bot', 'bot', 'claude'):
        raise RefError('There is already a player called %s.' % (same or name))
    pid = _slug(name, {p['id'] for p in d['profiles']})
    d['profiles'].append({'id': pid, 'name': name, 'seasons': [{'id': 'main', 'name': 'Season 1'}]})
    d['active'] = [pid, 'main']
    _save_profiles(d)
    _use(pid, 'main')
    return profiles()


def add_season(name, profile=None):
    """A new, empty season for a player (the active one by default); it becomes the active one."""
    name = _clean_name(name, 'A season name')
    d = _profiles()
    pid = profile or d['active'][0]
    p, _ = _find(d, pid)
    if p is None:
        raise RefError('No such player.')
    same = next((se['name'] for se in p['seasons'] if se['name'].lower() == name.lower()), None)
    if same:
        raise RefError('%s already has a season called %s.' % (p['name'], same))
    sid = _slug(name, {se['id'] for se in p['seasons']})
    p['seasons'].append({'id': sid, 'name': name})
    d['active'] = [pid, sid]
    _save_profiles(d)
    _use(pid, sid)
    return profiles()


def _ensure_partition(d, pid, pname, sid, sname):
    """An imported race's player and season, created here if this device does not have them yet."""
    p, se = _find(d, pid, sid)
    if p is None:
        p = {'id': pid, 'name': _clean_name(pname or pid, 'A player name'), 'seasons': []}
        d['profiles'].append(p)
    if se is None:
        se = {'id': sid, 'name': _clean_name(sname or sid, 'A season name')}
        p['seasons'].append(se)


def call(name, args_json):
    """worker.js -> one function, JSON in and out; a RefError comes back as {'error': text}."""
    try:
        _use(*_active())
        return json.dumps({'ok': globals()[name](**json.loads(args_json or '{}'))}, ensure_ascii=False)
    except RefError as e:
        return json.dumps({'error': str(e)}, ensure_ascii=False)


def seed_baseline():
    """Copy any shipped result record or att file this device does not have yet (first launch, or a newer app)."""
    n = 0
    main = stats_dir(*MAIN)                             # j1-j24 are Jeff's Season 1
    for sub, dst in (('results', os.path.join(main, 'db', 'results')), ('att', main)):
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
    for d in (glob.glob(os.path.join(ROOT, 'races', tag + '*')) + glob.glob(os.path.join(PERSIST, 'stats', 'db', 'results', tag + '*.json'))
              + glob.glob(os.path.join(PERSIST, 'seasons', '*', '*', 'db', 'results', tag + '*.json'))):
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
        note, sets = 'The app was updated; the new rules engine replays this race identically, so it takes over from here.', []
        if not st['game'].get('rev_back'):
            # rules 24 (28 Dec 2026, Jeff's report): switched on for races already in progress too
            sets = ['--set', 'rev_back=true', '--set', 'golden_wait=true']
            note += (' From now on a reversed curse can be reversed again, and the Curse of the Golden Carriage also stops '
                     'a team already waiting for that train.')
        if not st['game'].get('hide_att'):
            # rules 26 (29 Dec 2026, Jeff's request): likewise
            sets += ['--set', 'hide_att=true']
            note += ' From now on neither team is told what the other is attempting, only where it is and what it completes.'
        if not st['game'].get('mult_stack'):
            # rules 27 (2 Jan 2027, Jeff's report): likewise, and a share lost that way earlier in the race is made good (mult_again)
            sets += ['--set', 'mult_stack=true']
            note += ' From now on 2x Reward and 3x Reward cards played together add up: two 2x Rewards make 3x.'
        if not st['game'].get('luck_stack'):
            # rules 28 (2 Jan 2027, Jeff's request): likewise (luck_again)
            sets += ['--set', 'luck_stack=true']
            note += (' Lucky Charms played together add up as well: two make each try twice as likely. So do Curses of '
                     'Butterfingers: two leave a third of the chance.')
        try:
            return _ref('rules', '--race', race, '--note', note, *sets)
        except RefError as e:
            raise RefError('The app was updated, and the new rules engine would change what already happened in this '
                           'race, so it can not take over. ' + str(e))


_join, _orders, _rekey = join, orders, rekey


def open_race(race):
    """The documents of a race being opened. After an app update a race in progress moves to the new engine here, not only
    at the next orders, because a rules change can alter the decision in front of the player (rules 24)."""
    if phase(race) == 'running':
        try:
            if _ensure_engine(race) is not None:
                _ref('export', '--race', race)
                _prune(race)
        except RefError:
            pass                    # said when orders are sent
    return docs(race)


def join(race, doc):            # noqa: F811
    st = json.load(open(os.path.join(ROOT, 'races', race, 'sealed', 'state.json')))
    if st['meta'].get('engine_sha') != ref.engine_sha() or st['meta'].get('data_sha') != ref.Data(ROOT).sha:
        raise RefError('This race was set up before the app was updated, so it can not start. Delete it (x in Races) '
                       'and start a new one.')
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
    """Every finished race on this device (its own and imported), from every player and season, with what the Season
    page and an independent check need: the result record, the luck record and the audit bundle (base64 zip).
    Format 2 (profiles, 19 Dec 2026) adds each race's player and season; format 1 files are all Jeff's Season 1."""
    import base64
    out = []
    d = _profiles()
    for p in d['profiles']:
        for se in p['seasons']:
            sd = stats_dir(p['id'], se['id'])
            for f in sorted(glob.glob(os.path.join(sd, 'db', 'results', '*.json'))):
                race = os.path.basename(f)[:-5]
                if (p['id'], se['id']) == MAIN and os.path.exists(os.path.join(BASE, 'results', race + '.json')):
                    continue                            # shipped with the app: Claude already has it
                e = {'race': race, 'profile': p['id'], 'pname': p['name'], 'season': se['id'], 'sname': se['name'],
                     'result': json.load(open(f))}
                a = os.path.join(sd, 'att_%s.json' % race)
                if os.path.exists(a):
                    e['att'] = json.load(open(a))
                z = os.path.join(ROOT, 'races', race, 'jljn-%s-audit.zip' % race)
                if os.path.exists(z):
                    e['audit_zip'] = base64.b64encode(open(z, 'rb').read()).decode()
                out.append(e)
    return {'app': 'japanorama-offline', 'v': 2, 'device': device, 'exported': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
            'profiles': [{'id': p['id'], 'name': p['name'], 'seasons': [{'id': se['id'], 'name': se['name']} for se in p['seasons']]}
                         for p in d['profiles']], 'races': out}


def _finished():
    """Every finished race on this device, whoever played it, but not the ones shipped with the app: race -> (player id, season id,
    result record)."""
    out = {}
    for p in _profiles()['profiles']:
        for se in p['seasons']:
            for f in sorted(glob.glob(os.path.join(stats_dir(p['id'], se['id']), 'db', 'results', '*.json'))):
                race = os.path.basename(f)[:-5]
                if os.path.exists(os.path.join(stats_dir(p['id'], se['id']), 'att_%s.json' % race)) and (
                        (p['id'], se['id']) != MAIN or not os.path.exists(os.path.join(BASE, 'results', race + '.json'))):
                    out[race] = (p['id'], se['id'], f)
    return out


def _take(d, e):
    """Add another device's finished race `e` (result and luck record, and what was finished before it) to its own player and
    season, created in `d` when missing. Returns that (player, season); None if there is nothing to add; 'clash' when a different
    race of that name is already here."""
    race = str(e.get('race', ''))
    if not race.isalnum() or not isinstance(e.get('result'), dict) or not isinstance(e.get('att'), list):
        return None
    pid, sid = str(e.get('profile') or 'jeff'), str(e.get('season') or 'main')
    if not all(c.isalnum() or c == '-' for c in pid + sid):
        return None
    if os.path.exists(os.path.join(BASE, 'results', race + '.json')):
        return None
    mine = _finished().get(race)
    if mine or os.path.isdir(os.path.join(ROOT, 'races', race)):
        try:
            commit = json.load(open(mine[2]))['commit'] if mine else json.load(open(os.path.join(ROOT, 'races', race, 'public', 'commit.json')))['commit']
        except (OSError, ValueError, KeyError):
            commit = None
        return None if commit == e['result'].get('commit') else 'clash'
    _ensure_partition(d, pid, e.get('pname'), sid, e.get('sname'))
    _save_profiles(d)
    sd = stats_dir(pid, sid)
    os.makedirs(os.path.join(sd, 'db', 'results'), exist_ok=True)
    json.dump(e['att'], open(os.path.join(sd, 'att_%s.json' % race), 'w'))
    json.dump(e['result'], open(os.path.join(sd, 'db', 'results', race + '.json'), 'w'))
    if isinstance(e.get('before'), list):
        f = os.path.join(sd, 'before.json')
        try:
            b = json.load(open(f))
        except (OSError, ValueError):
            b = {}
        b.setdefault(race, [str(r) for r in e['before']])
        json.dump(b, open(f, 'w'))
    return pid, sid


# ---------------------------------------------------------------- saves on GitHub (app 1.12, 31 Dec 2026, Jeff's request)
# The page (42-sync.js) keeps one file per finished race on the repo's `saves` branch and a list of players and seasons. A finished
# race never changes and is never deleted, and players and seasons are only ever added, so two devices merge by taking what the
# other has. The Season page and Achievements rebuild themselves when next opened (_cached).
def _plist(d):
    return [{'id': p['id'], 'name': p['name'], 'seasons': [{'id': se['id'], 'name': se['name']} for se in p['seasons']]} for p in d['profiles']]


def sync_list():
    """Names only: the finished races here, the ones still running, and the players with their seasons."""
    fin = _finished()
    return {'races': sorted(fin), 'open': sorted(os.path.basename(x) for x in glob.glob(os.path.join(ROOT, 'races', '*')) if os.path.basename(x) not in fin),
            'profiles': _plist(_profiles())}


def sync_get(race):
    """One finished race as it is saved."""
    pid, sid, f = _finished()[race]
    p, se = _find(_profiles(), pid, sid)
    sd = stats_dir(pid, sid)
    out = {'app': 'japanorama-save', 'v': 1, 'race': race, 'profile': pid, 'pname': p['name'], 'season': sid, 'sname': se['name'],
           'result': json.load(open(f)), 'att': json.load(open(os.path.join(sd, 'att_%s.json' % race)))}
    try:
        out['before'] = json.load(open(os.path.join(sd, 'before.json')))[race]
    except (OSError, ValueError, KeyError):
        pass
    return out


def sync_add(saves, plist=None):
    """Take what the other devices saved. `clash`: races whose name is already taken here by another race (left alone)."""
    d = _profiles()
    for p in plist or []:
        for se in (p.get('seasons') or []) if isinstance(p, dict) else []:
            pid, sid = str(p.get('id') or ''), str(se.get('id') or '')
            if pid and sid and all(c.isalnum() or c == '-' for c in pid + sid):
                try:
                    _ensure_partition(d, pid, p.get('name'), sid, se.get('name'))
                except RefError:
                    pass
    _save_profiles(d)
    added, clash = [], []
    for e in saves:
        r = _take(d, e) if isinstance(e, dict) else None
        if r == 'clash':
            clash.append(e['race'])
        elif r:
            added.append(e['race'])
    return {'added': added, 'clash': clash, 'profiles': profiles(), 'plist': _plist(_profiles())}


def import_results(doc):
    """Another device's export: add its races to this device, each to its own player and season (created here when
    missing; a format 1 file is all Jeff's Season 1). Results and luck records only."""
    if not isinstance(doc, dict) or doc.get('app') != 'japanorama-offline':
        raise RefError('That file is not a Japanorama export.')
    d = _profiles()
    added, touched = [], set()
    for e in doc.get('races', []):
        part = _take(d, e)
        if part and part != 'clash':
            added.append(e['race'])
            touched.add(part)
    _save_profiles(d)
    act = _active()
    for part in sorted(touched - {act}):
        _use(*part)
        season_html()
    _use(*act)
    return {'added': added, 'html': season_html() if act in touched else None, 'profiles': profiles()}


def season_cached():
    return _cached('season.html')


def delete_race(race):
    """Delete a race that never finished (a finished one stays: it is part of the season)."""
    if not race.isalnum() or phase(race) == 'finished':
        raise RefError('Only an unfinished race can be deleted.')
    shutil.rmtree(os.path.join(ROOT, 'races', race))
    return True
