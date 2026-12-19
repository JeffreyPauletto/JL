import json, math, collections, sys, re
sys.path.insert(0, '/home/claude/jn/engine')
from game import Data
D = Data()
DAY = 1440
raw = json.load(open('season_raw.json'))
RACES = [r['race'] for r in raw['races']]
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
def hav(a, b):
    R = math.pi / 180; la1, la2 = D.st[a]['lat'] * R, D.st[b]['lat'] * R; dl = (D.st[b]['lon'] - D.st[a]['lon']) * R
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin(dl / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))
def daymins(a, b):
    """playing minutes (08:00-20:00) between a and b"""
    tot = 0; d = int(a) // DAY
    while d * DAY <= b:
        lo, hi = d * DAY + 480, d * DAY + 1200
        tot += max(0, min(b, hi) - max(a, lo)); d += 1
    return tot
races = []
per = []          # per race per team rows
for res in raw['races']:
    r = res['race']
    row = {'race': r, 'winner': res['result']['winner'], 'end': res['result']['t'], 'level': res['level'], 'rules': res['rules'],
           'created': res.get('created', '')[:10], 'teams': {}}
    for pl in ('jeff', 'claude'):
        t = res['teams'][pl]
        km = 0; longest = None; services = collections.Counter(); ferries = 0; skride = 0
        stations = set(); daykm = collections.Counter()
        for name, kind, p in t['paths']:
            k = sum(hav(p[i][1], p[i + 1][1]) for i in range(len(p) - 1))
            km += k; daykm[p[0][0] // DAY] += k
            services[name] += 1
            if kind == 'ferry': ferries += 1
            m = p[-1][0] - p[0][0]
            if longest is None or m > longest[0]:
                longest = (m, name, D.sname(p[0][1]), D.sname(p[-1][1]), p[0][0], k)
            for _, s in p: stations.add(s)
        unl = sorted(t['unlocks'], key=lambda u: u[0])
        byday = collections.Counter(u[0] // DAY for u in unl)
        how = collections.Counter(u[2] for u in unl)
        hk = next((u[0] for u in unl if u[1] == 1), None)
        # first arrival in Hokkaido (Jeff, 18 Dec 2026): the earliest timed stop in Hokkaido on any ride
        hk_in = min(((pt[0], pt[1]) for _, _, p in t['paths'] for pt in p if D.pref(pt[1]) == 1), default=None)
        # droughts: playing minutes between unlocks (from the start)
        prev = 480; drought = (0, None, None)
        for u in unl:
            g = daymins(prev, u[0])
            if g > drought[0]: drought = (g, prev, u)
            prev = u[0]
        endt = t['finished'] if t['finished'] is not None else res['result']['t']
        att = [a for a in raw['attempts'] if a['race'] == r and a['pl'] == pl]
        luck = sum(a['luck'] for a in att)
        comp_multi = [a for a in att if a['exp_n'] and a['res'] and a['res']['ok'] and not a['cut']]
        tries = sum(a['n'] for a in comp_multi); exp = sum(a['exp_n'] for a in comp_multi)
        mins_chal = sum(a['mins'] for a in att)
        row['teams'][pl] = {'finished': t['finished'], 'unlocked': len(t['unlocked']), 'chal_n': t['chal_n'], 'chal_ok': t['chal_ok'],
            'rides': t['rides'], 'sk_min': t['sk_min'], 'km': round(km), 'longest': longest, 'services': services.most_common(3),
            'ferries': ferries, 'stations': len(stations), 'best_day': max(byday.items(), key=lambda kv: (kv[1], -kv[0])) if byday else None,
            'how': dict(how), 'hokkaido': hk, 'hk_in': hk_in, 'drought': drought, 'luck': round(luck, 2), 'tries': tries, 'exp_tries': round(exp, 1),
            'chal_mins': mins_chal, 'max_daykm': max(daykm.items(), key=lambda kv: kv[1]) if daykm else None}
    # curses
    cur = collections.Counter(); rev = collections.Counter()
    # names as the race's news has them (a profile's races carry its player's name); counted under WHO / 'Claude bot'
    jn = res['teams']['jeff'].get('name') or 'Jeff'
    who_re = '(%s|Claude bot)' % re.escape(jn)
    out_name = {jn: WHO, 'Claude bot': 'Claude bot'}
    for e in res['news']:
        m = re.match(who_re + r' played (Curse of [^:.]+)', e['text'])
        if m: cur[(out_name[m.group(1)], m.group(2))] += 1
        m = re.match(who_re + r' reversed (Curse of [^ ]+(?: [^ ]+)*?) back', e['text'])
        if m: rev[out_name[m.group(1)]] += 1
    row['curses'] = [[k[0], k[1], v] for k, v in cur.items()]
    row['reversals'] = dict(rev)
    races.append(row)
json.dump({'races': races}, open('season_stats.json', 'w'), default=str)
for row in races:
    print(row['race'], row['winner'], {pl: (row['teams'][pl]['finished'] and ft(row['teams'][pl]['finished']), row['teams'][pl]['unlocked'], row['teams'][pl]['km'], row['teams'][pl]['luck'], row['teams'][pl]['tries'], row['teams'][pl]['exp_tries']) for pl in ('jeff','claude')}, row['curses'][:4], row['reversals'])
