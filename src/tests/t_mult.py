"""Reward cards add up (rules 27, 2 Jan 2027, Jeff's report: two 2x Rewards in Hyogo paid 2x).   python3 tests/t_mult.py [old engine dir]

1. New races: what a completed challenge pays for every set of cards played, here and in other prefectures.
2. A race in progress under the old rules (needs the old engine, rules 26): two cards played together in Jeff's seat, the app
   updated at different moments, the missing share handed out, the race played to its end and verified.
The deck is stacked with reward cards (a changed deck3.json, the same for both engines), so the case comes up at all."""
import sys, os, json, base64, shutil, subprocess, hashlib
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OLD = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] != '--step' else None


def setup(T, engine):
    for d in ('engine', 'data', 'stats', 'statspage'):
        shutil.rmtree(os.path.join(T, d), ignore_errors=True)
        shutil.copytree(engine if d == 'engine' else os.path.join(ROOT, d), os.path.join(T, d), ignore=shutil.ignore_patterns('raw', '__pycache__', 'att_*', 'db'))
    f = os.path.join(T, 'data', 'deck3.json')
    d = json.load(open(f))
    d['cards'] = [('double#%d' if n % 4 else 'triple#%d') % (n + 10) for n in range(44)] + d['cards'][44:]
    json.dump(d, open(f, 'w'), ensure_ascii=False, indent=1)


def step(T, rid, act, arg=''):
    """Run in its own process, with the engine that is in T."""
    sys.path.insert(0, os.path.join(T, 'engine'))
    import offline, game, bot
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    kf = os.path.join(T, rid + '.key')
    st = lambda: json.load(open(os.path.join(T, 'races', rid, 'sealed', 'state.json')))['game']
    D = None

    def send(o):
        key = base64.b64decode(open(kf).read())
        P = st()['players']['jeff']
        o = dict(o, seq=P['oseq'] + 1, t=P['decision_t'], race=rid)
        iv = os.urandom(12)
        ct = base64.b64encode(iv + AESGCM(key).encrypt(iv, json.dumps(o, ensure_ascii=False).encode(), ('JLJN|%s|orders' % rid).encode())).decode()
        return offline.orders(rid, {'race': rid, 'seq': o['seq'], 'blob': ct, 't': P['decision_t'], 'at': 0})

    def own():
        s = st()
        g = game.Game(game.Data(T), game.Rand(b'x' * 32), s)
        bot.ME = 'jeff'
        try:
            return bot.turn(g, 'hard', hashlib.sha256(b't').digest())
        finally:
            bot.ME = 'claude'
    if act == 'new':
        K, E = os.urandom(32), os.urandom(32)
        r = offline.new_race(rid)
        pub = serialization.load_der_public_key(base64.b64decode(r['docs']['public']['pubkey']))
        blob = base64.b64encode(pub.encrypt(json.dumps({'k': base64.b64encode(K).decode(), 'e': base64.b64encode(E).decode(), 'race': rid, 'level': 'easy'}).encode(),
                                            padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))).decode()
        offline.join(rid, {'race': rid, 'blob': blob})
        open(kf, 'w').write(base64.b64encode(K).decode())
    if act == 'double':            # play on until Jeff's seat plays every reward card that fits, two or more, before one attempt that pays
        D = game.Data(T)
        game.Game(D, game.Rand(b'x' * 32), st())      # the race's own card types
        fits = lambda c, p: (game.pref_fits(D, D.ctype(c).get('in'), p) if D.ctype(c).get('mult') else D.ctype(c)['id'] == 'triple' and D.prefs[p]['ends'] == 'e')
        while st()['phase'] == 'running':
            s = st(); P = s['players']['jeff']; o = own()
            if P['need'] == 'pick':          # collect reward cards
                pk = P['pick']; rew = lambda c: c.split('#')[0] in ('double', 'triple')
                keep = sorted(pk['drawn'], key=lambda c: not rew(c))[:min(pk['n'], len(pk['drawn']))]
                pool = sorted(P['hand'] + keep, key=lambda c: not rew(c))
                o = {'keep': keep, 'discard': pool[5:]}
            plan = o.get('plan') or []
            here = D.pref(P['at'])
            i = next((i for i, x in enumerate(plan) if x['op'] == 'chal'), None)
            if P['need'] == 'plan' and i is not None and all(x['op'] == 'play' for x in plan[:i]):
                c = plan[i]['c']
                two = [x for x in P['hand'] if fits(x, here) and x != plan[i].get('eat')]
                if len(two) > 1 and D.chals[c]['reward'] and not P['triple']:
                    mult = [D.ctype(x).get('mult') or 3 for x in two]
                    send({'plan': [{'op': 'play', 'card': x} for x in two]})
                    print(json.dumps({'pref': here, 'cards': two, 'due': 1 + sum(m - 1 for m in mult), 'old': mult[-1], 'n0': sum(1 for e in st()['public'] if e['kind'] == 'chal_ok' and e.get('pl') == 'jeff')}))
                    return
                o = dict(o, plan=[x for x in plan if not (x['op'] == 'play' and fits(x['card'], here))])
            send(o)
        print('null')
    if act == 'until':             # play on until Jeff's seat has the question `arg` after completing a challenge with those cards on
        n0 = sum(1 for e in st()['public'] if e['kind'] == 'chal_ok' and e.get('pl') == 'jeff')
        want, later = arg.split('+')[0], int((arg.split('+') + ['0'])[1])
        pref = st()['players']['jeff']['at']
        while st()['phase'] == 'running':
            s = st(); P = s['players']['jeff']
            n = sum(1 for e in s['public'] if e['kind'] == 'chal_ok' and e.get('pl') == 'jeff')
            if n > n0 and P['need'] == want and later <= 0 or want == 'now':
                break
            if n > n0 and P['need'] == want:
                later -= 1
            o = own()
            if P['need'] == 'plan' and n == n0:      # no other reward card meanwhile
                o = dict(o, plan=[x for x in o['plan'] if not (x['op'] == 'play' and x['card'].split('#')[0] in ('double', 'triple'))])
            send(o)
    if act == 'open':
        offline.open_race(rid)
    if act in ('until', 'open', 'show'):
        s = st(); P = s['players']['jeff']
        print(json.dumps({k: P.get(k) for k in ('need', 'pick', 'reason', 'decision_t', 'mults', 'triple', 'hand', 'finished', 'plan')} |
                         {'stack': s.get('mult_stack'), 'phase': s['phase'], 'log': P['log'][-3:], 'oks': [e['cid'] for e in s['public'] if e['kind'] == 'chal_ok' and e.get('pl') == 'jeff'],
                          'note': [e['text'] for e in s['public'] if e['kind'] == 'rules'][-1:], 'cards': sorted(P['hand'] + s['players']['claude']['hand'] + s['pdeck'] + s['pdisc'] + ((P['pick'] or {}).get('drawn') or []) + ((s['players']['claude']['pick'] or {}).get('drawn') or []) + [x for p in s['pending'] if p['kind'] == 'pick' for x in p['drawn']])}))
    if act == 'end':
        while st()['phase'] == 'running':
            offline.orders(rid, offline.bot_orders(rid, open(kf).read()))
        offline.finish(rid)
        q = subprocess.run([sys.executable, '-I', os.path.join(T, 'races', rid, 'audit', 'engine', 'verify.py')], capture_output=True, text=True)
        print(json.dumps({'verify': (q.stdout.strip().split('\n') or [''])[-1], 'err': q.stderr[-400:], 'result': st()['result']}))


if sys.argv[1:2] == ['--step']:
    step(*sys.argv[2:])
    sys.exit()

ok = True


def check(w, c, x=''):
    global ok
    ok &= bool(c)
    print('ok  ' if c else 'FAIL', w, '' if c else x, flush=True)


# ---- 1. the sums, on a fresh race of the engine itself
sys.path.insert(0, os.path.join(ROOT, 'engine'))
import game as G  # noqa: E402
D = G.Data(ROOT)
HY, MIE, TOT = [next(p for p in D.prefs if D.pname(p) == n) for n in ('Hyogo', 'Mie', 'Tottori')]
c3 = next(c for c in D.chals if D.chals[c]['reward'] == 3)


def pays(rules, cards, pref, n_cid=c3):
    g = G.Game.initial(D, G.Rand(b'm' * 32), 'm', 'easy', rules=rules)
    P = g.P('jeff')
    for c, where in cards:
        P['at'] = next(i for i in range(len(D.st)) if D.pref(i) == where) if hasattr(D, 'st') else P['at']
        g.play_mult('jeff', c, where)
        P['log'].append({'t': 500, 'k': 'card', 'msg': 'x'})
    got = {}
    g.unlock = lambda pl, t, pr, draws, why: got.update(draws=draws, why=why)
    g.chal_reward = None
    return g, P, got


import re as _re  # noqa: E402
src = open(os.path.join(ROOT, 'engine', 'game.py')).read()
fn = _re.search(r'    def (\w+)\(self, pl, [^)]*\):(?:(?!\n    def ).)*?why = \'reward for "%s"\' % c\[\'name\'\]', src, _re.S).group(1)
print('   completing is Game.%s' % fn)
import inspect  # noqa: E402
sig = list(inspect.signature(getattr(G.Game, fn)).parameters)[1:]


def paid(rules, cards, pref):
    g, P, got = pays(rules, cards, pref)
    g.s['board'] = [c3] + g.s['board'][:4]
    args = dict(pl='jeff', t=600, cid=c3, pref=pref)
    getattr(g, fn)(*[args[k] if k in args else 0 for k in sig])
    return got.get('draws'), got.get('why', '').split('" ')[-1] if '(' in got.get('why', '') else '', P.get('mults') or [], P['triple']


d, t = 'double#1', 'triple#1'
for name, cards, pref, want in (('no card', [], HY, (3, 1)), ('one 2x in Hyogo', [(d, HY)], HY, (6, 2)), ('two 2x in Hyogo', [(d, HY), ('double#2', HY)], HY, (9, 3)),
                                ('one 3x in Mie', [(t, MIE)], MIE, (9, 3)), ('two 3x in Mie', [(t, MIE), ('triple#2', MIE)], MIE, (15, 5)),
                                ('a 2x on, completing in Tottori', [(d, HY)], TOT, (3, 1)), ('2x from Hyogo and 3x in Mie, completing in Mie', [(d, HY), (t, MIE)], MIE, (9, 3)),
                                ('the same, completing in Hyogo', [(d, HY), (t, MIE)], HY, (6, 2))):
    r = paid('jn-rules-27', cards, pref)
    left = [c for c, w in cards if not ((c[0] == 'd' and pref == HY) or (c[0] == 't' and pref == MIE))]
    check('%s: draw %d, keep %d' % ((name,) + want), r[0] == want and r[2] == left and r[3] == (left[-1] if left else None), r)
check('rules 26 unchanged: two 2x still pay 2x there', paid('jn-rules-26', [(d, HY), ('double#2', HY)], HY)[0] == (6, 2))

# ---- 2. races in progress
if OLD:
    T = '/tmp/lr_mult'
    shutil.rmtree(T, ignore_errors=True)
    os.makedirs(T)
    me = os.path.abspath(__file__)

    def run(rid, act, arg='', root=T):
        q = subprocess.run([sys.executable, me, '--step', root, rid, act, arg], capture_output=True, text=True)
        L = [x for x in q.stdout.strip().split('\n') if x[:1] == '{' or x == 'null']
        if q.returncode:
            print(q.stderr[-1500:])
            raise SystemExit('step %s %s failed' % (rid, act))
        return json.loads(L[-1]) if L else None
    setup(T, OLD)
    cases = [('pick', 'pick'), ('plan', 'plan'), ('later', 'plan+3'), ('before', 'now')]
    got = {}
    for k in range(6):
        rid = 'm%d' % k
        run(rid, 'new')
        dbl = run(rid, 'double')
        if dbl:
            got[rid] = dbl
        if len(got) == 2:
            break
    print('   ', got)
    for rid, dbl in got.items():
        for name, arg in cases:
            T2 = '%s_%s_%s' % (T, rid, name)
            shutil.rmtree(T2, ignore_errors=True)
            shutil.copytree(T, T2)
            a = run(rid, 'until', arg, T2)
            if a['phase'] != 'running':
                print('    %s %s: the race ended first' % (rid, name))
                continue
            shutil.rmtree(os.path.join(T2, 'engine'))
            shutil.copytree(os.path.join(ROOT, 'engine'), os.path.join(T2, 'engine'), ignore=shutil.ignore_patterns('__pycache__'))
            b = run(rid, 'open', '', T2)
            n = D.chals[(a['oks'][dbl['n0']:] or [c3])[0]]['reward']      # the challenge the cards were played for, whatever came after it
            x, had = dbl['due'], dbl['old']
            w = '%s, %s (%dx, was %dx)' % (rid, name, x, had)
            check(w + ': switched, and says so', b['stack'] and 'add up' in b['note'][0], b['note'])
            check(w + ': no card lost or made', a['cards'] == b['cards'], (len(a['cards']), len(b['cards'])))
            if name == 'pick':
                check(w + ': the open choice grows to all of it', b['need'] == 'pick' and len(b['pick']['drawn']) == n * x and b['pick']['n'] == x and b['pick']['drawn'][:n * had] == a['pick']['drawn'] and b['pick']['why'].endswith('(%dx)' % x), b['pick'])
            elif name == 'before':
                check(w + ': the cards on are all counted', len(b['mults'] or []) == len(dbl['cards']) and b['need'] == a['need'] and b['decision_t'] == a['decision_t'], (b['mults'], dbl))
            else:
                check(w + ': the missing share is offered first', b['need'] == 'pick' and len(b['pick']['drawn']) == n * (x - had) and b['pick']['n'] == x - had and b['decision_t'] == a['decision_t'], (b['need'], b['pick']))
                c = run(rid, 'pick1', '', T2) if False else None
            b2 = run(rid, 'open', '', T2)
            check(w + ': only once', b2 == b)
            e = run(rid, 'end', '', T2)
            check(w + ': played to the end, verified', e['verify'] == 'VERIFIED', e)
            shutil.rmtree(T2)
print('PASS' if ok else 'FAIL')
