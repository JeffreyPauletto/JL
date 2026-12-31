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


# how rare an attempt was, in words
def odds(a): return '1 in %s' % (('%.0f' % a['odds']) if a['odds'] >= 10 else ('%.1f' % a['odds']))
def adesc(a):
    if a.get('lv'):                                  # rules 25: the odds change from try to try
        e = a['lv'].get('exp')
        n = '%d %s' % (a['n'], 'try' if a['n'] == 1 else 'tries')
        return ('completed after %s' if a['res']['ok'] else 'gave up after %s' if a.get('quit') else 'cut short after %s' if a['cut'] else 'failed after %s') % n + (', %d expected' % round(e) if e else '')
    p = round(a['p'] * 100)
    if a['cut']:
        return 'cut short after %d %s at %d%% a try' % (a['n'], 'try' if a['n'] == 1 else 'tries', p)
    if a['res']['ok']:
        return '%s on try %d at %d%% a try' % ('completed', a['n'], p) if a['n'] > 1 else 'first try at %d%%' % p
    return 'failed %d %s at %d%% a try' % (a['n'], 'try' if a['n'] == 1 else 'tries', p)


def build(S, A):
    """The season's records from its races S and attempts A: [{title, kind, about, items: [{race, who, pl, value, detail}]}].
    Every holder is listed, in race order: equalling a record counts (29 Dec 2026, for the summary after a race)."""
    rows = [(r, pl, r['teams'][pl]) for r in S for pl in ('jeff', 'claude')]
    R = []

    def rec(title, kind, about, items):
        if items:
            R.append({'title': title, 'kind': kind, 'about': about, 'items': items})

    def it(r, pl, value, detail):
        return {'race': r['race'], 'who': NAME[pl], 'pl': pl, 'value': value, 'detail': detail}

    def best(title, kind, about, pick, key, value, detail, of=None):
        """The rows with the highest (pick=max) or lowest (min) key; a row whose key is None does not compete."""
        c = [(key(t), r, pl, t) for r, pl, t in (rows if of is None else of) if key(t) is not None]
        if c:
            m = pick(x[0] for x in c)
            rec(title, kind, about, [it(r, pl, value(t), detail(t)) for k, r, pl, t in c if k == m])

    fin = lambda t: t['finished']
    best('Fastest to Wakkanai', 'most', 'The earliest finish: at Wakkanai with Hokkaido unlocked.', min, fin, lambda t: ft(t['finished']), lambda t: 'the season’s quickest finish')
    best('Slowest finish', 'least', 'The latest finish of a team that made it.', max, fin, lambda t: ft(t['finished']), lambda t: 'still made it')
    mg = []
    for r in S:
        a, b = r['teams']['jeff']['finished'], r['teams']['claude']['finished']
        if a is not None and b is not None and a != b:     # a season of ties only has no margin (new profiles, 19 Dec 2026)
            mg.append((abs(a - b), r, 'jeff' if a < b else 'claude'))
    rec('Biggest winning margin', 'most', 'The longest time between the winner and the other team at Wakkanai.',
        [it(r, w, dur(m), 'ahead at Wakkanai') for m, r, w in mg if m == max(x[0] for x in mg)])
    rec('Did not finish', 'least', 'Teams that had not reached Wakkanai when the race ended.',
        [it(r, pl, 'DNF', '%d prefectures when the race ended' % t['unlocked']) for r, pl, t in rows if t['finished'] is None])
    unl = lambda t: t['unlocked']
    best('Most prefectures in a race', 'most', 'Prefectures unlocked from start to finish, Hokkaido included.', max, unl, lambda t: '%d' % t['unlocked'], lambda t: 'unlocked')
    best('Fewest prefectures in a race', 'least', 'Prefectures unlocked from start to finish, Hokkaido included.', min, unl, lambda t: '%d' % t['unlocked'], lambda t: 'unlocked')
    best('Most prefectures unlocked in one day', 'most', 'By one team between two mornings.', max, lambda t: t['best_day'][1], lambda t: '%d' % t['best_day'][1], lambda t: 'on Day %d' % (t['best_day'][0] + 1))
    best('Earliest into Hokkaido', 'most', 'The first stop in Hokkaido of any train or ferry, unlocked or not.', min, lambda t: t['hk_in'][0] if t.get('hk_in') else None,
         lambda t: ft(t['hk_in'][0]), lambda t: 'arrived at %s' % D.sname(t['hk_in'][1]))
    best('Earliest Hokkaido unlock', 'most', 'The moment Hokkaido was unlocked, by a challenge or a card.', min, lambda t: t['hokkaido'], lambda t: ft(t['hokkaido']), lambda t: 'Hokkaido unlocked')
    best('Longest drought between unlocks', 'least', 'The longest stretch of playing time (08:00–20:00) without unlocking a prefecture.', max, lambda t: t['drought'][0], lambda t: dur(t['drought'][0]),
         lambda t: 'of playing time (08:00–20:00), %s to %s, ended by %s' % (ft(t['drought'][1]), ft(t['drought'][2][0]), D.pname(t['drought'][2][1])))
    # travel
    km = lambda t: t['km']
    kmt = lambda t: '%s km' % format(t['km'], ',')
    best('Most ground covered', 'most', 'Straight lines between the stops of every ride, added up.', max, km, kmt, lambda t: 'straight-line km between stops, summed')
    best('Least ground covered', 'least', 'Straight lines between the stops of every ride, added up.', min, km, kmt, lambda t: 'straight-line km between stops')
    best('Biggest travel day', 'most', 'The most ground covered in one day.', max, lambda t: t['max_daykm'][1], lambda t: '%d km' % t['max_daykm'][1], lambda t: 'on Day %d' % (t['max_daykm'][0] + 1))
    best('Longest single ride', 'most', 'The longest time on one train or ferry without changing.', max, lambda t: t['longest'][0], lambda t: dur(t['longest'][0]),
         lambda t: '%s, %s → %s (%d km)' % (t['longest'][1], t['longest'][2], t['longest'][3], t['longest'][5]))
    sk, skt = (lambda t: t['sk_min']), (lambda t: dur(t['sk_min']) if t['sk_min'] else 'none')
    best('Most Shinkansen', 'most', 'Time spent on bullet trains.', max, sk, skt, lambda t: 'on bullet trains')
    best('Least Shinkansen', 'least', 'Time spent on bullet trains.', min, sk, skt, lambda t: 'on bullet trains')
    rd = lambda t: t['rides']
    best('Most trains boarded', 'most', 'Rides on trains, ferries and link buses, changes included.', max, rd, lambda t: '%d' % t['rides'], lambda t: 'rides')
    best('Fewest trains boarded', 'least', 'Rides on trains, ferries and link buses, changes included.', min, rd, lambda t: '%d' % t['rides'], lambda t: 'rides')
    best('Most stations passed through', 'most', 'Different stations where a train the team was on stopped.', max, lambda t: t['stations'], lambda t: '%d' % t['stations'], lambda t: 'different stations')
    # challenges
    best('Most challenge attempts', 'most', 'Challenges started, completed or not.', max, lambda t: t['chal_n'], lambda t: '%d' % t['chal_n'], lambda t: '%d completed' % t['chal_ok'])
    rate = lambda t: t['chal_ok'] / max(1, t['chal_n'])
    rt, rd_ = (lambda t: '%d%%' % round(100 * rate(t))), (lambda t: '%d of %d' % (t['chal_ok'], t['chal_n']))
    best('Best challenge success rate', 'most', 'Challenges completed out of those started. At the same rate, more challenges win.', max, lambda t: (rate(t), t['chal_n']), rt, rd_)
    best('Worst challenge success rate', 'least', 'Challenges completed out of those started. At the same rate, more challenges count as worse.', min, lambda t: (rate(t), -t['chal_n']), rt, rd_)

    def att(title, kind, about, pick, of, key, value, detail):
        if of:
            m = pick(key(a) for a in of)
            rec(title, kind, about, [{'race': a['race'], 'who': NAME[a['pl']], 'pl': a['pl'], 'value': value(a), 'detail': detail(a)} for a in of if key(a) == m])
    AA = [a for a in A if a['mins'] > 0]
    end = lambda a: 'completed' if a['done'] else 'not completed'
    att('Longest single attempt', 'least', 'The longest time spent on one challenge, getting there and back included.', max, AA, lambda a: a['mins'], lambda a: dur(a['mins']), lambda a: '“%s” at %s, %s' % (a['name'], a['station'], end(a)))
    att('Quickest completion', 'most', 'The shortest time from starting a challenge to being back at the station with it done.', min, [a for a in AA if a['done']], lambda a: a['mins'], lambda a: dur(a['mins']), lambda a: '“%s” at %s' % (a['name'], a['station']))
    att('Most tries in one attempt', 'least', 'Tries at one challenge without leaving, completed or not.', max, [a for a in A if a['n']], lambda a: a['n'], lambda a: '%d tries' % a['n'],
        lambda a: '“%s” at %s (%s), %s' % (a['name'], a['station'], '%d expected' % round(a['lv']['exp']) if a.get('lv') and a['lv'].get('exp') else '%d%% a try' % round((a['p'] or 0) * 100), end(a)))
    # failures that led to nothing: one team at one challenge in one race, over every attempt there, never completed (31 Dec 2026)
    never = collections.defaultdict(list)
    for a in A:
        never[(a['race'], a['pl'], a['cid'])].append(a)
    for v in never.values():
        v.sort(key=lambda a: a['t'])
    NC = [{'race': k[0], 'pl': k[1], 'name': v[0]['name'], 'station': v[-1]['station'], 'miss': sum(a['miss'] for a in v), 'n': sum(a['n'] for a in v),
           'mins': sum(a['mins'] for a in v), 'v': v} for k, v in never.items() if not any(a['done'] for a in v)]
    how_end = lambda a: 'given up' if a.get('quit') else 'cut short' if a['cut'] else 'out of time'
    att('Most misses, never completed', 'least', 'Failed tries at one challenge that the team never completed in that race, over every attempt at it. Where several in a row are needed, a miss is one that breaks the row or keeps it from starting.',
        max, [x for x in NC if x['miss']], lambda x: x['miss'], lambda x: '%d' % x['miss'],
        lambda x: '“%s” at %s%s, %s, %s' % (x['name'], x['station'], ', %d tries' % x['n'] if x['n'] != x['miss'] else '', dur(x['mins']) + ' in all',
                                           '%d attempts' % len(x['v']) if len(x['v']) > 1 else how_end(x['v'][0])))
    # the same challenge again at another station (31 Dec 2026, Jeff's question): the attempts of one team at one challenge in one race
    # belong together, so failing at four stations is as rare as the four failures one after the other
    def stops(v):
        o = list(dict.fromkeys(a['station'] for a in v))
        return ', '.join(o[:-1]) + ' and ' + o[-1] if 1 < len(o) < 8 else o[0] if len(o) == 1 else '%d stations from %s to %s' % (len(o), o[0], o[-1])
    AG = [{'race': k[0], 'pl': k[1], 'name': v[0]['name'], 'v': v, 'done': any(a['done'] for a in v)}
          for k, v in ((k, [a for a in v if a['n'] or a['done']]) for k, v in never.items()) if len(v) > 1]     # one that ended before its first try is no attempt
    att('Most attempts at one challenge', 'least', 'Starting over at the same challenge in one race, at another station or the same one.', max, AG, lambda x: len(x['v']),
        lambda x: '%d attempts' % len(x['v']), lambda x: '“%s” at %s, %s' % (x['name'], stops(x['v']), 'completed on the last' if x['v'][-1]['done'] else 'completed once' if x['done'] else 'never completed'))
    UL = []
    for (r, pl, _), v in never.items():
        f = [a for a in v if a['odds'] and not a['done'] and a['luck1'] < 0]
        if f:
            UL.append({'race': r, 'pl': pl, 'name': f[0]['name'], 'v': f, 'luck1': sum(a['luck1'] for a in f), 'odds': 10 ** -sum(a['luck1'] for a in f) if len(f) > 1 else f[0]['odds']})
    att('Unluckiest failure', 'least', 'How rare it is to fail one challenge that often in a race, over every attempt at it. An attempt that was cut short counts for the tries it had.', max, UL,
        lambda x: round(x['odds'], 3), odds, lambda x: '“%s” at %s, %s' % (x['name'], stops(x['v']), adesc(x['v'][0]) if len(x['v']) == 1 else
                                                                            'failed %d attempts, %d misses' % (len(x['v']), sum(a['miss'] for a in x['v']))))
    # card unlocks
    how = lambda t: {k: v for k, v in t['how'].items() if k != 'challenge'}
    best('Most prefectures unlocked without a challenge', 'most', 'With Unlock cards, at a station or on a train, or through a Magic Mirror.', max, lambda t: sum(how(t).values()) or None, lambda t: '%d' % sum(how(t).values()),
         lambda t: ', '.join('%d %s' % (v, {'card': 'card at a station', 'train card': 'on a train', 'mirror': 'by Magic Mirror'}.get(k, k)) for k, v in how(t).items()))
    return R


# details that only repeat what the record is
PLAIN = {'the season’s quickest finish', 'still made it', 'ahead at Wakkanai', 'unlocked', 'Hokkaido unlocked', 'on bullet trains', 'rides',
         'different stations', 'straight-line km between stops, summed', 'straight-line km between stops'}


def race_records(race, before):
    """The records a race set or equalled, against the races finished before it: [{title, about, kind, pls, value, detail, new,
    prev: [{race, who, pl, value}]}], one entry a record: new ones first, then the player's own, then those fewest hold. prev: who held it (new) or holds it too (equalled)."""
    sub = lambda keep: build([r for r in S if r['race'] in keep], [a for a in A if a['race'] in keep])
    old = {r['title']: r['items'] for r in sub(set(before))}
    out = []
    for r in sub(set(before) | {race}):
        mine = [i for i in r['items'] if i['race'] == race]
        if not mine or r['title'] == 'Did not finish':
            continue
        others = [i for i in r['items'] if i['race'] != race]
        prev = others or old.get(r['title'], [])
        out.append({'title': r['title'], 'about': r['about'], 'kind': r['kind'], 'pls': sorted({i['pl'] for i in mine}, reverse=True),
                    'value': mine[0]['value'], 'detail': '' if mine[0]['detail'] in PLAIN else mine[0]['detail'], 'new': not others,
                    'prev': [{k: i[k] for k in ('race', 'who', 'pl', 'value')} for i in prev]})
    return sorted(out, key=lambda r: (not r['new'], 'jeff' not in r['pls'], 0 if r['new'] else len(r['prev'])))


R = build(S, A)
# luck: attempts
L = [a for a in A if a['odds']]
luck = {'lucky': [], 'unlucky': []}
for a in sorted(L, key=lambda a: -a['luck1'])[:8]:
    luck['lucky'].append({'race': a['race'], 'who': NAME[a['pl']], 'pl': a['pl'], 'name': a['name'], 'station': a['station'], 'odds': odds(a), 'desc': adesc(a), 'luck': round(a['luck1'], 2), 'mins': a['mins']})
for a in sorted(L, key=lambda a: a['luck1'])[:8]:
    luck['unlucky'].append({'race': a['race'], 'who': NAME[a['pl']], 'pl': a['pl'], 'name': a['name'], 'station': a['station'], 'odds': odds(a), 'desc': adesc(a), 'luck': round(a['luck1'], 2), 'mins': a['mins']})
for pl in ('jeff', 'claude'):
    mine = [a for a in L if a['pl'] == pl]
    luck['best_' + pl] = max(mine, key=lambda a: a['luck'])['name'] if mine else None
racel = [{'race': r['race'], 'jeff': r['teams']['jeff']['luck'], 'claude': r['teams']['claude']['luck'],
          'jt': r['teams']['jeff']['tries'], 'je': r['teams']['jeff']['exp_tries'], 'ct': r['teams']['claude']['tries'], 'ce': r['teams']['claude']['exp_tries']} for r in S]
season = {pl: round(sum(x[pl] for x in racel), 2) for pl in ('jeff', 'claude')}
# challenge table
cc = collections.defaultdict(lambda: {'n': 0, 'ok': 0, 'fail': 0, 'mins': 0, 'jeff': 0, 'claude': 0})
for a in A:
    c = cc[a['name']]; c['n'] += 1; c['ok'] += bool(a['done']); c['fail'] += (not a['done'] and (not a['cut'] or a['miss'] > 0)); c['mins'] += a['mins']; c[a['pl']] += 1
chal = sorted(({'name': k, **v} for k, v in cc.items()), key=lambda x: (-x['n'], x['name']))
nem = max(chal, key=lambda x: (x['fail'], x['n']))
# where luck was worst per challenge kind (by name, at least 3 tries-based attempts)
byname = collections.defaultdict(list)
for a in L:
    if not a['cut']:
        byname[a['name']].append(a['luck'])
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
