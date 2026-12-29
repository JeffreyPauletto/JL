"""Achievements (19 Dec 2026, Jeff's request): Jeff's achievements across the season, from the same data as the Season
records page (season_raw.json from build_stats.py, season_stats.json from compute.py). Run after compute.py.

Writes achievements.json: every achievement with its tier, rule, the races it was earned in (in season order), the race it
was first earned in, and Jeff's best so far toward it (shown only when the page's spoiler button is pressed).
Only the player earns achievements; the bot's results count only where a rule names them (a win, a margin, Hokkaido first).
"""
import json, re, collections, sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
for p in (os.path.join(os.path.dirname(HERE), 'engine'), '/home/claude/jn/engine'):
    if os.path.isdir(p) and p not in sys.path:
        sys.path.insert(0, p)
from game import Data
D = Data()
DAY = 1440
raw = json.load(open('season_raw.json'))
ST = {r['race']: r for r in json.load(open('season_stats.json'))['races']}
RACES = [x for x in raw['races']]                      # build_stats order: by created
ATT = collections.defaultdict(list)
for a in raw['attempts']:
    if a['pl'] == 'jeff':
        ATT[a['race']].append(a)
REG = collections.defaultdict(set)
for p in D.prefs:
    if p != 47:                                        # Okinawa has no railway
        REG[D.prefs[p]['region']].add(p)
RAIL = set().union(*REG.values())


def hm(t): m = int(t) % DAY; return '%02d:%02d' % (m // 60, m % 60)
def ft(t): return 'Day %d %s' % (int(t) // DAY + 1, hm(t))
def dur(m):
    m = int(round(m)); return '%dh %02dm' % (m // 60, m % 60) if m >= 60 else '%d min' % m


def golden_block(x):
    """Jeff's request of 28 Dec 2026: a Golden Carriage that ended on the bot (reversals followed) and really kept it off a
    train in Hokkaido: the bot stood at one of that train's stations between the curse landing and the train leaving, and did
    not leave on it. Returns (time, station) or None. Records from before the `golden` field (app 1.6) take the cursed train
    to be the one Jeff left that station on next, since the card holds its player there until the train goes."""
    t, c = x['teams']['jeff'], x['teams']['claude']
    who = {t.get('name') or 'Jeff': 'jeff', c.get('name') or 'Claude bot': 'claude'}
    G = 'Curse of the Golden Carriage'
    landed = []                                        # [play time, landing time, victim] per card played
    for n in x['news']:
        for nm, pl in who.items():
            if n['text'] == '%s played %s.' % (nm, G):
                landed.append([n['t'], n['t'], 'claude' if pl == 'jeff' else 'jeff'])
            elif landed and n['text'].startswith('%s reversed %s back onto ' % (nm, G)):
                landed[-1][1:] = [n['t'], 'claude' if pl == 'jeff' else 'jeff']
    rides = [p for _, _, p in c['paths']]
    # where the bot stood: from each arrival to its next departure
    stood = [(a[-1][0], b[0][0], a[-1][1]) for a, b in zip(rides, rides[1:])]
    for i, (t0, t1, on) in enumerate(landed):
        if on != 'claude':
            continue
        if 'golden' in x:
            g = [e for e in x['golden'] if e['on'] == 'claude']
            j = sum(1 for l in landed[:i] if l[2] == 'claude')
            stops = g[j]['stops'] if j < len(g) else []
        else:
            nxt = next((p for _, _, p in t['paths'] if p[0][0] >= t0), None)
            stops = [q for k, q in enumerate(nxt or []) if k == 0 or (k % 2 == 0 and k < len(nxt) - 1)]
        for dep, st in stops:
            if D.pref(st) != 1 or dep < t1:
                continue
            for a, b, s in stood:
                if s == st and a <= dep and b >= t1 and not any(p[0] == [dep, st] and len(p) > 1 and p[-1][1] != st and
                                                                _same(p, stops) for p in rides):
                    return (dep, st)
    return None


def _same(p, stops):
    """Does ride p follow the train whose departures are `stops`?"""
    deps = {(q[0], q[1]) for q in stops}
    mine = [tuple(q) for k, q in enumerate(p) if k == 0 or (k % 2 == 0 and k < len(p) - 1)]
    return all(m in deps for m in mine)


def north(t):
    """The way into Hokkaido (two achievements of 29 Dec 2026): when and how it was unlocked, when and where the player first got
    off a train or ferry there, and when he first got to Wakkanai."""
    u = next((u for u in sorted(t['unlocks'], key=lambda u: u[0]) if u[1] == 1), None)
    ends = [(p[-1][0], p[-1][1]) for _, _, p in t['paths'] if p]
    off = next((e for e in ends if D.pref(e[1]) == 1), None)
    wak = next((e[0] for e in ends if e[1] == D.goal), None)
    return {'t': u[0] if u else None, 'how': u[2] if u else None, 'off': off, 'wak': wak}


def ctx(x):
    """Everything the rules read about Jeff in one race."""
    t, c, s = x['teams']['jeff'], x['teams']['claude'], ST[x['race']]['teams']['jeff']
    un = set(t['unlocked'])
    unl = sorted(t['unlocks'], key=lambda u: u[0])
    jhk = min([u[0] for u in unl if u[1] == 1] or [None], key=lambda v: v if v is not None else 1e18)
    chk = min([u[0] for u in c['unlocks'] if u[1] == 1] or [None], key=lambda v: v if v is not None else 1e18)
    att = ATT[x['race']]
    tcard = [u for u in unl if u[2] == 'train card']
    dbl = [p for _, _, p in t['paths'] if sum(1 for u in tcard if p[0][0] <= u[0] <= p[-1][0]) >= 2]
    jn = t.get('name') or 'Jeff'               # the race's own name for the player (profiles)
    curses = [n for n in x['news'] if re.match(re.escape(jn) + r' played (the )?Curse of', n['text'])]
    byday = collections.Counter(u[0] // DAY for u in unl)
    hk_in = s.get('hk_in')
    return {
        'race': x['race'], 'level': x['level'], 'winner': x['result']['winner'], 'live': int(str(x.get('rules') or '0').rsplit('-', 1)[-1] or 0) >= 25,
        'fin': t['finished'], 'cfin': c['finished'], 'win': x['result']['winner'] == 'jeff', 'tie': x['result']['winner'] == 'tie',
        'n': len(un), 'un': un, 'how': collections.Counter(u[2] for u in unl),
        'jhk': jhk, 'chk': chk, 'fails': sum(1 for a in att if not a['done'] and not a['cut']),
        'first': sum(1 for a in att if a['done'] and (a['lv']['miss'] == 0 if a.get('lv') else a['n'] == 1)),   # rules 25: without a miss
        'odds': max(([a['odds'], a] for a in att if a['done'] and a['odds']), key=lambda v: v[0], default=None),
        'dbl': len(dbl), 'curses': len(curses), 'sk': t['sk_min'], 'ferries': sum(1 for _, k, _ in t['paths'] if k == 'ferry'),
        'bestday': max(byday.items(), key=lambda kv: (kv[1], -kv[0])) if byday else (0, 0),
        'hk_in': hk_in, 'golden': golden_block(x), 'north': north(t),
    }


C = [ctx(x) for x in RACES]


# ---- the achievements. Each per-race rule gives (value, earned, text): value orders "best so far" (higher is better),
# text describes this race's value. Season rules are handled separately below.
def region(g, need_win=False):
    """All of a region's rail prefectures in one race; with need_win only a race Jeff wins counts (Jeff, 19 Dec 2026:
    Shikoku and Kyushu are easy to clear, so they must come with a win)."""
    k = len(REG[g])
    def f(c):
        if need_win and not c['win']:
            return (None, False, '')
        n = len(REG[g] & c['un'])
        return (n, n == k, '%d of %d%s' % (n, k, ' in a win' if need_win else ''))
    return f


def finish_by(day):
    def f(c):
        if c['fin'] is None:
            return (None, False, '')
        d = c['fin'] // DAY + 1
        return (-c['fin'], d <= day, ft(c['fin']))
    return f


def margin_win(c):
    if not c['win'] or c['cfin'] is None:
        return (None, False, '')
    m = c['cfin'] - c['fin']
    return (-m, 0 < m < 60, 'won by ' + dur(m))


LEVEL = {'easy': 'Easy', 'medium': 'Medium', 'hard': 'Hard', 'hard_sk60': 'Hard + Shinkansen 60'}


def win_at(levels):
    return lambda c: (1 if c['win'] and c['level'] in levels else None, c['win'] and c['level'] in levels,
                      'won against ' + LEVEL.get(c['level'], c['level']))


def lean(c):
    if not c['win']:
        return (None, False, '')
    return (-c['n'], c['n'] <= 16, 'won with %d prefectures' % c['n'])


def golden_win(c):
    ok = c['win'] and c['golden'] is not None
    return (1 if ok else None, ok, 'kept the bot off the %s at %s' % (ft(c['golden'][0]), D.sname(c['golden'][1])) if ok else '')


def locked_top(c):
    """Jeff's idea (29 Dec 2026): at Wakkanai with Hokkaido still locked. An Unlock card played there the minute he arrives
    still counts; one played on the way in does not."""
    n = c['north']
    if n['t'] is None or n['wak'] is None:
        return (None, False, '')
    w = n['t'] - n['wak']
    ok = w > 0 or (w == 0 and n['how'] in ('challenge', 'card'))
    return (w, ok, ('stood there for %s before it was unlocked' % dur(w) if w else 'unlocked it on arrival') if ok
            else 'unlocked Hokkaido %s before reaching Wakkanai' % dur(-w))


def keys_in_hand(c):
    """Its opposite: Hokkaido unlocked before he gets off there, by a card played on the way in or a Magic Mirror."""
    n = c['north']
    if n['t'] is None or n['off'] is None:
        return (None, False, '')
    w = n['off'][0] - n['t']
    ok = n['how'] in ('train card', 'mirror') and w >= 0
    return (w if ok else min(w, -1), ok, '%s, then off at %s' % ('Unlock card on the way in' if n['how'] == 'train card' else 'Magic Mirror', D.sname(n['off'][1])) if ok
            else 'unlocked %s after getting off at %s' % (dur(-w), D.sname(n['off'][1])) if w else 'unlocked on getting off at %s' % D.sname(n['off'][1]))


def honest(c):
    other = sum(v for k, v in c['how'].items() if k != 'challenge')
    if not c['win']:
        return (None, False, '')
    return (-other, other == 0, '%d unlocked without a challenge' % other)


def slow(c):
    if not c['win']:
        return (None, False, '')
    return (-c['sk'], c['sk'] == 0, 'won with %s of Shinkansen' % dur(c['sk']) if c['sk'] else 'won with no Shinkansen')


def comeback(c):
    ok = c['win'] and c['chk'] is not None and (c['jhk'] is None or c['chk'] < c['jhk'])
    return (1 if ok else None, ok, 'bot unlocked Hokkaido at %s, Jeff at %s' % (ft(c['chk']), ft(c['jhk'])) if ok else '')


def odds(c):
    if not c['odds']:
        return (None, False, '')
    o, a = c['odds']
    return (o, o >= 25, '1 in %.0f: “%s” at %s' % (o, a['name'], a['station']))


def early_north(c):
    if not c['hk_in']:
        return (None, False, '')
    t, st = c['hk_in']
    return (-t, t // DAY + 1 <= 6, '%s at %s' % (ft(t), D.sname(st)))


A = [
    # id, name, tier, group, rule text, function
    ('finish', 'Wakkanai Bound', 'bronze', 'Racing', 'Reach Wakkanai with Hokkaido unlocked.',
     lambda c: (1 if c['fin'] is not None else None, c['fin'] is not None, ft(c['fin']) if c['fin'] else '')),
    ('win', 'Beat the Bot', 'bronze', 'Racing', 'Win a race outright.',
     lambda c: (1 if c['win'] else None, c['win'], 'won')),
    ('tie', 'Same Train Home', 'silver', 'Racing', 'Share a win: reach Wakkanai on the same train as the bot.',
     lambda c: (1 if c['tie'] else None, c['tie'], 'shared win')),
    ('easy', 'Training Wheels', 'bronze', 'Difficulty', 'Beat the Easy bot.', win_at(('easy',))),
    ('medium', 'Fair Fight', 'bronze', 'Difficulty', 'Beat the Medium bot.', win_at(('medium',))),
    ('hard', 'Giant Slayer', 'silver', 'Difficulty', 'Beat the Hard bot.', win_at(('hard',))),
    ('sk60', 'Handicap Hero', 'gold', 'Difficulty', 'Beat the Hard + Shinkansen 60 bot.', win_at(('hard_sk60',))),
    ('comeback', 'Comeback', 'silver', 'Racing', 'Win a race in which the bot unlocked Hokkaido before you did.', comeback),
    ('nose', 'By a Nose', 'silver', 'Racing', 'Win by less than an hour.', margin_win),
    ('lockedtop', 'So Close', 'silver', 'Racing', 'Reach Wakkanai with Hokkaido still locked.', locked_top),
    ('keys', 'Keys in Hand', 'silver', 'Racing', 'Have Hokkaido unlocked before you get off a train or ferry there.', keys_in_hand),
    ('day7', 'One Week', 'silver', 'Speed', 'Reach Wakkanai on Day 7 or earlier.', finish_by(7)),
    ('day6', 'Six Days', 'gold', 'Speed', 'Reach Wakkanai on Day 6 or earlier.', finish_by(6)),
    ('north6', 'Early North', 'silver', 'Speed', 'Set foot in Hokkaido on Day 6 or earlier.', early_north),
    ('bigday', 'Big Day', 'silver', 'Speed', 'Unlock 6 prefectures in one game day.',
     lambda c: (c['bestday'][1], c['bestday'][1] >= 6, '%d on Day %d' % (c['bestday'][1], c['bestday'][0] + 1))),
    ('shikoku', 'Shikoku Pilgrim', 'silver', 'Regions', 'Win a race in which you unlocked all 4 prefectures of Shikoku.', region('Shikoku', True)),
    ('kyushu', 'Kyushu Sweep', 'gold', 'Regions', 'Win a race in which you unlocked all 7 rail prefectures of Kyushu.', region('Kyushu', True)),
    ('tohoku', 'Tohoku Sweep', 'gold', 'Regions', 'Unlock all 6 prefectures of Tohoku in one race.', region('Tohoku')),
    ('kanto', 'Kanto Sweep', 'gold', 'Regions', 'Unlock all 7 prefectures of Kanto in one race.', region('Kanto')),
    ('collector', 'Collector', 'gold', 'Regions', 'Unlock 24 or more prefectures in one race.',
     lambda c: (c['n'], c['n'] >= 24, '%d prefectures' % c['n'])),
    ('lean', 'Lean Machine', 'silver', 'Regions', 'Win having unlocked 16 prefectures or fewer.', lean),
    ('fifteen', 'Bare Minimum', 'gold', 'Regions', 'Win having unlocked only 15 prefectures, the fewest that reach Wakkanai.',
     lambda c: (-c['n'] if c['win'] else None, c['win'] and c['n'] <= 15, 'won with %d prefectures' % c['n'])),
    ('flawless', 'Flawless', 'gold', 'Challenges', 'Finish a race without failing a single challenge attempt.',
     lambda c: (-c['fails'] if c['fin'] else None, c['fin'] is not None and c['fails'] == 0, '%d failed' % c['fails'])),
    ('first', 'First Try', 'silver', 'Challenges', 'Complete 15 challenges on the first try in one race (12 without a single miss since attempts unfold).',
     lambda c: (c['first'], c['first'] >= (12 if c['live'] else 15), '%d on the first try' % c['first'])),
    ('odds', 'Against All Odds', 'silver', 'Challenges', 'Complete a challenge with a 1-in-25 chance of doing that well.', odds),
    ('honest', 'Honest Work', 'gold', 'Challenges', 'Win with every prefecture unlocked by a challenge (no Unlock cards, no Magic Mirror).', honest),
    ('double', 'Double Ticket', 'silver', 'Cards', 'Play two Unlock cards on the same train.',
     lambda c: (c['dbl'], c['dbl'] >= 1, '%d train%s with two cards' % (c['dbl'], '' if c['dbl'] == 1 else 's'))),
    ('hex', 'Hexmaster', 'silver', 'Cards', 'Play 7 curses in one race.',
     lambda c: (c['curses'], c['curses'] >= 7, '%d curses' % c['curses'])),
    ('golden', 'Left on the Platform', 'gold', 'Cards',
     'Win after your Golden Carriage kept the bot off a train it could have boarded in Hokkaido.', golden_win),
    ('slow', 'Slow Train', 'gold', 'Cards', 'Win without riding a Shinkansen.', slow),
    ('sea', 'Sea Legs', 'bronze', 'Cards', 'Take 3 ferries in one race.',
     lambda c: (c['ferries'], c['ferries'] >= 3, '%d ferr%s' % (c['ferries'], 'y' if c['ferries'] == 1 else 'ies'))),
]
SEASON = [
    ('hattrick', 'Hat Trick', 'silver', 'Season', 'Win 3 races in a row.'),
    ('all46', 'Every Prefecture', 'gold', 'Season', 'Unlock every one of the 46 rail prefectures at least once across the season.'),
]

out = []
for aid, name, tier, group, rule, f in A:
    earned, best = [], None
    for c in C:
        v, ok, txt = f(c)
        if ok:
            earned.append({'race': c['race'], 'text': txt})
        if v is not None and (best is None or v > best[0]):
            best = (v, c['race'], txt)
    out.append({'id': aid, 'name': name, 'tier': tier, 'group': group, 'rule': rule, 'earned': earned,
                'first': earned[0]['race'] if earned else None,
                'best': None if best is None else {'race': best[1], 'text': best[2]}})
# season rules
streak, best_streak, earned = 0, (0, None), []
for c in C:
    streak = streak + 1 if c['win'] else 0
    if streak > best_streak[0]:
        best_streak = (streak, c['race'])
    if streak == 3 or (streak > 3 and streak % 3 == 0):
        earned.append({'race': c['race'], 'text': '%d wins in a row' % streak})
out.append({'id': 'hattrick', 'name': 'Hat Trick', 'tier': 'silver', 'group': 'Season', 'rule': SEASON[0][4], 'earned': earned,
            'first': earned[0]['race'] if earned else None,
            'best': {'race': best_streak[1], 'text': 'longest streak: %d' % best_streak[0]} if best_streak[1] else None})
seen, first46, earned = set(), None, []
for c in C:
    seen |= c['un'] & RAIL
    if first46 is None and seen >= RAIL:
        first46 = c['race']; earned.append({'race': c['race'], 'text': 'all 46'})
missing = sorted(RAIL - seen)
out.append({'id': 'all46', 'name': 'Every Prefecture', 'tier': 'gold', 'group': 'Season', 'rule': SEASON[1][4], 'earned': earned,
            'first': first46, 'best': {'race': C[-1]['race'] if C else None,
                                       'text': '%d of 46; never unlocked: %s' % (len(seen), ', '.join(D.pname(p) for p in missing)) if missing else 'all 46'}})
lv = {'easy', 'medium', 'hard', 'hard_sk60'}; beaten, earned = set(), []
for c in C:
    if c['win'] and c['level'] in lv:
        beaten.add(c['level'])
        if beaten == lv and not earned:
            earned.append({'race': c['race'], 'text': 'every level beaten'})
LN = LEVEL
left = [LN[l] for l in ('easy', 'medium', 'hard', 'hard_sk60') if l not in beaten]
out.append({'id': 'alllevels', 'name': 'Full House', 'tier': 'gold', 'group': 'Difficulty', 'rule': 'Beat the bot at every difficulty: Easy, Medium, Hard and Hard + Shinkansen 60.',
            'earned': earned, 'first': earned[0]['race'] if earned else None,
            'best': {'race': None, 'text': '%d of 4 beaten%s' % (4 - len(left), '; not yet: ' + ', '.join(left) if left else '')}})
races = [{'race': x['race'], 'created': (x.get('created') or '')[:10]} for x in RACES]
try:
    PROFILE = json.load(open('profile.json'))
except (OSError, ValueError):
    PROFILE = {}
json.dump({'who': PROFILE.get('who') or 'Jeff', 'season_name': PROFILE.get('season'), 'achievements': out, 'races': races}, open('achievements.json', 'w'), ensure_ascii=False)
for a in out:
    print('%-17s %-6s %-3d first %-4s best %s' % (a['name'], a['tier'], len(a['earned']), a['first'], a['best'] and a['best']['text']))
