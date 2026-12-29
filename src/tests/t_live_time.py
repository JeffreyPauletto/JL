"""Rules 25: do attempts take as long as the engine expects, and as long as they did under rules 24? Plays each challenge many
times without stops ('auto') from stations where it can be done, with no end to the day."""
import sys, os, json, hashlib, random, statistics as st
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'engine')); sys.path.insert(0, os.path.join(ROOT, 'build'))
import game as G, live
N = int(sys.argv[1]) if len(sys.argv) > 1 else 240
D = G.Data(ROOT)
old = G.Game.initial(D, G.Rand(b'o' * 32), 'o', 'medium', 'jn-rules-24')
OLD = {c: dict(D.chals[c]) for c in D.chals}
g = G.Game.initial(D, G.Rand(b'n' * 32), 'n', 'medium', 'jn-rules-25')
rnd = random.Random(5)
rows, bad = [], []
for cid in sorted(D.live):
    c = D.chals[cid]
    sts = [i for i in range(len(D.st)) if G.options_at(D, cid, i)]
    got, want, nom = [], [], []
    for n in range(N):
        s = rnd.choice(sts); o = G.options_at(D, cid, s)[0]
        g.R = G.Rand(hashlib.sha256(('%s|%d' % (cid, n)).encode()).digest())
        g.P('jeff')['at'] = s; g.P('jeff').pop('srch', None); g.P('jeff').pop('shut', None)
        t = 480 + rnd.randrange(0, 300)
        par = g.lv_par(cid, o[0])
        r = G.lv_total(D, par, cid, o, s, t)
        if r is None:
            continue
        L = g.lv_start('jeff', cid, o, t, {'auto': True}, 1); L['until'] = 10 ** 7
        what, te, L2 = g.lv_run('jeff', cid, L, s)
        if what != 'ok':
            continue
        got.append(te - t + L2['bk']); want.append(r[0])
        a, w, p = OLD[cid]['attempt'], live.waits(OLD[cid]), OLD[cid]['p']
        wh = OLD[cid]['where']; acc = wh.get('access') if wh['kind'] != 'sites' else o[1]
        if o[0] in (-1, -2) and wh['kind'] == 'sites':
            b = wh['also' if o[0] == -1 else 'also2']; a, p = b.get('attempt', a), b.get('p', p)
        if OLD[cid]['retry'] == 'per_train':
            a = max(3, round(60 / max(.5, D.sk_tph[s])))
        nom.append(2 * (acc or 0) + live.core(a, w, p))
    m, e, o_ = st.mean(got), st.mean(want), st.mean(nom)
    se = st.pstdev(got) / len(got) ** .5
    rows.append((cid, D.live[cid]['way'], D.live[cid]['k'], len(sts), m, e, o_, m / o_))
    if abs(m - e) > 4 * se + 4 and D.live[cid]['k'] != 'trains':
        bad.append((cid, round(m), round(e), round(se, 1)))
if '-v' in sys.argv:
    for r in rows:
        print('%-14s %s %-6s %4d stations  played %4.0f  expected %4.0f  rules 24 %4.0f  x%.2f' % r)
q = sorted(r[7] for r in rows)
print('challenges %d: played / rules 24: mean %.3f, median %.3f, 10%%-90%% %.2f-%.2f' % (len(rows), st.mean(q), st.median(q), q[len(q) // 10], q[9 * len(q) // 10]))
for w in 'PSWV':
    v = [r[7] for r in rows if r[1] == w]; print('  ', w, len(v), 'x%.2f' % st.mean(v), 'lowest', min((r[7], r[0]) for r in rows if r[1] == w), 'highest', max((r[7], r[0]) for r in rows if r[1] == w))
print('played vs expected off:', bad)
print('PASS' if not bad and .93 < st.mean(q) < 1.07 else 'CHECK')
