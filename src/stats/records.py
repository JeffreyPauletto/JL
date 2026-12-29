import json, collections, re, math, sys
sys.path.insert(0, '/home/claude/jn/engine')
from game import Data
D = Data()
S = json.load(open('season_stats.json'))['races']
A = json.load(open('season_raw.json'))['attempts']
DAY = 1440
# offline app profiles (19 Dec 2026): profile.json in this folder names the player whose season this is
try:
    PROFILE = json.load(open('profile.json'))
except (OSError, ValueError):
    PROFILE = {}
WHO = PROFILE.get('who') or 'Jeff'
NAME = {'jeff': WHO, 'claude': 'Bot'}
def hm(t): m = int(t) % DAY; return '%02d:%02d' % (m // 60, m % 60)
def ft(t): return 'Day %d %s' % (int(t) // DAY + 1, hm(t))
def dur(m):
    m = int(round(m)); return '%dh %02dm' % (m // 60, m % 60) if m >= 60 else '%d min' % m
rows = [(r, pl, r['teams'][pl]) for r in S for pl in ('jeff', 'claude')]
def rec(title, items, kind):
    return {'title': title, 'kind': kind, 'items': items}
def it(r, pl, value, detail): return {'race': r['race'], 'who': NAME[pl], 'pl': pl, 'value': value, 'detail': detail}
R = []
fin = [(r, pl, t) for r, pl, t in rows if t['finished'] is not None]
f = min(fin, key=lambda x: x[2]['finished']); g = max(fin, key=lambda x: x[2]['finished'])
R.append(rec('Fastest to Wakkanai', [it(r_, pl_, ft(t_['finished']), 'the season’s quickest finish') for r_, pl_, t_ in fin if t_['finished'] == f[2]['finished']], 'most'))
R.append(rec('Slowest finish', [it(r_, pl_, ft(t_['finished']), 'still made it') for r_, pl_, t_ in fin if t_['finished'] == g[2]['finished']], 'least'))
# margins
mg = []
for r in S:
    a, b = r['teams']['jeff']['finished'], r['teams']['claude']['finished']
    if a is not None and b is not None and a != b:
        w = 'jeff' if a < b else 'claude'; mg.append((abs(a - b), r, w, None))
    elif (a is None) != (b is None):
        w = 'jeff' if a is not None else 'claude'; mg.append((None, r, w, 'the other team never finished'))
big = [m for m in mg if m[0] is not None]
if big:                     # a season of ties only has no margin (new profiles, 19 Dec 2026)
    m = max(big, key=lambda x: x[0])
    R.append(rec('Biggest winning margin', [it(m[1], m[2], dur(m[0]), 'ahead at Wakkanai')], 'most'))
dnf = [(r, pl) for r, pl, t in rows if t['finished'] is None]
if dnf: R.append(rec('Did not finish', [it(r, pl, 'DNF', '%d prefectures when the race ended' % r['teams'][pl]['unlocked']) for r, pl in dnf], 'least'))
x = max(rows, key=lambda x: (x[2]['unlocked'], x[0]['race'])); y = min(rows, key=lambda x: (x[2]['unlocked'], x[0]['race']))
R.append(rec('Most prefectures in a race', [it(r, pl, '%d' % t['unlocked'], 'unlocked') for r, pl, t in rows if t['unlocked'] == x[2]['unlocked']], 'most'))
R.append(rec('Fewest prefectures in a race', [it(r, pl, '%d' % t['unlocked'], 'unlocked') for r, pl, t in rows if t['unlocked'] == y[2]['unlocked']], 'least'))
bd = max(rows, key=lambda x: (x[2]['best_day'][1], -x[2]['best_day'][0]))
R.append(rec('Most prefectures unlocked in one day', [it(r, pl, '%d' % t['best_day'][1], 'on Day %d' % (t['best_day'][0] + 1)) for r, pl, t in rows if t['best_day'][1] == bd[2]['best_day'][1]], 'most'))
hk = [(r, pl, t) for r, pl, t in rows if t['hokkaido'] is not None]
h = min(hk, key=lambda x: x[2]['hokkaido'])
hi_ = [(r, pl, t) for r, pl, t in rows if t.get('hk_in')]
hi1 = min(t['hk_in'][0] for r, pl, t in hi_)
R.append(rec('Earliest into Hokkaido', [it(r, pl, ft(t['hk_in'][0]), 'arrived at %s' % D.sname(t['hk_in'][1]))
                                        for r, pl, t in hi_ if t['hk_in'][0] == hi1], 'most'))
R.append(rec('Earliest Hokkaido unlock', [it(h[0], h[1], ft(h[2]['hokkaido']), 'Hokkaido unlocked')], 'most'))
dr = max(rows, key=lambda x: x[2]['drought'][0])
dd = dr[2]['drought']
R.append(rec('Longest drought between unlocks', [it(dr[0], dr[1], dur(dd[0]), 'of playing time (08:00–20:00), %s to %s, ended by %s' % (ft(dd[1]), ft(dd[2][0]), D.pname(dd[2][1])))], 'least'))
# travel
k = max(rows, key=lambda x: x[2]['km']); k2 = min(rows, key=lambda x: x[2]['km'])
R.append(rec('Most ground covered', [it(k[0], k[1], '%s km' % format(k[2]['km'], ','), 'straight-line km between stops, summed')], 'most'))
R.append(rec('Least ground covered', [it(k2[0], k2[1], '%s km' % format(k2[2]['km'], ','), 'straight-line km between stops')], 'least'))
dk = max(rows, key=lambda x: x[2]['max_daykm'][1])
R.append(rec('Biggest travel day', [it(dk[0], dk[1], '%d km' % dk[2]['max_daykm'][1], 'on Day %d' % (dk[2]['max_daykm'][0] + 1))], 'most'))
lr = max(rows, key=lambda x: x[2]['longest'][0]); L = lr[2]['longest']
R.append(rec('Longest single ride', [it(lr[0], lr[1], dur(L[0]), '%s, %s → %s (%d km)' % (L[1], L[2], L[3], L[5]))], 'most'))
sk = max(rows, key=lambda x: x[2]['sk_min']); sk2 = min(rows, key=lambda x: x[2]['sk_min'])
R.append(rec('Most Shinkansen', [it(sk[0], sk[1], dur(sk[2]['sk_min']), 'on bullet trains')], 'most'))
R.append(rec('Least Shinkansen', [it(r, pl, dur(t['sk_min']) if t['sk_min'] else 'none', 'on bullet trains') for r, pl, t in rows if t['sk_min'] == sk2[2]['sk_min']], 'least'))
rd = max(rows, key=lambda x: x[2]['rides']); rd2 = min(rows, key=lambda x: x[2]['rides'])
R.append(rec('Most trains boarded', [it(rd[0], rd[1], '%d' % rd[2]['rides'], 'rides')], 'most'))
R.append(rec('Fewest trains boarded', [it(rd2[0], rd2[1], '%d' % rd2[2]['rides'], 'rides')], 'least'))
st = max(rows, key=lambda x: x[2]['stations'])
R.append(rec('Most stations passed through', [it(st[0], st[1], '%d' % st[2]['stations'], 'different stations')], 'most'))
# challenges
ca = max(rows, key=lambda x: x[2]['chal_n'])
R.append(rec('Most challenge attempts', [it(ca[0], ca[1], '%d' % ca[2]['chal_n'], '%d completed' % ca[2]['chal_ok'])], 'most'))
rate = lambda t: t['chal_ok'] / max(1, t['chal_n'])
cb = max(rows, key=lambda x: (rate(x[2]), x[2]['chal_n'])); cw = min(rows, key=lambda x: (rate(x[2]), -x[2]['chal_n']))
R.append(rec('Best challenge success rate', [it(cb[0], cb[1], '%d%%' % round(100 * rate(cb[2])), '%d of %d' % (cb[2]['chal_ok'], cb[2]['chal_n']))], 'most'))
R.append(rec('Worst challenge success rate', [it(cw[0], cw[1], '%d%%' % round(100 * rate(cw[2])), '%d of %d' % (cw[2]['chal_ok'], cw[2]['chal_n']))], 'least'))
AA = [a for a in A if a['mins'] > 0]
lo = max(AA, key=lambda a: a['mins'])
R.append(rec('Longest single attempt', [{'race': lo['race'], 'who': NAME[lo['pl']], 'pl': lo['pl'], 'value': dur(lo['mins']), 'detail': '“%s” at %s, %s' % (lo['name'], lo['station'], 'completed' if lo['done'] else 'failed')}], 'least'))
qk = min((a for a in AA if a['done']), key=lambda a: a['mins'])
R.append(rec('Quickest completion', [{'race': qk['race'], 'who': NAME[qk['pl']], 'pl': qk['pl'], 'value': dur(qk['mins']), 'detail': '“%s” at %s' % (qk['name'], qk['station'])}], 'most'))
mt = max((a for a in A if not a['cut']), key=lambda a: a['n'])
R.append(rec('Most tries in one attempt', [{'race': mt['race'], 'who': NAME[mt['pl']], 'pl': mt['pl'], 'value': '%d tries' % mt['n'], 'detail': '“%s” at %s (%s), %s' % (mt['name'], mt['station'], '%d expected' % round(mt['lv']['exp']) if mt.get('lv') and mt['lv'].get('exp') else '%d%% a try' % round((mt['p'] or 0) * 100), 'completed' if mt['done'] else 'failed')}], 'least'))
# card unlocks
cu = max(rows, key=lambda x: sum(v for k, v in x[2]['how'].items() if k != 'challenge'))
nc = sum(v for k, v in cu[2]['how'].items() if k != 'challenge')
R.append(rec('Most prefectures unlocked without a challenge', [it(cu[0], cu[1], '%d' % nc, ', '.join('%d %s' % (v, {'card': 'card at a station', 'train card': 'on a train', 'mirror': 'by Magic Mirror'}.get(k, k)) for k, v in cu[2]['how'].items() if k != 'challenge'))], 'most'))
# luck: attempts
def odds(a): return '1 in %s' % (('%.0f' % a['odds']) if a['odds'] >= 10 else ('%.1f' % a['odds']))
def adesc(a):
    if a.get('lv'):                                  # rules 25: the odds change from try to try
        e = a['lv'].get('exp')
        n = '%d %s' % (a['n'], 'try' if a['n'] == 1 else 'tries')
        return ('completed after %s' if a['res']['ok'] else 'gave up after %s' if a.get('quit') else 'failed after %s') % n + (', %d expected' % round(e) if e else '')
    p = round(a['p'] * 100)
    if a['res']['ok']:
        return '%s on try %d at %d%% a try' % ('completed', a['n'], p) if a['n'] > 1 else 'first try at %d%%' % p
    return 'failed %d %s at %d%% a try' % (a['n'], 'try' if a['n'] == 1 else 'tries', p)
L = [a for a in A if a['odds']]
luck = {'lucky': [], 'unlucky': []}
for a in sorted(L, key=lambda a: -a['luck'])[:8]:
    luck['lucky'].append({'race': a['race'], 'who': NAME[a['pl']], 'pl': a['pl'], 'name': a['name'], 'station': a['station'], 'odds': odds(a), 'desc': adesc(a), 'luck': round(a['luck'], 2), 'mins': a['mins']})
for a in sorted(L, key=lambda a: a['luck'])[:8]:
    luck['unlucky'].append({'race': a['race'], 'who': NAME[a['pl']], 'pl': a['pl'], 'name': a['name'], 'station': a['station'], 'odds': odds(a), 'desc': adesc(a), 'luck': round(a['luck'], 2), 'mins': a['mins']})
for pl in ('jeff', 'claude'):
    mine = [a for a in L if a['pl'] == pl]
    luck['best_' + pl] = max(mine, key=lambda a: a['luck'])['name'] if mine else None
racel = [{'race': r['race'], 'jeff': r['teams']['jeff']['luck'], 'claude': r['teams']['claude']['luck'],
          'jt': r['teams']['jeff']['tries'], 'je': r['teams']['jeff']['exp_tries'], 'ct': r['teams']['claude']['tries'], 'ce': r['teams']['claude']['exp_tries']} for r in S]
season = {pl: round(sum(x[pl] for x in racel), 2) for pl in ('jeff', 'claude')}
# challenge table
cc = collections.defaultdict(lambda: {'n': 0, 'ok': 0, 'fail': 0, 'mins': 0, 'jeff': 0, 'claude': 0})
for a in A:
    c = cc[a['name']]; c['n'] += 1; c['ok'] += bool(a['done']); c['fail'] += (not a['done'] and not a['cut']); c['mins'] += a['mins']; c[a['pl']] += 1
chal = sorted(({'name': k, **v} for k, v in cc.items()), key=lambda x: (-x['n'], x['name']))
nem = max(chal, key=lambda x: (x['fail'], x['n']))
# where luck was worst per challenge kind (by name, at least 3 tries-based attempts)
byname = collections.defaultdict(list)
for a in L: byname[a['name']].append(a['luck'])
cl = sorted(((k, sum(v), len(v)) for k, v in byname.items() if len(v) >= 3), key=lambda x: x[1])
chal_luck = {'kind': [{'name': k, 'luck': round(s, 2), 'n': n} for k, s, n in cl[:3]], 'kind_best': [{'name': k, 'luck': round(s, 2), 'n': n} for k, s, n in cl[::-1][:3]]}
# curses
cur = collections.Counter(); byteam = collections.Counter()
for r in S:
    for who, name, n in r['curses']:
        nm = re.sub(r' on [A-Z][a-z]+$', '', name); cur[nm] += n; byteam[who] += n
rev = collections.Counter()
for r in S:
    for who, n in r['reversals'].items(): rev[who] += n
# services
sv = collections.Counter()
for r in S:
    for pl in ('jeff',):
        pass
races = []
for r in S:
    tj, tc = r['teams']['jeff'], r['teams']['claude']
    races.append({'race': r['race'], 'winner': r['winner'], 'created': r['created'], 'rules': r['rules'],
                  'jf': tj['finished'] and ft(tj['finished']), 'cf': tc['finished'] and ft(tc['finished']),
                  'ju': tj['unlocked'], 'cu': tc['unlocked'], 'jc': '%d/%d' % (tj['chal_ok'], tj['chal_n']), 'cc': '%d/%d' % (tc['chal_ok'], tc['chal_n']),
                  'jk': tj['km'], 'ck': tc['km'], 'js': tj['sk_min'], 'cs': tc['sk_min'], 'jl': tj['luck'], 'cl': tc['luck'],
                  'jfin': tj['finished'], 'cfin': tc['finished']})
wl = collections.Counter(r['winner'] for r in S)
out = {'who': WHO, 'season_name': PROFILE.get('season'), 'baseline': PROFILE.get('baseline', True), 'records': R, 'luck': luck, 'racel': racel, 'season': season, 'chal': chal[:12], 'nemesis': nem, 'chal_luck': chal_luck,
       'curses': cur.most_common(), 'curse_team': dict(byteam), 'reversals': dict(rev), 'races': races,
       'wl': {'jeff': wl['jeff'], 'claude': wl['claude'], 'tie': wl['tie']}, 'attempts': len(A),
       'tot': {pl: {'km': sum(r['teams'][pl]['km'] for r in S), 'sk': sum(r['teams'][pl]['sk_min'] for r in S), 'rides': sum(r['teams'][pl]['rides'] for r in S),
                    'ok': sum(r['teams'][pl]['chal_ok'] for r in S), 'n': sum(r['teams'][pl]['chal_n'] for r in S), 'unl': sum(r['teams'][pl]['unlocked'] for r in S)} for pl in ('jeff', 'claude')}}
json.dump(out, open('page_data.json', 'w'), ensure_ascii=False)
for x in R: print(x['title'], '|', '; '.join('%s %s %s (%s)' % (i['race'], i['who'], i['value'], i['detail']) for i in x['items']))
print(json.dumps(luck, ensure_ascii=False)[:1500]); print(racel); print(season, out['wl'], out['tot'])
print(chal[:6]); print('nemesis', nem); print(chal_luck); print(cur.most_common(5), byteam, rev)
