"""Hidden attempts (rules 26, 29 Dec 2026): nothing a team is shown may depend on what the other team is attempting.

    .venv/bin/python tests/t_hidden.py [races] [level level ...]

Whole races, bot against bot. At every decision two things are checked for the team that decides:
  what it is shown    its view and the public document are worked out again from a copy of the state in which the other team's
                      attempts never happened (or are at another challenge): they have to be the same to the last byte
  when it is asked    from the moment both are under way, the race is played on to this team's next decision, once as it is and
                      once with the other team standing still instead of attempting: same time, same question, same choices
                      (as long as the other team completed nothing, played no card and did not travel in between)"""
import collections, hashlib, json, multiprocessing as mp, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT + '/engine')
import game as G, bot
J = lambda x: json.dumps(x, sort_keys=True, ensure_ascii=False)
D = None


def turn(g, pl, level, key):
    bot.ME = pl
    try:
        return bot.turn(g, level, key)
    finally:
        bot.ME = 'claude'


def erased(s, q, swap=False):
    """The state with team q's attempts gone (never made), or, with swap, its attempt under way at another challenge."""
    s = json.loads(json.dumps(s))
    P = s['players'][q]
    if swap:
        if P['mode'] == 'chal' and P['act']:
            o = next(c for c in s['board'] if c != P['act']['c'])
            for e in s['public']:
                if e['kind'] == 'chal_start' and e.get('pl') == q and e['t'] == P['act']['start']:
                    e['cid'], e['text'] = o, e['text'].replace('"', '~') + ' swapped and longer'
            P['act']['c'], P['act']['label'], P['act']['start'] = o, 'elsewhere', P['act']['start'] - 7
        return s
    if P['mode'] == 'chal':
        P['mode'], P['act'] = 'idle', None
        if P['need'] == 'live':
            P['need'], P['opts'] = 'plan', None
    P['chal_n'], P['once'], P['tried'], P['debt'] = P['chal_ok'], [], {}, 0
    P['log'], P['last'], P['shut'], P['srch'] = [], None, {}, {}
    s['public'] = [e for e in s['public'] if not (e['kind'] in ('chal_start', 'chal_fail') and e.get('pl') == q)]
    for e in s['effects']:
        if e['on'] == q:
            e.pop('used', None)
    return s


def shown(D, R, s, pl):
    g = G.Game(D, R, s)
    return J(g.public()), J(g.view(pl))


def ask(g, pl):
    P = g.P(pl)
    return J([P['decision_t'], P['need'], P['opts'], P['reason'], P['pick'], g.view(pl).get('live')])


def on_to(D, R, s, pl, lv, keys, still):
    """Play on to pl's next decision; `still`: the other team stands still instead of attempting."""
    g = G.Game(D, R, json.loads(json.dumps(s)))
    q = G.other(pl)
    n0 = len(g.s['public'])
    if still:
        P = g.P(q)
        P['tok'] += 1
        P['mode'], P['act'], P['need'], P['opts'], P['orders'], P['plan'] = 'wait', {'until': 10 ** 9, 'start': g.s['now']}, None, None, None, []
        g.s['awaiting'] = [x for x in g.s['awaiting'] if x != q]
    for _ in range(60):
        g.advance()
        if g.s['phase'] != 'running' or pl in g.s['awaiting']:
            break
        for x in list(g.s['awaiting']):
            if g.P(x)['orders'] is None:
                ok, e, _w = g.submit(x, turn(G.Game(D, R, json.loads(json.dumps(g.s))), x, lv[x], keys[x]))
                assert ok, e
    return g, g.s['public'][n0:]


def race(a):
    global D
    seed, la, lb = a
    if D is None:
        D = G.Data(ROOT)
    R = G.Rand(hashlib.sha256(b'hidden|%d' % seed).digest())
    g = G.Game.initial(D, R, 'hid%d' % seed, la, os.environ.get('RULES', 'jn-rules-27'))
    keys = {pl: hashlib.sha256(('h|%d|%s' % (seed, pl)).encode()).digest() for pl in G.PLAYERS}
    lv = {'claude': la, 'jeff': lb}
    C, bad = collections.Counter(), []
    while g.s['phase'] == 'running' and g.s['now'] < 25 * 1440:
        for pl in list(g.s['awaiting']):
            q = G.other(pl)
            P, Q = g.P(pl), g.P(q)
            C['decisions'] += 1
            real = shown(D, R, json.loads(json.dumps(g.s)), pl)
            for sw in (False, True):
                if shown(D, R, erased(g.s, q, sw), pl) != real:
                    bad.append(('shown', seed, pl, P['decision_t'], 'swap' if sw else 'erased'))
            C['other attempting'] += Q['mode'] == 'chal'
            C['other has failed'] += any(e['kind'] == 'chal_fail' and e.get('pl') == q for e in g.s['public'])
            C['other used Butterfingers'] += any(e.get('used') and e['on'] == q for e in g.s['effects'])
            C['other stuck draw'] += any(e['kind'] == 'stuck' and e.get('pl') == q for e in g.s['public'])
            v = json.loads(real[1])
            txt = J([e for e in v['news'] if e.get('pl') == q])
            if 'chal_start' in txt or 'chal_fail' in txt or 'rival' in real[1] or v['teams'][q]['where']['mode'] == 'chal':
                bad.append(('plain', seed, pl, P['decision_t']))
            own = sum(1 for e in g.s['public'] if e['kind'] in ('chal_start', 'chal_fail') and e.get('pl') == pl)
            if own != sum(1 for e in v['news'] if e['kind'] in ('chal_start', 'chal_fail')) or v['teams'][pl]['where'] != g.where(pl):
                bad.append(('own view', seed, pl, P['decision_t']))
        for pl in list(g.s['awaiting']):
            if g.P(pl)['orders'] is None:
                ok, e, _w = g.submit(pl, turn(G.Game(D, R, json.loads(json.dumps(g.s))), pl, lv[pl], keys[pl]))
                if not ok:
                    return seed, C, bad + [('rejected', seed, pl, e)]
        for pl in G.PLAYERS:                             # both under way: when is pl asked next?
            q = G.other(pl)
            if g.P(q)['mode'] == 'chal' and g.P(q)['act'] and q not in g.s['awaiting'] and g.P(pl)['finished'] is None:
                a1, news = on_to(D, R, g.s, pl, lv, keys, False)
                if a1.s['phase'] != 'running' or any(e['kind'] not in ('chal_start', 'chal_fail', 'deck') for e in news):
                    C['next question: other team did something public'] += 1
                    continue
                b1, _n = on_to(D, R, g.s, pl, lv, keys, True)
                C['next question compared'] += 1
                if ask(a1, pl) != ask(b1, pl):
                    bad.append(('asked', seed, pl, g.s['now'], ask(a1, pl)[:300], ask(b1, pl)[:300]))
        g.advance()
    f = g.news(full=True)
    if g.s['phase'] == 'finished' and (g.public()['news'] != f or not any(e['kind'] == 'chal_start' and e['pl'] == 'claude' for e in f)):
        bad.append(('after the race everything should show', seed))
    return seed, C, bad


if __name__ == '__main__':
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    L = sys.argv[2:] or ['medium', 'hard']
    with mp.Pool(min(4, os.cpu_count())) as p:
        res = p.map(race, [(i, L[i % len(L)], L[(i // len(L)) % len(L)]) for i in range(n)], chunksize=1)
    C, bad = collections.Counter(), []
    for _s, c, b in res:
        C.update(c)
        bad += b
    for k, v in C.most_common():
        print('%6d  %s' % (v, k))
    print('PASS' if not bad else 'FAIL %d' % len(bad), 'races', n)
    if bad:
        print(dict(collections.Counter(b[0] for b in bad)))
    for b in bad[:12]:
        print(b)
    sys.exit(1 if bad else 0)
