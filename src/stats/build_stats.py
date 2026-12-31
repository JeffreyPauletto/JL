import json, math, collections, re, sys
sys.path.insert(0, '/home/claude/jn/engine')
import glob, os
# every finished race with a result record in db/results (fetched from the race page's DB) and an att_<race>.json
def _created(r):
    d = json.load(open('db/results/%s.json' % r)); d = d.get('data', d) if 'teams' not in d else d
    return (d.get('created') or '', r)
# in order of creation (19 Dec 2026: offline races are named by device, a1, d1 ..., so the number alone no longer orders them)
RACES = sorted((os.path.basename(f)[:-5] for f in glob.glob('db/results/*.json')), key=_created)
RACES = [r for r in RACES if os.path.exists('att_%s.json' % r)]
if len(sys.argv) > 1: RACES = sys.argv[1].split(',')
DAY = 1440
def hm(t): m = t % DAY; return '%02d:%02d' % (m // 60, m % 60)
DOW = ['Wed', 'Thu', 'Fri', 'Sat', 'Sun', 'Mon', 'Tue']
def fmt(t): d = t // DAY; return 'Day %d %s' % (d + 1, hm(t))
# offline app profiles (19 Dec 2026): profile.json in this folder names the player whose season this is
try:
    PROFILE = json.load(open('profile.json'))
except (OSError, ValueError):
    PROFILE = {}
WHO = PROFILE.get('who') or 'Jeff'
NAME = {'jeff': WHO, 'claude': 'Bot'}
out = {'races': [], 'attempts': []}
for r in RACES:
    res = json.load(open('db/results/%s.json' % r)); res = res.get('data', res) if 'teams' not in res else res
    att = json.load(open('att_%s.json' % r))
    actual = {}
    for pl in ('jeff', 'claude'):
        for a in res['teams'][pl]['attempts']:
            actual[(pl, a[2], a[0])] = a
    for x in att:
        a = actual.get((x['pl'], x['cid'], x['t']))
        if a is None:
            continue    # never started (broken step)
        x['race'] = r
        x['end'] = a[1]; x['done'] = a[3]
        x['mins'] = a[1] - a[0]
        rr = x['res']
        lv = x.get('lv')            # rules 25: an attempt that unfolded brings its own odds
        x['cut'] = x['cut'] if lv else rr is not None and (a[1] < rr['end']) and not a[3]
        p = x['p']; ret = x['retry']
        x['n'] = rr['n'] if rr else 0
        # tries really made, and how many of them led nowhere (31 Dec 2026, Jeff's request: failures count even when nothing was
        # completed). An attempt that was cut short before rules 25 was rolled in one go, so its rolled tries go on past the point
        # where it stopped: count those that fitted in before the team turned back
        if x['cut'] and not lv:
            m = re.match(r'(?:wait|new_place) (\d+)$', ret)
            w = int(m.group(1)) if m else 0
            on = x['mins'] - 2 * x['access']
            x['n'] = max(0, min(rr['n'] - (1 if rr['ok'] else 0), (on + w) // (x['att'] + w))) if m and on >= 0 else 0
        x['miss'] = lv['miss'] if lv else max(0, x['n'] - (1 if rr and rr['ok'] and not x['cut'] else 0))
        lucky = unlucky = None
        if lv:
            if lv['lt'] is not None and x['n']:
                if rr['ok'] and lv['lt'] < lv['ut']: lucky = lv['lt']
                elif lv['ut'] < 1: unlucky = lv['ut']
        elif rr and x['cut']:
            if x['n'] and 0 < p < 1:
                unlucky = (1 - p) ** x['n']
        elif rr and ret not in ('garden', 'once_here') and 0 < p < 1:
            n = rr['n']
            single = ret in ('sunset', 'game', 'office', 'once', 'new_station')
            if single or n <= 0:
                if n == 0: pass
                elif rr['ok']: lucky = p
                else: unlucky = 1 - p
            else:
                if rr['ok']:
                    lt = 1 - (1 - p) ** n; ut = (1 - p) ** (n - 1)
                    if lt < ut: lucky = lt
                    elif ut < lt: unlucky = ut
                else:
                    unlucky = (1 - p) ** n
        x['luck'] = (math.log10(1 / lucky) if lucky else (-math.log10(1 / unlucky) if unlucky else 0.0))
        # an attempt cut short has a rarity of its own but stays out of the sums: it can only ever score badly there
        x['luck1'] = x['luck']
        if x['cut']:
            x['luck'] = 0.0
        x['odds'] = (1 / lucky if lucky else (1 / unlucky if unlucky else None))
        x['exp_n'] = lv['exp'] if lv else (1 / p) if (0 < p < 1 and ret not in ('sunset', 'game', 'office', 'once', 'new_station', 'garden', 'once_here')) else None
        out['attempts'].append(x)
    out['races'].append(res)
json.dump(out, open('season_raw.json', 'w'))
A = out['attempts']
print(len(A), 'attempts')
