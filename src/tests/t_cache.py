"""Does the bot decide the same with fresh data as with data that has been in use all race? (caches in game.Data)  Bot against
bot; every decision is worked out twice.   python3 tests/t_cache.py [races] [level level] ; SEED0"""
import sys, os, json, copy, hashlib, collections, multiprocessing as mp
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'engine'))
import game as G, bot  # noqa: E402
B = None


def fresh():
    d = copy.copy(B)
    d.chals, d.ctypes, d.tt, d._site_idx, d._lvc = dict(B.chals), dict(B.ctypes), copy.copy(B.tt), {}, {}
    return d


def turn(D, s, pl, lv, key, R):
    bot.ME = pl
    try:
        return bot.turn(G.Game(D, R, json.loads(s)), lv, key)
    finally:
        bot.ME = 'claude'


def race(a):
    global B
    seed, la, lb = a
    B = B or G.Data(ROOT)
    R, D = G.Rand(hashlib.sha256(b'cache|%d' % seed).digest()), fresh()
    g = G.Game.initial(D, R, 'c%d' % seed, la, 'jn-rules-25')
    n, bad, appr = 0, [], 0
    while g.s['phase'] == 'running' and g.s['now'] < 30 * 1440:
        for pl in list(g.s['awaiting']):
            P = g.P(pl)
            if P['orders'] is None:
                s, key = json.dumps(g.s), hashlib.sha256(('k|%d|%s' % (seed, pl)).encode()).digest()
                lv = {'claude': la, 'jeff': lb}[pl]
                o, o2 = turn(D, s, pl, lv, key, R), turn(fresh(), s, pl, lv, key, R)
                n += 1; appr += bool(P['apprentice'])
                if o != o2:
                    bad.append((seed, pl, P['decision_t'], P['need'], P['apprentice'], json.dumps(o)[:150], json.dumps(o2)[:150]))
                if not g.submit(pl, o2)[0]:
                    bad.append((seed, pl, 'rejected')); return n, bad, appr
        g.advance()
    return n, bad, appr


if __name__ == '__main__':
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    la, lb = (sys.argv[2:4] + ['hard', 'medium'][len(sys.argv) - 2:])[:2] if len(sys.argv) > 2 else ('hard', 'medium')
    s0 = int(os.environ.get('SEED0', 0))
    with mp.Pool(os.cpu_count()) as p:
        res = p.map(race, [(s0 + i, la, lb) for i in range(N)], chunksize=1)
    bad = [x for r in res for x in r[1]]
    print(N, 'races,', sum(r[0] for r in res), 'decisions,', sum(r[2] for r in res), 'with an Apprentice challenge; decided differently:', len(bad), 'in', len({x[0] for x in bad}), 'races')
    for x in bad[:6]:
        print('  ', x)
    print('PASS' if not bad else 'FAIL')
