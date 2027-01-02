"""Lucky Charms and Curses of Butterfingers add up (rules 28, 2 Jan 2027, Jeff's request).   python3 tests/t_luck.py [engine of rules 27]

1. The engine: what each mix in force makes of the next attempt's chance, in an attempt that unfolds and in one rolled in one go,
   and that all of it is used up by that attempt.
2. Races in progress under rules 27, the deck stacked with both cards: two Lucky Charms played, the app updated before the attempt,
   the next attempt looked at, the race played to its end and verified. Whole races under rules 28 as well."""
import sys, os, json, base64, shutil, subprocess, hashlib
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STEP = sys.argv[1:2] == ['--step']
OLD = sys.argv[1] if len(sys.argv) > 1 and not STEP else None


def setup(T, engine):
    for d in ('engine', 'data', 'stats', 'statspage'):
        shutil.rmtree(os.path.join(T, d), ignore_errors=True)
        shutil.copytree(engine if d == 'engine' else os.path.join(ROOT, d), os.path.join(T, d), ignore=shutil.ignore_patterns('raw', '__pycache__', 'att_*', 'db'))
    f = os.path.join(T, 'data', 'deck3.json')
    d = json.load(open(f))
    d['cards'] = [('lucky#%d' if n % 3 else 'butter#%d') % (n + 10) for n in range(44)] + d['cards'][44:]
    json.dump(d, open(f, 'w'), ensure_ascii=False, indent=1)


def step(T, rid, act):
    sys.path.insert(0, os.path.join(T, 'engine'))
    import offline, game, bot
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    kf = os.path.join(T, rid + '.key')
    st = lambda: json.load(open(os.path.join(T, 'races', rid, 'sealed', 'state.json')))['game']

    def send(o):
        P = st()['players']['jeff']
        o = dict(o, seq=P['oseq'] + 1, t=P['decision_t'], race=rid)
        iv = os.urandom(12)
        ct = base64.b64encode(iv + AESGCM(base64.b64decode(open(kf).read())).encrypt(iv, json.dumps(o, ensure_ascii=False).encode(), ('JLJN|%s|orders' % rid).encode())).decode()
        return offline.orders(rid, {'race': rid, 'seq': o['seq'], 'blob': ct, 't': P['decision_t'], 'at': 0})

    def own():
        g = game.Game(game.Data(T), game.Rand(b'x' * 32), st())
        bot.ME = 'jeff'
        try:
            return bot.turn(g, 'hard', hashlib.sha256(b't').digest())
        finally:
            bot.ME = 'claude'
    isl = lambda c: c.split('#')[0] == 'lucky'
    if act == 'new':
        K, E = os.urandom(32), os.urandom(32)
        r = offline.new_race(rid)
        pub = serialization.load_der_public_key(base64.b64decode(r['docs']['public']['pubkey']))
        blob = base64.b64encode(pub.encrypt(json.dumps({'k': base64.b64encode(K).decode(), 'e': base64.b64encode(E).decode(), 'race': rid, 'level': 'easy'}).encode(),
                                            padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))).decode()
        offline.join(rid, {'race': rid, 'blob': blob})
        open(kf, 'w').write(base64.b64encode(K).decode())
    if act == 'two':
        while st()['phase'] == 'running':
            P = st()['players']['jeff']; o = own()
            if P['need'] == 'pick':
                pk = P['pick']; keep = sorted(pk['drawn'], key=lambda c: not isl(c))[:min(pk['n'], len(pk['drawn']))]
                o = {'keep': keep, 'discard': sorted(P['hand'] + keep, key=lambda c: not isl(c))[5:]}
            L = [c for c in P['hand'] if isl(c)]
            if P['need'] == 'plan' and len(L) > 1:
                send({'plan': [{'op': 'play', 'card': c} for c in L[:2]]}); break
            if o.get('plan'):
                o = dict(o, plan=[x for x in o['plan'] if not (x['op'] == 'play' and isl(x['card']))])
            send(o)
    if act == 'open':
        offline.open_race(rid)
    if act == 'attempt':           # Jeff's seat up to its next attempt, playing no other charm
        n0 = len(st()['players']['jeff']['log'])
        while st()['phase'] == 'running' and not any(': each try at "' in e['msg'] for e in st()['players']['jeff']['log'][n0:]):
            o = own()
            if o.get('plan'):
                o = dict(o, plan=[x for x in o['plan'] if not (x['op'] == 'play' and isl(x['card']))])
            send(o)
    if act == 'end':
        while st()['phase'] == 'running':
            offline.orders(rid, offline.bot_orders(rid, open(kf).read()))
        notes = [e['msg'] for p in st()['players'].values() for e in p['log'] if ': each try at "' in e['msg'] and ('2 ' in e['msg'][:3] or '3 ' in e['msg'][:3] or ' 2 C' in e['msg'])]
        offline.finish(rid)
        q = subprocess.run([sys.executable, '-I', os.path.join(T, 'races', rid, 'audit', 'engine', 'verify.py')], capture_output=True, text=True)
        print(json.dumps({'verify': (q.stdout.strip().split('\n') or [''])[-1], 'err': q.stderr[-300:], 'several': notes[:6]}))
        return
    s = st(); P = s['players']['jeff']
    a = P['act'] or {}
    print(json.dumps({'phase': s['phase'], 'rules': s['rules'], 'stack': s.get('luck_stack'), 'lucky': P.get('lucky'), 'luckies': P.get('luckies'), 'need': P['need'], 't': P['decision_t'],
                      'note': [e['text'] for e in s['public'] if e['kind'] == 'rules'][-1:], 'log': [e['msg'] for e in P['log'] if e['k'] == 'card'][-4:],
                      'butter': sum(1 for e in s['effects'] if e['kind'] == 'butter' and e['on'] == 'jeff' and not e.get('used')), 'm': (a.get('live') or P.get('last') or {}).get('m')}))


if STEP:
    step(*sys.argv[2:])
    sys.exit()
ok = True


def check(w, c, x=''):
    global ok
    ok &= bool(c)
    print('ok  ' if c else 'FAIL', w, '' if c else x, flush=True)


sys.path.insert(0, os.path.join(ROOT, 'engine'))
import game as G  # noqa: E402
D = G.Data(ROOT)


def attempt(rules, lucky, butter, live=True):
    """Start the first challenge on the board that can be done here; what the attempt got, and what is left in force."""
    g = G.Game.initial(D, G.Rand(b'l' * 32), 'l', 'easy', rules=rules)
    if not live:
        g.s.pop('live'); D.live = None
    P = g.P('jeff')
    P['hand'] = ['lucky#%d' % (i + 1) for i in range(lucky)]
    for c in list(P['hand']):
        assert g.start_play('jeff', {'op': 'play', 'card': c}, 480) == 'next'
    for i in range(butter):
        g.s['effects'].append({'kind': 'butter', 'by': 'claude', 'on': 'jeff', 't': 480})
    seen = {}
    f = g.sim_chal
    g.sim_chal = lambda pl, cid, o, *r: seen.update(p=o[3]) or f(pl, cid, o, *r)
    from game import options_at
    for cid in g.s['board'] if live else list(D.chals):
        g.s['board'] = g.s['board'] if live else [cid]
        for o in options_at(D, cid, P['at']):
            if bool(g.lv_par(cid)) == live and (live or 0 < o[3] < 0.3) and g.start_chal('jeff', {'op': 'chal', 'c': cid, 'site': o[0], 'until': 1200}, 480) == 'started':
                n = [e['msg'] for e in P['log'] if ': each try at' in e['msg']]
                return {'m': P['act']['live']['m'] if live else round(seen['p'] / o[3], 2), 'left': (P.get('lucky'), P.get('luckies') or [], len(g.effects('butter', 'jeff'))), 'note': n[-1:], 'log': [e['msg'] for e in P['log'] if e['msg'].startswith('Played')]}


for l, b, want, words in ((0, 0, 1, None), (1, 0, 1.5, 'one and a half times'), (2, 0, 2, 'twice'), (3, 0, 2.5, 'two and a half times'), (0, 1, .5, 'half'), (0, 2, .3333, 'a third of'),
                          (1, 1, .75, 'three quarters of'), (2, 1, 1, 'just'), (2, 2, .6667, 'two thirds of'), (1, 2, .5, 'half')):
    r = attempt('jn-rules-28', l, b)
    check('%d charms, %d curses: %gx, all used up' % (l, b, want), r and r['m'] == want and r['left'] == (None, [], 0) and (not words and not r['note'] or words and 'has %s the usual chance' % words in r['note'][0]), r)
r = attempt('jn-rules-28', 2, 0)
check('the second charm says what they make together', 'has one and a half times' in r['log'][0] and 'has twice the usual' in r['log'][1], r['log'])
r = attempt('jn-rules-27', 2, 2)
check('rules 27 unchanged', r['m'] == .75, r)
r = attempt('jn-rules-28', 2, 0, live=False)
check('an attempt rolled in one go: twice the chance, used up', r and r['m'] == 2 and r['left'][0] is None, r)
if OLD:
    T, me = '/tmp/lr_luck', os.path.abspath(__file__)
    shutil.rmtree(T, ignore_errors=True)
    os.makedirs(T)

    def run(rid, act):
        q = subprocess.run([sys.executable, me, '--step', T, rid, act], capture_output=True, text=True)
        if q.returncode:
            raise SystemExit('%s %s: %s' % (rid, act, q.stderr[-1500:]))
        return json.loads([x for x in q.stdout.strip().split('\n') if x[:1] == '{'][-1])
    setup(T, OLD)
    R = {}
    for rid in ('u1', 'u2'):
        run(rid, 'new'); R[rid] = run(rid, 'two')
    for d in ('engine',):
        shutil.rmtree(os.path.join(T, d)); shutil.copytree(os.path.join(ROOT, d), os.path.join(T, d), ignore=shutil.ignore_patterns('__pycache__'))
    for rid, a in R.items():
        if a['phase'] != 'running':
            print('    %s: over before two charms came up' % rid); continue
        b = run(rid, 'open')
        check('%s: switched, and says so' % rid, b['stack'] and 'Lucky Charms played together' in b['note'][0] and b['need'] == a['need'] and b['t'] == a['t'], b)
        check('%s: the charm that had been replaced is back in force' % rid, len(b['luckies']) == 2 and b['lucky'], b)
        c = run(rid, 'attempt')
        if c['phase'] == 'running' or c['log']:
            print('    ', c['log'][-1], '| curses on him at the update:', b['butter'])
            check('%s: the next attempt has both' % rid, '2 Lucky Charms' in c['log'][-1] and not c['luckies'], c)
        e = run(rid, 'end'); check('%s: played to the end, verified' % rid, e['verify'] == 'VERIFIED', e)
    for rid in ('w1', 'w2', 'w3'):
        run(rid, 'new'); e = run(rid, 'end'); check('%s, new under rules 28: verified' % rid, e['verify'] == 'VERIFIED', e); print('    ', e['several'])
print('PASS' if ok else 'FAIL')
