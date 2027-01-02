"""Japanorama rules engine (rules jn-rules-1).

Both teams start at Nishi-Ōyama at 08:00 on day 0 (20 May 2026) and race to Wakkanai. A team may not leave a
prefecture until it has unlocked it, by completing a challenge from the shared board there or by playing an
Unlock card. Hokkaido must be unlocked to win. Play runs 08:00-20:00; a ride already under way may finish by
22:00 and the overrun comes off the next morning. Shinkansen trains need a Shinkansen card.

Time is absolute minutes from day 0 00:00 (JST). Everything is public except each team's future plan, its cards (rules 2) and
what it is attempting (rules 26).
"""
import bisect
import datetime
import hashlib
import heapq
import hmac
import json
import math
import os
import re

from router import Timetable, seg_ok, ride_ok, DAY, DAY0, is_we

RULES_VERSION = 'jn-rules-28'      # what `ref.py new` starts; each race replays under its own committed version
PLAYERS = ('claude', 'jeff')
NAMES = {'claude': 'Claude bot', 'jeff': 'Jeff'}
LEVELS = ('easy', 'medium', 'hard', 'hard_sk60')   # hard_sk60 (rules 22, 16 Dec 2026): Hard with a Shinkansen 60 card at the start
START, GOAL = 'Nishi-Ōyama', 'Wakkanai'
T_START, T_END, LEEWAY = 480, 1200, 120
HAND_MAX, BOARD_N, VOTES = 5, 5, 3
HOKKAIDO = 1
BOT_FINISH_DAYS = 10      # rule bot_finish: how long the bot plays on after Jeff finishes
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_FILES = ('world_static.json', 'timetable.json', 'challenges.json', 'station_attrs.json', 'prefgraph.json')


def other(pl):
    return 'jeff' if pl == 'claude' else 'claude'


def hm(t):
    m = int(round(t)) % DAY
    return '%02d:%02d' % (m // 60, m % 60)


def day_of(t):
    return int(t // DAY)


def fmt_t(t):
    d = day_of(t)
    date = DAY0 + datetime.timedelta(days=d)
    return 'Day %d (%s %d %s) %s' % (d + 1, date.strftime('%a'), date.day, date.strftime('%b'), hm(t))


def fmt_dur(m):
    m = int(round(m))
    return '%dh %02dm' % (m // 60, m % 60) if m >= 60 else '%d min' % m


def sunset(lat, lon, day):
    """Sunset, minutes after midnight JST (NOAA approximation)."""
    n = (DAY0 + datetime.timedelta(days=day)).timetuple().tm_yday
    g = 2 * math.pi / 365 * (n - 1)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g)
                    - 0.040849 * math.sin(2 * g))
    dec = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
           + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    la = math.radians(lat)
    ha = math.degrees(math.acos(math.cos(math.radians(90.833)) / (math.cos(la) * math.cos(dec)) - math.tan(la) * math.tan(dec)))
    return round(720 - 4 * (lon - ha) - eqt + 540)


class Rand:
    def __init__(self, key):
        self.key = key

    def u(self, tag):
        d = hmac.new(self.key, tag.encode(), hashlib.sha256).digest()
        return int.from_bytes(d[:7], 'big') / float(1 << 56)


class Data:
    """All static game data, loaded once."""

    def __init__(self, root=ROOT):
        dd = os.path.join(root, 'data')
        raw = {f: open(os.path.join(dd, f), 'rb').read() for f in DATA_FILES}
        h = hashlib.sha256()
        for f in DATA_FILES:
            h.update(f.encode() + b'\0' + raw[f] + b'\0')
        self.sha = h.hexdigest()
        self.W = json.loads(raw['world_static.json'])
        self.st = self.W['stations']
        self.prefs = {p['id']: p for p in self.W['prefs']}
        self.tt = Timetable(os.path.join(dd, 'timetable.json'), self.W)
        self.routes = self.tt.routes
        self.chals = {c['id']: c for c in json.loads(raw['challenges.json'])['challenges']}
        self._chal_base = dict(self.chals)
        self._patch_key = None
        self._site_idx = {}
        A = json.loads(raw['station_attrs.json'])
        self.U, self.coastal, self.sk_tph = A['u'], A['coastal'], A['sk_tph']
        self.deck_raw = open(os.path.join(dd, 'powerups.json'), 'rb').read()
        pp = os.path.join(dd, 'chal_patch.json')        # challenge corrections that rules 3 races start with (real dam card sites)
        self.patch_raw = open(pp, 'rb').read() if os.path.exists(pp) else None
        self.patch = json.loads(self.patch_raw) if self.patch_raw else None
        self.patch_sha = hashlib.sha256(self.patch_raw).hexdigest() if self.patch_raw else None
        ap = os.path.join(dd, 'any_chals.json')         # Anywhere challenges (rule any_slot, rules 8): committed by format 3
        self.any_raw = open(ap, 'rb').read() if os.path.exists(ap) else None
        self.any_chals = {c['id']: c for c in json.loads(self.any_raw)['challenges']} if self.any_raw else None
        self.any_sha = hashlib.sha256(self.any_raw).hexdigest() if self.any_raw else None
        dp = os.path.join(dd, 'deck2.json')             # deck rework (rule deck2, rules 11): committed by format 4
        self.deck2_raw = open(dp, 'rb').read() if os.path.exists(dp) else None
        self.deck2 = json.loads(self.deck2_raw) if self.deck2_raw else None
        self.deck2_sha = hashlib.sha256(self.deck2_raw).hexdigest() if self.deck2_raw else None
        self.deck_sha = hashlib.sha256(self.deck_raw).hexdigest()
        d3 = os.path.join(dd, 'deck3.json')             # doubled decks (rule deck3, rules 23): committed by format 5
        self.deck3_raw = open(d3, 'rb').read() if os.path.exists(d3) else None
        self.deck3 = json.loads(self.deck3_raw) if self.deck3_raw else None
        self.deck3_sha = hashlib.sha256(self.deck3_raw).hexdigest() if self.deck3_raw else None
        lp, pl = os.path.join(dd, 'live.json'), os.path.join(dd, 'places.json')     # live attempts (rules 25): committed by format 6
        self.live_raw = open(lp, 'rb').read() if os.path.exists(lp) else None
        self.live_def = json.loads(self.live_raw)['ch'] if self.live_raw else None
        self.live_sha = hashlib.sha256(self.live_raw).hexdigest() if self.live_raw else None
        self.places_raw = open(pl, 'rb').read() if os.path.exists(pl) else None
        self.places = json.loads(self.places_raw) if self.places_raw else {'types': {}, 'at': {}, 'through': {}}
        self.places_sha = hashlib.sha256(self.places_raw).hexdigest() if self.places_raw else None
        self.live = None        # the behaviours of the race in hand (state 'live'); None: attempts are rolled in one go
        self._lvc = {}
        D = json.loads(self.deck_raw)
        self.ctypes = D['types']
        self._ctypes_base = dict(self.ctypes)
        self.deck_cards = D['cards']
        self.by_name = {}
        for i, s in enumerate(self.st):
            self.by_name.setdefault(s['en'], i)
        self.start = self.by_name[START]
        self.goal = self.by_name[GOAL]

    def pref(self, i):
        return self.st[i]['pref']

    def pname(self, p):
        return self.prefs[p]['en']

    def sname(self, i):
        return self.st[i]['en']

    def ctype(self, card):
        return self.ctypes[card.split('#')[0]]

    def cname(self, card):
        return self.ctype(card)['name']


def apply_patch(D, patch, tune=None):
    """Challenge corrections switched on mid-race (state 'chal_patch', logged by `ref.py rules`); None = committed data.
    tune (state 'chal_tune', rule deck2): odds and try lengths laid over the corrected challenges (3-hour cap)."""
    key = (patch.get('_sha') if patch else None, tune.get('_sha') if tune else None)
    if key == (D._patch_key if isinstance(D._patch_key, tuple) else (D._patch_key, None)):
        return
    D.chals = dict(D._chal_base)
    for layer in (patch, tune):
        for cid, ch in (layer or {}).items():
            if not cid.startswith('_') and cid in D.chals:
                D.chals[cid] = dict(D.chals[cid], **ch)
    D._patch_key = key
    D._site_idx = {}


def apply_ptypes(D, types):
    """Rule deck3 (rules 23): the power-up types a race carries in its state ('ptypes_extra') join (or override) the base
    types; a race without them sees only the base types."""
    if getattr(D, '_ptypes_key', None) is types:
        return
    D.ctypes = dict(D._ctypes_base)
    for k, v in (types or {}).items():
        D.ctypes[k] = v
    D._ptypes_key = types


PREF_ENDS = {'a': 'A', 'e': 'E', 'i': 'I', 'o': 'O', 'u': 'U'}


def pref_fits(D, cond, p, opp_unlocked=()):
    """Does prefecture p meet a card condition? Unlock cards' 'cond' and Shinkansen cards' 'frm' (and a reward card's
    'in'): None or 'any'; 'opp' (the other team has unlocked it); 'landlocked'; 'kanto'; 'ends_<letter>' (the name ends
    in that vowel); 'region:<A>|<B>' (rules 23: in one of those regions)."""
    if not cond or cond == 'any':
        return True
    if cond == 'opp':
        return p in opp_unlocked
    if cond == 'landlocked':
        return bool(D.prefs[p]['landlocked'])
    if cond == 'kanto':
        return bool(D.prefs[p].get('kanto'))
    if cond.startswith('ends_'):
        return D.prefs[p]['ends'] == cond[5:]
    if cond.startswith('region:'):
        return D.prefs[p]['region'] in cond[7:].split('|')
    return False


def cond_phrase(cond):
    """'in Tohoku', 'landlocked', ... for refusal messages (new conditions of rules 23)."""
    if cond.startswith('ends_'):
        return 'a prefecture ending in %s' % PREF_ENDS.get(cond[5:], cond[5:].upper())
    if cond.startswith('region:'):
        return 'in %s' % ' or '.join(cond[7:].split('|'))
    return cond


def cond_refusal(D, cond, p, who=''):
    """Why prefecture p does not meet cond (old conditions keep their old wording)."""
    if cond == 'opp':
        return '%s has not unlocked %s' % (who, D.pname(p))
    if cond == 'landlocked':
        return '%s is not landlocked' % D.pname(p)
    if cond == 'kanto':
        return '%s is not in Kanto' % D.pname(p)
    if cond.startswith('ends_'):
        return '%s does not end in %s' % (D.pname(p), PREF_ENDS.get(cond[5:], cond[5:].upper()))
    return '%s is not %s' % (D.pname(p), cond_phrase(cond))


def apply_extra(D, defs):
    """Rule deck2: the extra challenges a race carries in its state ('chal_extra') join the challenge table."""
    ex = D.__dict__.setdefault('_extra_ids', set())
    for cid in [c for c in ex if c in D.chals and (not defs or c not in defs)]:
        del D.chals[cid]
        ex.discard(cid)
    for cid, ch in (defs or {}).items():
        if D.chals.get(cid) is not ch:
            D.chals[cid] = ch
            D._site_idx.pop(cid, None)
        ex.add(cid)


def any_defs(x):
    """The Anywhere challenges as {id: definition}; also accepts data/any_chals.json's own format."""
    if isinstance(x, dict) and isinstance(x.get('challenges'), list):
        return {c['id']: c for c in x['challenges']}
    return x


def apply_any(D, defs):
    """Rule any_slot: the Anywhere challenges a race carries in its state ('any_chals', set at the start or by a logged
    rules switch) join the challenge table; a race without them sees none."""
    defs = any_defs(defs)
    for cid in [c for c, ch in D.chals.items() if ch.get('slot') == 'any' and cid_not_in(c, defs)]:
        del D.chals[cid]
    for cid, ch in (defs or {}).items():
        if D.chals.get(cid) is not ch:
            D.chals[cid] = ch


def cid_not_in(cid, defs):
    return not defs or cid not in defs


def is_any(D, cid):
    return D.chals.get(cid, {}).get('slot') == 'any'


def site_index(D, cid):
    """station -> indices of the challenge's sites there."""
    ix = D._site_idx.get(cid)
    if ix is None:
        ix = {}
        for i, s in enumerate(D.chals[cid]['where']['sites']):
            ix.setdefault(s[3], []).append(i)
        D._site_idx[cid] = ix
    return ix


def generic_ok(D, blk, st):
    """Can a generic (non-site) challenge block be done from station st?"""
    p = D.pref(st)
    if blk.get('prefs') and p not in blk['prefs']:
        return False
    if blk.get('exclude') and p in blk['exclude']:
        return False
    if blk.get('east_of') and D.st[st]['lon'] < blk['east_of']:
        return False
    k = blk['kind']
    if k == 'any':
        return True
    if k == 'urban':
        return D.U[st] >= blk.get('min_u', 5)
    if k == 'rural':
        return D.U[st] <= blk.get('max_u', 2)
    if k == 'coastal':
        return bool(D.coastal[st])
    if k == 'sk':
        return D.sk_tph[st] > 0
    return False


def options_at(D, cid, st):
    """Ways to attempt challenge cid from station st: list of (site index or -1, access, attempt, p, label). In a live race
    (rules 25) a challenge tied to a kind of place offers the real ones near the station, as sites -11, -12, -13."""
    c = D.chals[cid]
    wh = c['where']
    out = []
    lv = D.live.get(cid) if D.live else None
    if lv and lv.get('pl') and wh['kind'] != 'sites':
        for j, (_, mins, nm, kn) in enumerate(places_near(D, lv['pl'], st)[:1 if lv.get('tour') else 3]):
            out.append((-11 - j, mins, lv['att'], lv['h'][1 if kn else 0] if 'h' in lv and lv['k'] == 'visit' else c['p'], nm))
        if out or not lv.get('gen'):
            return out
    if wh['kind'] == 'sites':
        for i in site_index(D, cid).get(st, ()):
            s = wh['sites'][i]
            out.append((i, s[2], c['attempt'], c['p'], s[0]))
        for k, code in (('also', -1), ('also2', -2)):
            if k in wh and generic_ok(D, wh[k], st):
                a = wh[k]
                out.append((code, a.get('access', 0), a.get('attempt', c['attempt']), a.get('p', c['p']), 'nearby'))
    elif wh['kind'] == 'ferry':
        pass
    elif generic_ok(D, wh, st):
        out.append((-1, wh.get('access', 0), c['attempt'], c['p'], 'here'))
    return out


def sites_in_pref(D, cid, p):
    """Stations in prefecture p from which challenge cid can be attempted (sites only; None = generic)."""
    c = D.chals[cid]
    wh = c['where']
    lv = D.live.get(cid) if D.live else None
    if lv and lv.get('pl') and not lv.get('gen'):
        key = ('sip', lv['pl'])
        if key not in D._lvc:
            ix = {}
            for s in (D.places['at'].get(lv['pl']) or {}):
                ix.setdefault(D.pref(int(s)), []).append(int(s))
            D._lvc[key] = {q: sorted(v) for q, v in ix.items()}
        return list(D._lvc[key].get(p, []))
    if wh['kind'] == 'sites':
        key = ('p', cid)
        ix = D._site_idx.get(key)
        if ix is None:
            ix = {}
            for s in wh['sites']:
                ix.setdefault(s[4], set()).add(s[3])
            ix = {q: sorted(v) for q, v in ix.items()}
            D._site_idx[key] = ix
        return list(ix.get(p, []))
    return None


# ---------------------------------------------------------------- live attempts (rules 25, 29 Dec 2026)
# Jeff's request: an attempt unfolds instead of being rolled in one go, and stops when there is something to decide. How a
# challenge behaves is in the race's state ('live': challenge -> parameters, from data/live.json); a challenge not listed
# there is rolled in one go, as before. Kinds:
#   prac    practising: the next try works with chance min(cap, p0 + g x misses), and leaving loses that (g 0: always p0)
#   step    waiting: stages 0..K; a look moves one stage up with chance a, one down with chance b; stage K is success
#   streak  the same, but anything else than a step up falls back to stage 0
#   spots   searching: at each spot the thing is there with chance h (a sign on arrival shifts that) and a try finds it
#           with chance q if it is; moving on takes mv minutes
#   visit   a place that is open with chance h; if it is shut, a note says when it opens again
#   trains  the trains that call here: 'each' is a try with chance p, 'count' needs the n-th, 'kinds' n different ones
# Only + - x / are used on floats here, so a phone and a computer always get the same result.
LV_GAP = 30                                      # minutes a team is left to carry on before it is asked again
LV_GOOD, LV_BAD = (0.35, 0.10), (0.10, 0.35)     # chance of a good / bad sign when it is there, when it is not
LV_WAITS = (43, 66, 88, 111)                     # quarters of the wait before a shut place opens again
LV_NEAR = 1.6                                    # two ways on are close enough to ask about when the slower takes less than this x the quicker


def way_mins(a, b):
    """Minutes between two points (lat, lon in 1/100,000 degree): on foot at 80 m a minute on streets 1.25 x the straight
    line, or 10 minutes plus 2.4 a kilometre by bus or taxi when that is quicker (as for the dam offices)."""
    la = (a[0] + b[0]) / 200000.0 * 0.017453292519943295
    s = la * la
    c = 1 - s / 2 * (1 - s / 12 * (1 - s / 30 * (1 - s / 56 * (1 - s / 90))))
    dx, dy = (a[1] - b[1]) / 100000.0 * 111.32 * c, (a[0] - b[0]) / 100000.0 * 110.95
    km = math.sqrt(dx * dx + dy * dy)
    return max(2, int(min(km * 15.625, 10 + 2.4 * km) + 0.5))


def st_xy(D, st):
    return int(round(D.st[st]['lat'] * 100000)), int(round(D.st[st]['lon'] * 100000))


def places_near(D, pt, st):
    """The real places of type pt around station st: [(index, minutes, name, known)], nearest first (data/places.json)."""
    key = ('pl', pt, st)
    r = D._lvc.get(key)
    if r is None:
        T = D.places['types'].get(pt) or []
        r = [(i, way_mins(st_xy(D, st), T[i][1:3]), T[i][0], bool(T[i][3])) for i in (D.places['at'].get(pt) or {}).get(str(st), ())]
        r.sort(key=lambda x: (x[1], x[0]))
        D._lvc[key] = r
    return r


def lv_int(p, x, k=1):
    """p to the k-th power times x by repeated multiplication."""
    for _ in range(k):
        x *= p
    return x


def lv_ps(z):
    """1 - e^-z, near enough, without the maths library."""
    z = max(0.0, z)
    return 1 - 1 / (1 + z * (1 + z / 2 * (1 + z / 3 * (1 + z / 4 * (1 + z / 5)))))


def lv_p(par, x):
    return min(par['cap'], par['p0'] + par['g'] * x)


def lv_prac_left(par, x, m):
    """Expected minutes from the start of the next try to success, x misses in."""
    c = par['att'] + par['w']
    s, tot = 1.0, 0.0
    while True:
        q = lv_p(par, x)
        p = min(0.95, q * m)
        if q >= par['cap'] or not par['g']:
            return tot + s * c / p - par['w']
        tot += s * c
        s *= 1 - p
        x += 1


def lv_looks(par, m):
    """Expected looks to success from each stage of a step or streak challenge."""
    a, K = min(0.95, par['a'] * m), par['K']
    if par['k'] == 'streak':
        f = [0.0]
        for _ in range(K):
            f.append((f[-1] + 1) / a)
        return [f[K] - f[s] for s in range(K)]
    b = min(par['b'], 1 - a)
    d = []
    for s in range(K):
        d.append((1 + (b * d[-1] if s else 0)) / a)
    return [sum(d[s:]) for s in range(K)]


def lv_belief(par, sg, x, q):
    """Chance that it is at this spot, after the sign seen on arrival and x tries without luck."""
    h = par['h']
    lk = {1: LV_GOOD, -1: LV_BAD}.get(sg) or (1 - LV_GOOD[0] - LV_BAD[0], 1 - LV_GOOD[1] - LV_BAD[1])
    y, n = lv_int(1 - q, h * lk[0], x), (1 - h) * lk[1]
    return y / (y + n)


def lv_stay(par, b, q, V, mv=None, depth=0):
    """Searching: expected minutes from the start of a try at this spot, moving on (mv minutes away) whenever that is quicker."""
    if mv is None:
        mv = par['mv']
    p = b * q
    if depth > 40:
        return par['att'] / max(p, 0.01)
    b2 = b * (1 - q) / max(1e-9, 1 - p)
    return par['att'] + (1 - p) * min(par['w'] + (lv_stay(par, b2, q, V, mv, depth + 1) if b2 * q > 0.004 else 1e9), mv + V)


_LV_V = {}


def lv_fresh_spot(par, m):
    """Searching: expected minutes from arriving at a new spot to success."""
    q, h, V = min(0.95, par['q'] * m), par['h'], 0.0
    key = (q, h, par['att'], par['w'], par['mv'])
    if key not in _LV_V:
        _LV_V[key] = _lv_fresh_spot(par, q, h, V)
    return _LV_V[key]


def _lv_fresh_spot(par, q, h, V):
    w = [(s, h * g + (1 - h) * n) for s, (g, n) in ((1, LV_GOOD), (-1, LV_BAD), (0, (1 - LV_GOOD[0] - LV_BAD[0], 1 - LV_GOOD[1] - LV_BAD[1])))]
    for _ in range(80):
        V2 = sum(pr * min(lv_stay(par, lv_belief(par, s, 0, q), q, V), par['mv'] + V) for s, pr in w)
        if abs(V2 - V) < 0.01:
            return V2
        V = V2
    return V


def lv_visit_left(par, m, near, j, seen, back):
    """Visiting: expected minutes from arriving at place j to being back at the station. near: [(minutes from the station,
    known, [minutes to the others])]; seen: places already found shut."""
    h = min(0.95, par['h'][1 if near[j][1] else 0] * m)
    here = par['att'] + near[j][0]
    on = [near[j][2][k] + lv_visit_left(par, m, near, k, seen + (j,), back) for k in range(len(near)) if k != j and k not in seen] \
        if len(seen) < 3 else []
    if not near[j][2] and par.get('mv'):                 # a place the map does not name: there is always another one
        on = [par['mv'] + (h * here + (1 - h) * (LV_WAITS[1] + here))]
    alt = min(on) if on else 1e9
    return h * here + (1 - h) * sum(min(x + here, alt) for x in LV_WAITS) / len(LV_WAITS)


def lv_tour(D, par, site, st, sp):
    """Searching from one real place to the next ('tour'): (minutes on from spot sp - 1, minutes back to the station, name) of
    spot sp; past the places the map knows, one that has to be found."""
    if par.get('tour') and site <= -11:
        pl, T = places_near(D, par['pl'], st)[:4], D.places['types'][par['pl']]
        if sp < len(pl):
            return way_mins(T[pl[sp - 1][0]][1:3], T[pl[sp][0]][1:3]) if sp else 0, pl[sp][1], pl[sp][2]
        return par['mv'], pl[-1][1], ''
    return par['mv'], None, ''


def lv_near(D, par, site, access, label, st):
    """Where a visit can go: ([(minutes from the station, known, [minutes to the others], key, name)], index of the first)."""
    if site <= -11:
        pl = places_near(D, par['pl'], st)[:4]
        T = D.places['types'][par['pl']]
        return [(m, kn, [0 if i == k else way_mins(T[i][1:3], T[k][1:3]) for k, _, _, _ in pl], '%s:%d' % (par['pl'], i), nm)
                for i, m, nm, kn in pl], -11 - site
    return [(access, site >= 0, [], 's%d' % site if site >= 0 else '', label if site >= 0 else '')], 0


def lv_calls(D, st, what, day):
    """The trains at station st on game day `day` (minutes from day 0), in order: [(time, name, stops here)].
    'sk': Shinkansen, also those running through (data/places.json 'through'); 'all': other trains calling; 'dep': leaving."""
    key = ('tr', st, what, is_we(day))
    r = D._lvc.get(key)
    if r is None:
        r = []
        for rid, i in D.tt.at.get(st, ()):
            R = D.routes[rid]
            if (R['kind'] == 'sk') != (what == 'sk') or R['kind'] in ('ferry', 'bus', 'brt'):
                continue
            if what == 'dep' and i == len(R['stops']) - 1:
                continue
            off = R['arr'][i] if i and what != 'dep' else R['dep'][i]
            r += [(x + off, R['name'], True) for x in D.tt.tr(R, day)]
        if what == 'sk':
            for rid, off in (D.places.get('through') or {}).get(str(st), ()):
                R = D.routes[rid]
                r += [(x + off, R['name'], False) for x in D.tt.tr(R, day)]
        r = sorted(set(r))
        D._lvc[key] = r
    base = day * DAY
    return base, r


def lv_train_iter(D, par, st, t):
    """Trains from time t on, as (time, name, stops here)."""
    base, r = lv_calls(D, st, par['what'], day_of(t))
    i = bisect.bisect_left(r, (t - base,))
    last = None
    for x, nm, sp in r[i:]:
        if par['m'] == 'count' and last is not None and x - last < 3:
            continue                        # two trains crossing: the barriers stay down
        if par.get('stop') and not sp:
            continue                        # it has to stand at the platform
        last = x
        yield base + x, nm, sp


def lv_trains_left(D, par, st, t, m, got=()):
    """(expected minutes from t until the trains have done it, minutes until they can at the earliest), or None if no more
    come today that could."""
    first, tot, s, n = None, 0.0, 1.0, 0
    names = set(got if par['m'] == 'kinds' else ())
    need = par.get('n', 1) - (len(got) if par['m'] != 'each' else 0)
    p = min(0.95, par.get('p', 1) * m)
    tl = t
    for x, nm, _ in lv_train_iter(D, par, st, t):
        if x > day_of(t) * DAY + T_END:
            break
        tl = x
        if par['m'] == 'each':
            if first is None:
                first = x - t
            tot += s * p * (x - t)
            s *= 1 - p
            if s < 0.02:
                break
        else:
            if par['m'] == 'kinds':
                if nm in names:
                    continue
                names.add(nm)
            need -= 1
            if need == 0:
                return float(x - t), x - t
    if par['m'] != 'each' or first is None:
        return None
    return tot + s * (tl - t + 60), first


def lv_total(D, par, cid, o, st, t, m=1):
    """(expected minutes to do challenge cid by option o from station st and be back, minutes needed at the least) when the
    team sets off at t with nothing done yet; None if no train it needs comes any more today."""
    site, access = o[0], o[1]
    k = par['k']
    key = None if k == 'trains' else ('tot', cid, site, access, st, m)     # (an Apprentice challenge is further away)
    r = D._lvc.get(key) if key else None
    if r is None:
        if k == 'prac':
            r = 2 * access + lv_prac_left(par, 0, m), 2 * access + par['att']
        elif k in ('step', 'streak'):
            c, e, s0 = par['att'] + par['w'], lv_looks(par, m), par.get('s0') or [1]
            r = (2 * access + sum(q * e[i] for i, q in enumerate(s0)) * c - par['w'],
                 2 * access + (par['K'] - len(s0) + 1) * c - par['w'])
        elif k == 'spots':
            r = 2 * access + lv_fresh_spot(par, m), 2 * access + par['att']
        elif k == 'visit':
            near, j = lv_near(D, par, site, access, '', st)
            r = access + lv_visit_left(par, m, near, j, (), access), 2 * access + par['att']
        else:
            w = max(1, access)                  # not the train that is just leaving
            x = lv_trains_left(D, par, st, t + w, m)
            r = None if x is None else (w + access + x[0], w + access + x[1])
        if key:
            D._lvc[key] = r
    return r


def rules_ver(rules):
    tail = str(rules).rsplit('-', 1)[-1]
    return int(tail) if tail.isdigit() else 3


class Game:
    def __init__(self, D, R, state):
        self.D, self.R, self.s = D, R, state
        if isinstance(state, dict):
            apply_patch(D, state.get('chal_patch'), state.get('chal_tune'))
            apply_any(D, state.get('any_chals'))
            apply_extra(D, state.get('chal_extra'))
            apply_ptypes(D, state.get('ptypes_extra'))
            if state.get('live') != D.live:
                D.live, D._lvc = state.get('live'), {}
            D.tt.weave = bool(state.get('weave'))     # rule weave: the router and the plan check use the ride-level rule

    # ------------------------------------------------------------------ setup
    @staticmethod
    def initial(D, R, race, level=None, rules='jn-rules-1'):
        s = {'race': race, 'rules': rules, 'level': level, 'phase': 'running', 'now': 0, 'seq': 0,
             'events': [], 'players': {}, 'public': [], 'awaiting': [], 'result': None, 'day': 0,
             'board': [], 'cdeck': [], 'cdone': [], 'pdeck': [], 'pdisc': [], 'nshuf': 0,
             'forbidden': {pl: [] for pl in PLAYERS}, 'effects': [], 'mirror': {}, 'apprentice_on': {},
             'pending': [], 'votes': {}}
        for pl in PLAYERS:
            s['players'][pl] = {
                'at': D.start, 'mode': 'await', 'act': None, 'plan': [], 'orders': None, 'need': 'plan',
                'decision_t': T_START, 'reason': 'The race begins at Nishi-Ōyama', 'tok': 0, 'ready': T_START,
                'unlocked': [], 'done': {}, 'hand': [], 'log': [], 'trail': [[T_START, D.start, None]],
                'pass': None, 'triple': None, 'tried': {}, 'once': [], 'apprentice': [], 'finished': None, 'oseq': 0,
                'debt': 0, 'pick': None, 'respond': None, 'tox_tok': 0, 'opts': None, 'rides': 0, 'chal_n': 0,
                'chal_ok': 0, 'sk_min': 0, 'tick': 0}
        if rules != 'jn-rules-1':
            # rules 3: secret hands, real dam card sites, challenge recycling, shared win on the same train, card-smart bot
            s.update({'hide_hands': True, 'recycle_at': 10, 'tie_shared': True, 'bot2': True})
            tail = rules.rsplit('-', 1)[-1]
            ver = int(tail) if tail.isdigit() else 3
            if ver >= 4:
                s['ride_unlock'] = True      # rules 4 (17 Nov 2026): an Unlock card may be played on a train
            if ver >= 5:
                s['sk_stack'] = True         # rules 5 (18 Nov 2026): minute Shinkansen cards played before boarding add up
            if ver >= 6:
                s['pick_wake'] = True        # rules 6 (18 Nov 2026): a daytime pick before a late start keeps the start
            if ver >= 7:
                s['stuck_draw'] = True       # rules 7 (18 Nov 2026): a team stuck in a prefecture draws a private challenge
            if ver >= 8 and D.any_chals:
                s['any_slot'] = True         # rules 8 (18 Nov 2026): the fifth board slot holds an Anywhere challenge
                s['any_chals'] = D.any_chals
            if ver >= 9 and D.any_chals:
                s['any_fix'] = True          # rules 9 (18 Nov 2026): Reshuffle returns the Anywhere challenge to its own deck
            if ver >= 10:
                s['wait_opp'] = True         # rules 10 (18 Nov 2026): a wait may end early when the opponent unlocks a prefecture
            if D.patch:
                s['chal_patch'] = D.patch
            if ver >= 28:
                s['luck_stack'] = s['luck_in'] = True    # rules 28 (2 Jan 2027, Jeff's request): so do Lucky Charms and Butterfingers
            if ver >= 27:
                s['mult_stack'] = s['mult_in'] = True    # rules 27 (2 Jan 2027, Jeff's report): reward cards played together add up
            if ver >= 26:
                s['hide_att'] = True         # rules 26 (29 Dec 2026, Jeff's request): neither team is told what the other is attempting
            if ver >= 25 and D.live_def:
                s['live'] = D.live_def       # rules 25 (29 Dec 2026, Jeff's request): attempts unfold and stop for a choice
            if ver >= 24:
                s['rev_back'] = True         # rules 24 (28 Dec 2026): a reversed curse may be reversed again, as in the show
                s['golden_wait'] = True      # rules 24: Golden Carriage also stops a team already waiting to board that train
            if ver >= 21:
                s['bot_stagegoal'] = True    # rules 21 (30 Nov 2026): the bot waits for tomorrow's first train to Wakkanai instead of riding back
            if ver >= 20:
                s['bot_finish'] = True       # rules 20 (27 Nov 2026): when Jeff wins, the bot plays on to Wakkanai
            if ver >= 19:
                s['bot_chain'] = True        # rules 19 (27 Nov 2026): the bot also plans rides that play two Unlock cards
                s['bot_nostall'] = True      # rules 19: the bot's one-night look-ahead no longer waits at its station day after day
                s['bot_skmids'] = True       # rules 19: the bot's Shinkansen map counts a leg only once the prefectures it crosses are unlocked
            if ver >= 18:
                s['ride_unlock_multi'] = True   # rules 18 (26 Nov 2026): several Unlock cards may ride on one train
                s['ride_late_cards'] = True     # rules 18: a card carried on a train may be played after 20:00 (the ride ends by 22:00)
            if ver >= 17:
                s['start_doable'] = True     # rules 17 (26 Nov 2026): every challenge on the opening board can be done in the start prefecture
            if ver >= 12:
                s['weave'] = True
            if ver >= 13:
                s['clingy_leave'] = True     # rules 13 (18 Nov 2026): the Clingy Lover lets go once the other team's ride leaves            # rules 12 (18 Nov 2026): a ride may weave across a border into its one locked prefecture
            if ver >= 14:
                s['bot_stage'] = True        # rules 14 (19 Nov 2026): the bot looks one night ahead before a late new prefecture
            if ver >= 15:
                s['bot_skmap'] = True        # rules 15 (24 Nov 2026): the bot's route map counts Shinkansen cards, held and to come
                s['bot_vary'] = True         # rules 15: and differs a little from race to race
            if ver >= 11 and D.deck2 and s.get('any_slot'):
                # rules 11 (18 Nov 2026): Anywhere challenges give no cards and average 3 h; no challenge over 3 h; 45 more
                s.update({'deck2': True, 'deck2_in': True, 'chal_extra': D.deck2['extra'], 'chal_tune': D.deck2['tune'],
                          'any_chals': any_defs(D.deck2['any'])})
                if ver >= 23 and D.deck3:
                    # rules 23 (18 Dec 2026, Jeff's request): twice the power-up cards (16 new kinds), twice the challenges
                    # (90 more) and twice the Anywhere challenges (8 more)
                    ex = dict(D.deck2['extra'])
                    ex.update(D.deck3['extra'])
                    an = dict(any_defs(D.deck2['any']))
                    an.update(any_defs(D.deck3['any']))
                    s.update({'deck3': True, 'chal_extra': ex, 'any_chals': an, 'ptypes_extra': D.deck3['types'],
                              'pcards_extra': D.deck3['cards']})
        g = Game(D, R, s)
        s['cdeck'] = sorted([c for c in D.chals if not is_any(D, c)], key=lambda c: R.u('cdeck|' + c))
        s['pdeck'] = sorted(D.deck_cards + list(s.get('pcards_extra') or []), key=lambda c: R.u('pdeck|' + c))
        if s.get('any_slot'):
            s['adeck'] = sorted(s['any_chals'], key=lambda c: R.u('adeck|' + c))
        def start_ok(cid):
            if not s.get('start_doable'):
                return True
            c = D.chals[cid]
            if c.get('needs_card') or c['where']['kind'] == 'ferry':
                return False
            q = D.pref(D.start)
            return any(options_at(D, cid, i) for i in range(len(D.st)) if D.pref(i) == q)

        def draw(key):
            skipped = []
            while s[key] and not start_ok(s[key][0]):
                skipped.append(s[key].pop(0))
            c = s[key].pop(0)
            s[key] += skipped       # drawn-past cards go to the bottom in order
            return c
        for _ in range(BOARD_N - (1 if s.get('any_slot') else 0)):
            s['board'].append(draw('cdeck'))
        if s.get('any_slot'):
            s['board'].append(draw('adeck'))
        if level == 'hard_sk60' and rules_ver(rules) >= 22:
            # rules 22 (16 Dec 2026): the Hard + Shinkansen 60 level starts the bot with a Shinkansen: 60 minutes card, the
            # first one in the shuffled power-up deck
            c = next(c for c in s['pdeck'] if D.ctype(c)['id'] == 'sk60')
            s['pdeck'].remove(c)
            s['players']['claude']['hand'].append(c)
        g.announce(T_START, 'start', 'The race is on. Both teams are at Nishi-Ōyama, the southernmost station in Japan. '
                   'First to Wakkanai with Hokkaido unlocked wins.')
        g.announce(T_START, 'board', 'Board: %s.' % ', '.join(D.chals[c]['name'] for c in s['board']))
        if level == 'hard_sk60' and rules_ver(rules) >= 22:
            g.announce(T_START, 'start', 'Handicap: the bot starts with a Shinkansen: 60 minutes card.')
        g.push(T_END, 1, None, 'night', {'d': 0})
        s['awaiting'] = list(PLAYERS)
        return g

    # ---------------------------------------------------------------- helpers
    def P(self, pl):
        return self.s['players'][pl]

    def push(self, t, pri, pl, kind, data, tok=None):
        self.s['seq'] += 1
        heapq.heappush(self.s['events'], [t, pri, self.s['seq'], pl, kind, data, tok])

    def note(self, pl, t, msg, kind='info'):
        self.P(pl)['log'].append({'t': t, 'k': kind, 'msg': msg})

    def hidden(self):
        """Secret hands (rules jn-rules-2): neither team sees the other's cards, their number, draws or keeps."""
        return bool(self.s.get('hide_hands'))

    def att_hidden(self):
        """Hidden attempts (rules 26, 29 Dec 2026, Jeff's request): while a race runs, neither team is told what the other one is
        attempting, gives up or fails at, nor anything that gives it away. Where a team is and what it completes stay public."""
        return bool(self.s.get('hide_att')) and self.s['phase'] != 'finished'

    def news(self, pl=None, full=False):
        """The announcements as team pl (None: everybody) sees them. With hidden attempts the other team's starts and failures are
        left out, and so is the name of the private challenge it draws when it is stuck; the numbers then run on without gaps."""
        out = [e for e in self.s['public'] if not (self.hidden() and e.get('kind') == 'pick')]
        if full or not self.att_hidden():
            return out
        r = []
        for e in out:
            if e.get('pl') != pl or pl is None:
                if e['kind'] in ('chal_start', 'chal_fail'):
                    continue
                if e['kind'] == 'stuck' and 'cid' in e:
                    e = {k: v for k, v in e.items() if k != 'cid'}
                    e['text'] = re.sub(r' draws ".*" \(\d+ cards?\) as a private challenge', ' draws a private challenge', e['text'])
            r.append(dict(e, n=len(r)))
        return r

    def effects_seen(self, pl=None):
        """The curses in force as team pl (None: everybody) knows them. Butterfingers ends when its victim's next attempt begins,
        which with hidden attempts only the victim knows: for everybody else it stays on the list until that team completes a
        challenge (see complete)."""
        if not self.s.get('hide_att'):
            return self.s['effects']
        open_ = self.att_hidden()
        return [{k: v for k, v in e.items() if k != 'used'} for e in self.s['effects']
                if not (e.get('used') and (e['on'] == pl or not open_))]

    def team_seen(self, pl):
        """Team pl as everybody may see it while attempts are hidden: a team that is not on a train is simply at its station."""
        d = self.team_public(pl)
        if d['where']['mode'] not in ('ride', 'done'):
            d['where'] = {'mode': 'night' if self.night_now(self.s['now']) else 'idle', 'at': d['at']}
        for k in ('once', 'tried', 'debt', 'need', 'awaiting'):
            d.pop(k, None)
        d['stats'] = {k: v for k, v in d['stats'].items() if k != 'chal_n'}
        drawn = {e.get('cid') for e in self.s['public'] if e['kind'] == 'stuck' and e.get('pl') == pl}
        d['apprentice'] = [c for c in d['apprentice'] if c not in drawn]
        return d

    def announce(self, t, kind, text, **kw):
        e = {'n': len(self.s['public']), 't': t, 'kind': kind, 'text': text}
        e.update(kw)
        self.s['public'].append(e)

    def tag(self, pl):
        # state key `names` (offline app profiles, 19 Dec 2026): the player's name for this race, set once at the start by a
        # logged settings switch (`ref.py rules --settings --set names=...`); races without it use NAMES
        return (self.s.get('names') or {}).get(pl) or NAMES[pl]

    def day_bounds(self, t):
        d = day_of(t)
        return d * DAY + T_START, d * DAY + T_END

    def in_play(self, t):
        a, b = self.day_bounds(t)
        return a <= t <= b

    def unlocked(self, pl):
        return set(self.P(pl)['unlocked'])

    def effects(self, kind, on=None):
        return [e for e in self.s['effects'] if e['kind'] == kind and (on is None or e['on'] == on) and not e.get('used')]

    def sk_ban(self, pl):
        return frozenset(e['pref'] for e in self.effects('german', pl))

    def clingy_pref(self, pl, tq=None):
        """The prefecture pl may not leave right now (or, with rule clingy_leave, for a ride departing at tq), if any."""
        P = self.P(pl)
        here = self.D.pref(P['at'])
        for e in self.effects('clingy', pl):
            O = self.P(e['by'])
            if e['pref'] == here and self.D.pref(O['at']) == here and O['finished'] is None:
                if self.s.get('clingy_leave') and tq is not None:
                    lt = self.leaves_at(e['by'], here)
                    if lt is not None and tq >= lt:
                        continue
                return here
        return None

    def leaves_at(self, q, pref):
        """Rule clingy_leave (Jeff's ruling of 18 Nov 2026): when q's current ride leaves prefecture pref: the departure
        from the last stop before the train crosses out of it (a ferry as it sails). None if q is not on such a ride."""
        Q = self.P(q)
        a = Q['act']
        if Q['mode'] != 'ride' or not a:
            return None
        r = self.D.routes[a['r']]
        for i in range(a['b'], a['a']):
            if r['pps'][i] != frozenset([pref]):
                return a['d'] * DAY + self.D.tt.tr(r, a['d'])[a['k']] + r['dep'][i]
        return None

    def banned_trips(self, pl):
        return {tuple(e['trip']) for e in self.effects('golden', pl)}

    # ------------------------------------------------------------- the loop
    def advance(self):
        s = self.s
        steps = 0
        while s['phase'] == 'running':
            steps += 1
            if steps > 200000:
                raise RuntimeError('runaway loop')
            if s['awaiting']:
                ta = min(self.P(pl)['decision_t'] for pl in s['awaiting'])
                ready = [pl for pl in s['awaiting'] if self.P(pl)['orders'] is not None]
                if (not s['events'] or s['events'][0][0] >= ta) and len(ready) == len(s['awaiting']):
                    order = sorted(s['awaiting'], key=lambda pl: self.R.u('tie|%d|%s' % (ta, pl)))
                    s['awaiting'] = []
                    for i, pl in enumerate(order):
                        self._staged = set(order[i + 1:])     # their orders are still to apply: a flush leaves them be
                        self.apply_orders(pl)
                    self._staged = set()
                    self.flush_pending()
                    continue
                if not s['events'] or s['events'][0][0] >= ta:
                    break
            if not s['events']:
                break
            ev = heapq.heappop(s['events'])
            t = ev[0]
            s['now'] = max(s['now'], t)
            _, pri, seq, pl, kind, data, tok = ev
            if pl is not None and tok is not None and tok != self.P(pl)['tok']:
                continue
            if pl is not None and self.P(pl)['finished'] is not None:
                continue
            getattr(self, 'ev_' + kind)(t, pl, data)
            self.flush_pending()
            if self.end_now():
                if s.get('tie_shared'):      # let anything else due at the same minute happen (the other team on the same train)
                    tf = self.P('jeff')['finished']
                    while s['events'] and s['events'][0][0] <= tf:
                        _, pri, seq, pl, kind, data, tok = heapq.heappop(s['events'])
                        if pl is not None and (self.P(pl)['finished'] is not None or (tok is not None and tok != self.P(pl)['tok'])):
                            continue
                        getattr(self, 'ev_' + kind)(tf, pl, data)
                        self.flush_pending()
                s['phase'] = 'finished'

    def end_now(self):
        """The race runs until Jeff finishes (the bot may finish first; Jeff still gets a time). Rule `bot_finish` (rules 20,
        Jeff's request of 27 Nov 2026): when Jeff finishes first, the bot plays on until it reaches Wakkanai too, so every race
        has two finish times; it is given BOT_FINISH_DAYS game days after Jeff's finish, then recorded as not finishing."""
        J, C = self.P('jeff'), self.P('claude')
        if J['finished'] is None:
            return False
        if self.s.get('bot_finish') and C['finished'] is None:
            if self.s['now'] <= J['finished'] + BOT_FINISH_DAYS * DAY:
                return False
            if not self.s.get('bot_gaveup'):
                self.s['bot_gaveup'] = True
                self.announce(self.s['now'], 'finish', '%s did not reach Wakkanai within %d days of %s and stops.' % (
                    self.tag('claude'), BOT_FINISH_DAYS, self.tag('jeff')), pl='claude')
        return True

    # -------------------------------------------------------------- decisions
    def decide(self, pl, t, reason, need='plan', keep_plan=False, opts=None):
        P = self.P(pl)
        if P['finished'] is not None:
            return
        if not keep_plan:
            P['plan'] = []
        P['mode'] = 'await'
        P['act'] = None
        P['need'] = need
        P['opts'] = opts
        P['decision_t'] = t
        P['reason'] = reason
        P['orders'] = None
        P['tok'] += 1
        if pl not in self.s['awaiting']:
            self.s['awaiting'].append(pl)
        if need == 'plan' and self.s.get('stuck_draw'):
            self.stuck_draw(pl, t)

    def after_rules(self, t):
        """Called by the referee (and verify.py) right after a logged rules switch has been applied."""
        if self.s.get('any_slot') and 'adeck' not in self.s:
            self.any_switch(t)
        if self.s.get('any_fix') and self.s.get('any_slot'):
            # repair (j2, 18 Nov 2026): Anywhere challenges a reshuffle put in the main deck go to the bottom of their own deck
            for k in ('cdeck', 'cdone'):
                stray = [c for c in self.s[k] if is_any(self.D, c)]
                if stray:
                    self.s[k] = [c for c in self.s[k] if not is_any(self.D, c)]
                    self.s['adeck'] += stray
        if self.s.get('deck2') and not self.s.get('deck2_in'):
            # rule deck2 switched on mid-race (j2, 18 Nov 2026): the extra challenges are shuffled into the deck
            s = self.s
            seen = set(s['cdeck']) | set(s['cdone']) | set(s['board'])
            new = [c for c in (s.get('chal_extra') or {}) if c not in seen]
            s['cdeck'] = sorted(s['cdeck'] + new, key=lambda c: self.R.u('deck2|' + c))
            s['deck2_in'] = True
        if self.s.get('mult_stack') and not self.s.get('mult_in'):
            self.mult_again()
        if self.s.get('luck_stack') and not self.s.get('luck_in'):
            self.luck_again()
        if self.s.get('rev_back'):
            self.golden_again()
        if self.s.get('hide_att'):
            # hidden attempts switched on mid-race: a stop because the other team was at the same challenge no longer says so
            for pl in PLAYERS:
                P = self.P(pl)
                a = P['act'] or {}
                for w in ((a.get('live') or {}).get('why'), (a.get('next') or {}).get('why'), (P['opts'] or {}).get('why')):
                    if w and w[0] == 'rival':
                        w[:] = ['other', None]
                pk = (a.get('live') or {}).get('pk')
                if pk and pk[1] == 'rival':
                    pk[1:] = ['other', None]
        if self.s.get('stuck_draw'):
            for pl in list(self.s['awaiting']):
                if self.P(pl)['need'] == 'plan':
                    self.stuck_draw(pl, t)

    def any_switch(self, t):
        """Rule any_slot switched on mid-race (j1, 18 Nov 2026, Jeff's choice): the newest regular challenge on the board goes
        to the bottom of the deck (an attempt on it stops), and the fifth slot takes the first Anywhere challenge."""
        s, D = self.s, self.D
        s['any_chals'] = any_defs(s.get('any_chals'))
        apply_any(D, s['any_chals'])
        s['adeck'] = sorted(s['any_chals'], key=lambda c: self.R.u('adeck|' + c))
        reg = [c for c in s['board'] if not is_any(D, c)]
        while len(reg) > BOARD_N - 1:
            c = reg.pop()
            s['board'].remove(c)
            s['cdeck'].append(c)
            self.clear_forbid(c)
            self.announce(t, 'board_out', '"%s" goes back into the deck to make room for the Anywhere slot.' % D.chals[c]['name'], cid=c)
            for q in PLAYERS:
                Q = self.P(q)
                qa = Q['act']
                if Q['mode'] == 'chal' and qa and qa['c'] == c and c not in Q['apprentice']:
                    qa['ok'] = False
                    qa['gone'] = True
                    qa['end'] = t + qa['access']
                    Q['tok'] += 1
                    self.push(qa['end'], 4, q, 'cend', {}, Q['tok'])
        self.refill(t)

    def stuck_draw(self, pl, t):
        """Rule `stuck_draw` (Jeff's choice of 18 Nov 2026): a team that must plan in a locked prefecture where no board
        challenge it may attempt can be done at any station, and that holds no Apprentice challenge, draws from the
        challenge deck until a challenge comes up that can be done in that prefecture. It becomes the team's private
        challenge under the Apprentice rules (only that team; any station in a prefecture it has not unlocked). Challenges
        drawn before it go to the bottom of the deck in order."""
        D, s = self.D, self.s
        P = self.P(pl)
        q = D.pref(P['at'])
        if P['finished'] is not None or q in self.unlocked(pl):
            return
        if any(c not in s['board'] for c in P['apprentice']):
            return
        sts = [i for i in range(len(D.st)) if D.pref(i) == q]

        def doable(cid):
            if cid in P['once'] or (D.chals[cid].get('needs_card') and not P['hand']):
                return False
            return any(options_at(D, cid, i) for i in sts)
        if any(doable(c) for c in s['board'] if c not in s['forbidden'][pl]):
            return
        skipped, got = [], None
        while s['cdeck']:
            c = s['cdeck'].pop(0)
            if doable(c):
                got = c
                break
            skipped.append(c)
        s['cdeck'] += skipped
        if got is None:
            self.announce(t, 'stuck', 'No board challenge can be done in %s, and nothing left in the deck can either: %s '
                          'stays stuck until the board changes.' % (D.pname(q), self.tag(pl)))
            return
        P['apprentice'].append(got)
        self.announce(t, 'stuck', 'No board challenge can be done in %s: %s draws "%s" (%d cards) as a private challenge, '
                      'under the Apprentice rules.' % (D.pname(q), self.tag(pl), D.chals[got]['name'], D.chals[got]['reward']),
                      pl=pl, cid=got)
        self.note(pl, t, 'Stuck in %s: you drew "%s" as your private challenge (Apprentice rules: any station in a '
                         'prefecture you have not unlocked).' % (D.pname(q), D.chals[got]['name']), 'ok')

    def submit(self, pl, orders):
        """Validate and stage orders for an awaiting team. Returns (ok, errors, warnings)."""
        P = self.P(pl)
        if pl not in self.s['awaiting']:
            return False, ['It is not your turn.'], []
        if orders.get('t') is not None and abs(float(orders['t']) - P['decision_t']) > 0.01:
            return False, ['These orders were made for a different decision time.'], []
        need = P['need']
        if need == 'vote':
            v = orders.get('vote')
            n = min(VOTES, len(self.s['board']))
            if not isinstance(v, list) or len(set(v)) != n or any(c not in self.s['board'] for c in v):
                return False, ['Vote for exactly %d different challenges on the board.' % n], []
            P['orders'] = {'vote': list(dict.fromkeys(v))}
            return True, [], []
        if need == 'pick':
            pk = P['pick']
            keep = orders.get('keep') or []
            disc = orders.get('discard') or []
            if not isinstance(keep, list) or len(keep) != min(pk['n'], len(pk['drawn'])) or any(k not in pk['drawn'] for k in keep) \
                    or len(set(keep)) != len(keep):
                return False, ['Keep exactly %d of the drawn cards.' % min(pk['n'], len(pk['drawn']))], []
            if any(d not in P['hand'] and d not in keep for d in disc) or len(set(disc)) != len(disc):
                return False, ['You can only discard cards you hold or just drew.'], []
            if len(P['hand']) + len(keep) - len(disc) > HAND_MAX:
                return False, ['Your hand would hold more than %d cards: discard some.' % HAND_MAX], []
            P['orders'] = {'keep': keep, 'discard': disc}
            return True, [], []
        if need == 'respond':
            r = orders.get('respond')
            if r is not None and r not in (P['opts'] or {}).get('cards', []):
                return False, ['That card cannot be played in response here.'], []
            extra = {}
            if r and self.D.ctype(r)['id'] == 'divine':
                ch = orders.get('choose')
                if ch not in (P['opts'] or {}).get('peek', []):
                    return False, ['Choose one of the next five challenges.'], []
                extra['choose'] = ch
            P['orders'] = dict({'respond': r}, **extra)
            return True, [], []
        if need == 'live':
            w, op = orders.get('live'), P['opts'] or {}
            if w not in ('go', 'move', 'auto', 'stop'):
                return False, ['Choose how the attempt goes on.'], []
            out = {'live': w}
            if w in ('go', 'auto') and not op.get('go') and not (w == 'auto' and op.get('mv')):
                return False, ['There is no time for that before 20:00.'], []
            if w == 'move':
                if not any(m['to'] == orders.get('to', 0) for m in op.get('mv') or []):
                    return False, ['You cannot go there from here in time.'], []
                out['to'] = orders.get('to', 0)
            warns = []
            if w == 'stop' and orders.get('plan') is not None:
                if not isinstance(orders['plan'], list):
                    return False, ['Unreadable plan.'], []
                errs, warns = self.validate(pl, orders['plan'], P['decision_t'] + op.get('bk', 0))
                if errs:
                    return False, errs, warns
                out['plan'] = orders['plan']
            P['orders'] = out
            return True, [], warns
        if orders.get('keep_plan'):
            if not P['plan']:
                return False, ['There is no remaining plan to keep.'], []
            P['orders'] = {'keep_plan': True}
            return True, [], []
        plan = orders.get('plan')
        if not isinstance(plan, list):
            return False, ['No plan given.'], []
        errs, warns = self.validate(pl, plan, P['decision_t'])
        if errs:
            return False, errs, warns
        P['orders'] = {'plan': plan}
        return True, [], warns

    def apply_orders(self, pl):
        P = self.P(pl)
        o = P['orders']
        P['orders'] = None
        t = P['decision_t']
        need = P['need']
        P['need'] = None
        if need == 'vote':
            self.s['votes'][pl] = o['vote']
            P['mode'] = 'night' if P['mode'] == 'await' else P['mode']
            if all(q in self.s['votes'] for q in PLAYERS if self.P(q)['finished'] is None):
                self.tally_votes(t)
            return
        if need == 'pick':
            self.do_pick(pl, t, o)
            return
        if need == 'respond':
            self.do_respond(pl, t, o)
            return
        if need == 'live':
            self.do_live(pl, t, o)
            return
        if not o.get('keep_plan'):
            P['plan'] = [dict(st) for st in o['plan']]
        P['mode'] = 'idle'
        P['tok'] += 1
        self.cont(pl, t)

    def brk(self, pl, t, msg):
        self.note(pl, t, msg, 'break')
        self.decide(pl, t, msg)

    # -------------------------------------------------------------- plan execution
    def cont(self, pl, t):
        P = self.P(pl)
        if P['finished'] is not None:
            return
        if self.night_now(t):
            self.go_night(pl, t)
            return
        while P['plan']:
            st = P['plan'][0]
            op = st.get('op')
            fn = {'ride': self.start_ride, 'chal': self.start_chal, 'play': self.start_play, 'wait': self.start_wait}.get(op)
            if fn is None:
                return self.brk(pl, t, 'Unknown step %r' % op)
            res = fn(pl, st, t)
            if res == 'next':
                P['plan'].pop(0)
                continue
            return
        self.decide(pl, t, 'Plan complete')

    def night_now(self, t):
        a, b = self.day_bounds(t)
        return t >= b or t < a

    def end_pass(self, pl):
        P = self.P(pl)
        if P['pass'] and P['pass'].get('t0') is not None:
            P['pass'] = None

    def new_pass(self, old, card):
        """The Shinkansen pass after playing `card`. Rule `sk_stack` (Jeff's request of 18 Nov 2026): a minute card played
        while the team holds a minute pass it has not started adds its minutes (two 30-minute cards: one 60-minute journey,
        first departure to last arrival). Otherwise the new card replaces the pass, as before."""
        ty = self.D.ctype(card)
        if self.s.get('sk_stack') and old and old.get('t0') is None and ty.get('mins'):
            m0 = old.get('mins', self.D.ctypes[old['type']].get('mins'))
            if m0:
                return {'type': ty['id'], 'card': card, 't0': None, 'mins': m0 + ty['mins'],
                        'cards': list(old.get('cards') or [old['card']]) + [card]}
        return {'type': ty['id'], 'card': card, 't0': None}

    # ---- ride
    def ride_unlock(self, pl, st, at, U, hand=None):
        """An Unlock card carried on a ride (rule `ride_unlock`, Jeff's request of 17 Nov 2026): it is played as the train
        enters the first prefecture on the ride that the team has not unlocked, which then counts as unlocked for the rest
        of the ride. Returns (error or None, prefecture, time it is played)."""
        D = self.D
        card = st.get('unlock')
        if not self.s.get('ride_unlock'):
            return 'In this race an Unlock card can only be played at a station.', None, None
        if card not in (self.P(pl)['hand'] if hand is None else hand):
            return 'You do not hold that Unlock card.', None, None
        ty = D.ctype(card)
        if ty['kind'] != 'unlock':
            return '%s is not an Unlock card.' % ty['name'], None, None
        r = D.routes[int(st['r'])]
        k, d, b, a = int(st['k']), int(st['d']), int(st['b']), int(st['a'])
        if D.pref(at) not in U:
            return 'You have not unlocked %s: play the card here before you board.' % D.pname(D.pref(at)), None, None
        K = t_k = None
        for i in range(b, a):
            new = set(r['pps'][i]) - set(U)
            if new:
                p1 = D.pref(r['stops'][i + 1])
                K = p1 if new == {p1} else min(new - {p1})      # the prefecture entered first on this stretch
                t_k = d * DAY + D.tt.tr(r, d)[k] + r['arr'][i + 1]
                break
        if K is None:
            return 'That ride stays in prefectures you have unlocked, so the card would unlock nothing.', None, None
        cond = ty['cond']
        if not pref_fits(D, cond, K, self.unlocked(other(pl))):
            return '%s, so %s cannot unlock it.' % (cond_refusal(D, cond, K, self.tag(other(pl))), ty['name']), None, None
        lo, hi = self.day_bounds(t_k)
        if t_k > hi and not self.s.get('ride_late_cards'):
            return 'The train reaches %s at %s, after 20:00, when cards can no longer be played.' % (D.pname(K), hm(t_k)), None, None
        return None, K, t_k

    def ride_unlocks(self, pl, st, at, U, hand=None):
        """Every Unlock card carried on a ride, as [(card, prefecture, time played)]. `unlock` is one card, or (rule
        `ride_unlock_multi`, Jeff's request of 26 Nov 2026 in j9) a list of cards played in order, each as the train enters
        the next prefecture on the ride the team has not unlocked; each then counts as unlocked for the rest of the ride,
        which may still end in one more prefecture beyond. Returns (error or None, plays)."""
        card = st.get('unlock')
        if not isinstance(card, list):
            e, K, t_k = self.ride_unlock(pl, st, at, U, hand)
            return e, ([] if e else [(card, K, t_k)])
        D = self.D
        if not self.s.get('ride_unlock_multi'):
            return 'In this race only one Unlock card can be played on a train.', []
        if not card:
            return 'No Unlock card given for that ride.', []
        if not self.s.get('ride_unlock'):
            return 'In this race an Unlock card can only be played at a station.', []
        h = list(self.P(pl)['hand'] if hand is None else hand)
        for c in card:
            if not isinstance(c, str) or c not in h:
                return 'You do not hold that Unlock card.', []
            h.remove(c)
            if D.ctype(c)['kind'] != 'unlock':
                return '%s is not an Unlock card.' % D.ctype(c)['name'], []
        r = D.routes[int(st['r'])]
        k, d, b, a = int(st['k']), int(st['d']), int(st['b']), int(st['a'])
        if D.pref(at) not in U:
            return 'You have not unlocked %s: play the card here before you board.' % D.pname(D.pref(at)), []
        U2 = set(U)
        out = []
        for i in range(b, a):
            while len(out) < len(card):
                new = set(r['pps'][i]) - U2
                if not new:
                    break
                p1 = D.pref(r['stops'][i + 1])
                K = p1 if new == {p1} else min(new - {p1})
                t_k = d * DAY + D.tt.tr(r, d)[k] + r['arr'][i + 1]
                c = card[len(out)]
                ty = D.ctype(c)
                cond = ty['cond']
                if not pref_fits(D, cond, K, self.unlocked(other(pl))):
                    return '%s, so %s cannot unlock it.' % (cond_refusal(D, cond, K, self.tag(other(pl))), ty['name']), []
                if t_k > self.day_bounds(t_k)[1] and not self.s.get('ride_late_cards'):
                    return 'The train reaches %s at %s, after 20:00, when cards can no longer be played.' % (D.pname(K), hm(t_k)), []
                U2.add(K)
                out.append((c, K, t_k))
            if len(out) == len(card):
                break
        if len(out) < len(card):
            return ('That ride enters only %d prefecture%s you have not unlocked, so %s would unlock nothing.' % (
                len(out), '' if len(out) == 1 else 's', D.ctype(card[len(out)])['name'])), []
        return None, out

    def ride_check(self, pl, st, t, at, ready, U, passd, when_check=True, hand=None):
        """Check a ride step. Returns (error or None, dep, arr, pass_after)."""
        D = self.D
        try:
            r = D.routes[int(st['r'])]
            k, d, b, a = int(st['k']), int(st['d']), int(st['b']), int(st['a'])
        except (KeyError, IndexError, ValueError, TypeError):
            return 'Unreadable ride step.', None, None, passd
        if not (0 <= k < len(D.tt.tr(r, d)) and 0 <= b < a < len(r['stops'])):
            return 'That ride does not exist.', None, None, passd
        if r['stops'][b] != at:
            return 'That %s leaves from %s, but you are at %s.' % (r['name'], D.sname(r['stops'][b]), D.sname(at)), None, None, passd
        dep = d * DAY + D.tt.tr(r, d)[k] + r['dep'][b]
        arr = d * DAY + D.tt.tr(r, d)[k] + r['arr'][a]
        if when_check and dep < max(t, ready):
            return 'The %s from %s at %s has already left (or you cannot make it).' % (r['name'], D.sname(at), hm(dep)), dep, arr, passd
        lo, hi = self.day_bounds(dep)
        if dep < lo or dep > hi:
            return 'Trains can only be boarded between 08:00 and 20:00.', dep, arr, passd
        if arr > hi + LEEWAY:
            return 'That ride arrives after 22:00.', dep, arr, passd
        if (int(st['r']), k, d) in self.banned_trips(pl):
            return 'You cannot board that train (Curse of the Golden Carriage).', dep, arr, passd
        ban = self.sk_ban(pl) if r['kind'] == 'sk' else frozenset()
        here = D.pref(at)
        if st.get('unlock') is not None:
            e, plays = self.ride_unlocks(pl, st, at, U, hand)
            if e:
                return e, dep, arr, passd
            U = set(U) | {K for _, K, _ in plays}
        cl = self.clingy_pref(pl, dep) if when_check else None
        if self.s.get('weave') and not ride_ok(D.tt, r, b, a, U, ban):
            if r['kind'] == 'sk' and ban and any(r['pps'][i] & ban for i in range(b, a)):
                return 'Curse of German Engineering: no Shinkansen in %s.' % ', '.join(
                    D.pname(p) for p in sorted(set().union(*(r['pps'][i] & ban for i in range(b, a))))), dep, arr, passd
            lk = sorted(set().union(*(r['pps'][i] for i in range(b, a))) - set(U))
            end = D.pref(r['stops'][a])
            if here not in U and end != here:
                return 'You have not unlocked %s, so a ride from here must end in it.' % D.pname(here), dep, arr, passd
            if len(lk) > 1:
                return ('That ride would pass through more than one prefecture you have not unlocked (%s).' % ', '.join(
                    D.pname(p) for p in lk)), dep, arr, passd
            return ('That ride enters %s, which you have not unlocked, so it must end there.' % D.pname(lk[0]) if lk else
                    'That ride is not allowed.'), dep, arr, passd
        for i in range(b, a):
            if self.s.get('weave'):
                pass
            elif not seg_ok(D.tt, r, i, U, ban):
                if r['kind'] == 'sk' and ban and (r['pps'][i] & ban):
                    return 'Curse of German Engineering: no Shinkansen in %s.' % ', '.join(
                        D.pname(p) for p in sorted(r['pps'][i] & ban)), dep, arr, passd
                return ('That ride would leave or pass through a prefecture you have not unlocked (%s).' % ', '.join(
                    D.pname(p) for p in sorted(r['pps'][i] - U - {D.pref(r['stops'][i + 1])}) or
                    [D.pname(here)])), dep, arr, passd
            if cl is not None and r['pps'][i] != frozenset([cl]):
                return 'Curse of the Clingy Lover: you cannot leave %s while %s is there.' % (
                    D.pname(cl), self.tag(other(pl))), dep, arr, passd
        if r['kind'] == 'sk':
            if not passd:
                return 'Boarding a Shinkansen needs a Shinkansen card played first.', dep, arr, passd
            pa = dict(passd)
            ct = D.ctypes[pa['type']]
            if pa.get('t0') is None:
                frm = ct.get('frm')
                if frm == 'opp' and here not in self.unlocked(other(pl)):
                    return 'This pass needs you to board in a prefecture %s has unlocked.' % self.tag(other(pl)), dep, arr, passd
                if frm == 'landlocked' and not D.prefs[here]['landlocked']:
                    return 'This pass needs you to board in a landlocked prefecture.', dep, arr, passd
                if frm == 'ends_i' and D.prefs[here]['ends'] != 'i':
                    return 'This pass needs you to board in a prefecture ending in I.', dep, arr, passd
                if frm and frm not in ('opp', 'landlocked', 'ends_i') and not pref_fits(D, frm, here, self.unlocked(other(pl))):
                    return 'This pass needs you to board %s.' % cond_phrase(frm), dep, arr, passd
                pa['t0'] = dep
            mins = pa.get('mins', ct.get('mins'))
            if mins and arr - pa['t0'] > mins:
                return 'That would use the Shinkansen for %s; your %s %d minutes.' % (
                    fmt_dur(arr - pa['t0']), 'cards allow' if 'mins' in pa else 'card allows', mins), dep, arr, passd
            return None, dep, arr, pa
        return None, dep, arr, None

    def start_ride(self, pl, st, t):
        P = self.P(pl)
        err, dep, arr, pa = self.ride_check(pl, st, t, P['at'], P['ready'], self.unlocked(pl), P['pass'])
        if err:
            return self.brk(pl, t, err)
        if day_of(dep) > day_of(t):
            P['mode'] = 'idle'           # tomorrow's train: wait for the night, carry on in the morning
            P['act'] = {'op': 'tomorrow'}
            return 'started'
        r = self.D.routes[int(st['r'])]
        unl = None
        unls = []
        if st.get('unlock') is not None:
            _, plays = self.ride_unlocks(pl, st, P['at'], self.unlocked(pl))
            for c, K, t_k in plays:
                P['hand'].remove(c)
                self.s['pdisc'].append(c)
                unls.append({'card': c, 'pref': K, 't': t_k})
                self.note(pl, t, '%s rides with you: it unlocks %s when the train gets there (%s).' % (
                    self.D.ctype(c)['name'], self.D.pname(K), hm(t_k)), 'card')
            unl = unls[0] if unls else None
        if r['kind'] != 'sk':
            self.end_pass(pl)
        else:
            P['pass'] = pa
        P['mode'] = 'ride'
        P['act'] = {'op': 'ride', 'r': int(st['r']), 'k': int(st['k']), 'd': int(st['d']), 'b': int(st['b']),
                    'a': int(st['a']), 'dep': dep, 'arr': arr, 'from': P['at'], 'to': r['stops'][int(st['a'])]}
        if unl:
            P['act']['unlock'] = unl
            if isinstance(st.get('unlock'), list):
                P['act']['unlocks'] = unls
        P['tok'] += 1
        for u in unls:
            self.push(u['t'], 3, pl, 'unl', {'pref': u['pref'], 'card': u['card']}, P['tok'])
        self.push(arr, 5, pl, 'arr', {}, P['tok'])
        self.tox_stop(pl)
        return 'started'

    def ev_unl(self, t, pl, data):
        """An Unlock card carried on a ride, played as the train enters the prefecture."""
        P = self.P(pl)
        D = self.D
        K = data['pref']
        ty = D.ctype(data['card'])
        if K in self.unlocked(pl):      # unlocked meanwhile (Magic Mirror): the card goes back to the hand if it can
            if data['card'] in self.s['pdisc'] and len(P['hand']) < HAND_MAX:
                self.s['pdisc'].remove(data['card'])
                P['hand'].append(data['card'])
                self.note(pl, t, '%s was already unlocked, so you keep %s.' % (D.pname(K), ty['name']), 'card')
            else:
                self.note(pl, t, '%s was already unlocked; %s is not returned (%s).' % (
                    D.pname(K), ty['name'], 'your hand is full' if data['card'] in self.s['pdisc'] else
                    'it was shuffled back into the power-up deck'), 'card')
            return
        if self.hidden():
            self.announce(t, 'card', '%s unlocked %s with an Unlock card, on the train.' % (self.tag(pl), D.pname(K)), pl=pl)
        else:
            self.announce(t, 'card', '%s played %s on the train and unlocked %s.' % (self.tag(pl), ty['name'], D.pname(K)), pl=pl)
        self.note(pl, t, 'Unlocked %s with a card, on the train.' % D.pname(K), 'ok')
        self.unlock(pl, t, K, None, 'unlock card')

    def ev_arr(self, t, pl, data):
        P = self.P(pl)
        a = P['act']
        r = self.D.routes[a['r']]
        P['at'] = a['to']
        P['ready'] = t + self.D.tt.xfer[a['to']]
        P['rides'] += 1
        if r['kind'] == 'sk':
            P['sk_min'] += a['arr'] - a['dep']
        P['trail'].append([t, a['to'], [a['r'], a['k'], a['d'], a['b'], a['a']]])
        P['plan'].pop(0) if P['plan'] and P['plan'][0].get('op') == 'ride' else None
        P['act'] = None
        P['mode'] = 'idle'
        p_new = self.D.pref(a['to'])
        if p_new != self.D.pref(a['from']):
            self.note(pl, t, 'Arrived in %s at %s.' % (self.D.pname(p_new), self.D.sname(a['to'])))
        # boat challenge: arriving by ferry into a locked prefecture
        if r['kind'] == 'ferry' and 'boat' in self.s['board'] and p_new not in self.unlocked(pl) \
                and 'boat' not in self.s['forbidden'][pl] and a['arr'] - a['dep'] >= 60:
            self.complete(pl, t, 'boat', p_new)
        if t > self.day_bounds(t)[1]:
            P['debt'] = int(math.ceil(t - self.day_bounds(t)[1]))
        self.tox_start(pl, t)
        if self.check_finish(pl, t):
            return
        if self.settle(pl, t):
            return
        self.cont(pl, t)

    def settle(self, pl, t):
        """Turn queued picks/responses into decisions now; True if pl must now decide."""
        self.flush_pending()
        return pl in self.s['awaiting'] or self.P(pl)['finished'] is not None

    # ---- waiting
    def start_wait(self, pl, st, t):
        P = self.P(pl)
        try:
            until = int(st['until'])
        except (KeyError, ValueError, TypeError):
            return self.brk(pl, t, 'Unreadable wait step.')
        q = st.get('opp')
        if q is not None:
            # flag wait_opp: wait until the opponent unlocks prefecture q, or until `until`, whichever is first
            if not self.s.get('wait_opp'):
                return self.brk(pl, t, 'Waiting for the opponent is not available in this race.')
            try:
                q = int(q)
            except (ValueError, TypeError):
                return self.brk(pl, t, 'Unreadable wait step.')
            if q in self.unlocked(other(pl)):
                return 'next'
        if until <= t:
            return 'next'
        self.end_pass(pl)
        P['mode'] = 'wait'
        P['act'] = {'op': 'wait', 'until': until}
        if q is not None:
            P['act']['opp'] = q
        P['tok'] += 1
        self.push(until, 6, pl, 'wend', {}, P['tok'])
        return 'started'

    def ev_wend(self, t, pl, data):
        P = self.P(pl)
        P['plan'].pop(0) if P['plan'] and P['plan'][0].get('op') == 'wait' else None
        P['act'] = None
        P['mode'] = 'idle'
        if self.settle(pl, t):
            return
        self.cont(pl, t)

    # ---- night and morning
    def ev_night(self, t, pl, data):
        for q in PLAYERS:
            P = self.P(q)
            if P['finished'] is not None:
                continue
            if P['mode'] in ('ride', 'chal'):
                continue          # finishes the ride (or sunset), sleeps on arrival
            if P['mode'] == 'await':
                continue          # deciding; orders apply to tomorrow
            if P['mode'] == 'wait':
                P['tok'] += 1     # a wait ends at 20:00; it resumes in the morning if it reaches into tomorrow
                if P['mode'] == 'wait' and P['plan'] and P['plan'][0].get('op') == 'wait':
                    if P['plan'][0]['until'] <= self.day_bounds(t)[1] + 1:
                        P['plan'].pop(0)
                P['act'] = None
            self.go_night(q, t)
        self.announce(t, 'night', 'Day %d is over. Play resumes at 08:00.' % (day_of(t) + 1))
        self.push((data['d'] + 1) * DAY + T_START, 0, None, 'morning', {'d': data['d'] + 1})

    def go_night(self, pl, t):
        P = self.P(pl)
        P['mode'] = 'night'
        P['act'] = None
        self.tox_stop(pl)
        self.end_pass(pl)

    def ev_morning(self, t, pl, data):
        s = self.s
        s['day'] = data['d']
        s['votes'] = {}
        self.push(data['d'] * DAY + T_END, 1, None, 'night', {'d': data['d']})
        live = [q for q in PLAYERS if self.P(q)['finished'] is None]
        if len(s['board']) and data['d'] >= 1:
            for q in live:
                self.decide(q, t, 'Morning vote: choose %d challenges to remove' % min(VOTES, len(s['board'])), 'vote', keep_plan=True)
        else:
            self.wake_all(t)

    def tally_votes(self, t):
        s = self.s
        vs = [set(s['votes'].get(q, [])) for q in PLAYERS if self.P(q)['finished'] is None]
        both = set.intersection(*vs) if vs else set()
        txt = '; '.join('%s voted %s' % (self.tag(q), ', '.join(self.D.chals[c]['name'] for c in s['votes'][q]))
                        for q in PLAYERS if q in s['votes'])
        if both:
            gone = sorted(both, key=lambda c: s['board'].index(c))
            for c in gone:
                i = s['board'].index(c)
                s['board'].pop(i)
                (s['adeck'] if is_any(self.D, c) else s['cdeck']).append(c)
                self.clear_forbid(c)
            self.announce(t, 'vote', 'Morning vote. %s. Removed: %s.' % (txt, ', '.join(self.D.chals[c]['name'] for c in gone)))
            self.refill(t)
        else:
            self.announce(t, 'vote', 'Morning vote. %s. Nothing removed.' % txt)
        s['votes'] = {}
        self.wake_all(t)

    def wake_all(self, t):
        for q in PLAYERS:
            P = self.P(q)
            if P['finished'] is not None:
                continue
            wt = t + P['debt'] + self.late_extra(q)
            P['debt'] = 0
            if self.late_extra(q):
                self.s['effects'] = [e for e in self.s['effects'] if not (e['kind'] == 'late' and e['on'] == q)]
                self.note(q, t, 'Curse of the Late Start: your day starts an hour late.', 'curse')
            P['ready'] = max(P['ready'], wt)
            P['tok'] += 1
            self.push(wt, 2, q, 'wake', {}, P['tok'])

    def ev_wake(self, t, pl, data):
        P = self.P(pl)
        self.tox_start(pl, t)
        if P['plan']:
            P['mode'] = 'idle'
            self.cont(pl, t)
        else:
            self.decide(pl, t, 'Day %d begins' % (day_of(t) + 1))

    # ---- challenges
    def can_attempt(self, pl, cid, t):
        P = self.P(pl)
        D = self.D
        here = D.pref(P['at'])
        if cid not in self.s['board'] and cid not in P['apprentice']:
            return 'That challenge is not on the board.'
        if cid in self.s['forbidden'][pl] and cid not in P['apprentice']:
            return 'You may not attempt that challenge (it was blocked as it entered the board).'
        if here in self.unlocked(pl):
            return 'You have already unlocked %s; teams do one challenge per prefecture.' % D.pname(here)
        if cid in P['once']:
            return 'Your team has already used its one attempt at that challenge.'
        c = D.chals[cid]
        if c['retry'] == 'new_station' and P['at'] in P['tried'].get(cid, []):
            return 'You already tried that challenge from this station: retry from a different station.'
        if c.get('needs_card') and not P['hand']:
            return 'You need a card in your hand to eat.'
        return None

    def start_chal(self, pl, st, t):
        P = self.P(pl)
        D = self.D
        cid = st.get('c')
        err = self.can_attempt(pl, cid, t) if cid in D.chals else 'Unknown challenge.'
        if err:
            return self.brk(pl, t, err)
        c = D.chals[cid]
        opts = options_at(D, cid, P['at'])
        if cid in P['apprentice'] and cid not in self.s['board']:
            opts = [(-1, 30, max(10, c['attempt']), c['p'], 'apprentice')]
        site = st.get('site', -1)
        o = next((x for x in opts if x[0] == site), None)
        if o is None:
            return self.brk(pl, t, '%s cannot be done from %s.' % (c['name'], D.sname(P['at'])))
        lo, hi = self.day_bounds(t)
        if t < lo or t >= hi:
            return self.brk(pl, t, 'Challenges can only be attempted between 08:00 and 20:00.')
        until = min(int(st.get('until') or hi), hi)
        if c['retry'] == 'sunset':
            until = hi + LEEWAY
        self.end_pass(pl)
        mult = self.chance_mult(pl)
        L = None
        if self.lv_par(cid):
            L = self.lv_start(pl, cid, o, t, st, mult)
            what, t_end, L2 = self.lv_run(pl, cid, L, P['at'])
            res = None if what == 'fail' and len(L2['ev']) == len(L['ev']) else (what == 'ok', t_end, L2['n'], {})
        else:
            if mult != 1:
                o = (o[0], o[1], o[2], round(min(0.95, o[3] * mult), 4), o[4])
            res = self.sim_chal(pl, cid, o, t, until, st)
        if res is None:
            return self.brk(pl, t, 'Not enough time left today for %s from here.' % c['name'])
        ok, t_end, n, detail = res
        if mult != 1 or self.s.get('luck_stack') and (self.P(pl).get('lucky') or self.effects('butter', pl)):
            self.use_chance(pl, t, c['name'], mult)
        P['mode'] = 'chal'
        P['act'] = {'op': 'chal', 'c': cid, 'site': site, 'start': t, 'end': t_end, 'ok': ok, 'n': n, 'label': o[4],
                    'detail': detail, 'pref': D.pref(P['at']), 'access': o[1]}
        P['chal_n'] += 1
        if c.get('needs_card'):
            P['act']['eat'] = st.get('eat') if st.get('eat') in P['hand'] else P['hand'][0]
        if L:
            P['act']['live'] = L
            self.lv_leg(pl, (what, t_end, L2))
        else:
            P['tok'] += 1
            if self.s.get('live'):
                P['act']['p'] = o[3]
                if ok:                       # rules 25: done when it is done, not once the team is back at the station
                    P['act']['end'] = t_end = t_end - o[1]
            self.push(t_end, 4, pl, 'cend', {}, P['tok'])
        self.announce(t, 'chal_start', '%s starts "%s" at %s (%s).' % (
            self.tag(pl), c['name'], D.sname(P['at']), o[4] if o[4] not in ('here', 'nearby') else D.pname(D.pref(P['at']))),
            pl=pl, cid=cid)
        if self.s.get('live') and cid in self.s['board'] and not self.s.get('hide_att'):
            oa = self.lv_going(other(pl))
            if oa and oa['c'] == cid and cid not in self.P(other(pl))['apprentice']:
                self.lv_poke(other(pl), t, 'rival', cid)      # both teams are at it now: the other one may think again
        return 'started'

    def chance_mult(self, pl):
        """Rules 23: Lucky Charm (x1.5) and Curse of Butterfingers (x0.5) on the team's next attempt."""
        m = 1
        if self.s.get('luck_stack'):
            # rules 28: every one in force counts. Each Lucky Charm adds half the usual chance (1.5x, 2x, 2.5x); each
            # Butterfingers makes it once more as hard (a half, a third, a quarter), so an attempt is never hopeless
            lucky, butter = len(self.P(pl).get('luckies') or []), len(self.effects('butter', pl))
            return round((1 + 0.5 * lucky) / (1 + butter), 4) if lucky or butter else 1
        if self.P(pl).get('lucky'):
            m *= 1.5
        if self.effects('butter', pl):
            m *= 0.5
        return m

    def use_chance(self, pl, t, name, mult):
        P = self.P(pl)
        bits = []
        lucky, butter = (len(P.get('luckies') or []), len(self.effects('butter', pl))) if self.s.get('luck_stack') else (1, 1)
        if P.get('lucky'):
            P['lucky'] = None
            if self.s.get('luck_stack'):
                P['luckies'] = []
            bits.append('Lucky Charm' if lucky < 2 else '%d Lucky Charms' % lucky)
        if self.effects('butter', pl):
            if self.s.get('hide_att'):
                for e in self.effects('butter', pl):      # the other team is not told that it is used up (effects_seen)
                    e['used'] = True
            else:
                self.s['effects'] = [e for e in self.s['effects'] if not (e['kind'] == 'butter' and e['on'] == pl)]
            bits.append('Curse of Butterfingers' if butter < 2 else '%d Curses of Butterfingers' % butter)
        self.note(pl, t, '%s: each try at "%s" has %s the usual chance.' % (' and '.join(bits), name, self.times_txt(mult)), 'card')

    def times_txt(self, mult):
        return {1: 'just', 1.5: 'one and a half times', 2: 'twice', 2.5: 'two and a half times', 0.5: 'half', 0.75: 'three quarters of',
                0.3333: 'a third of', 0.6667: 'two thirds of', 0.25: 'a quarter of'}.get(mult, '%g x' % mult)

    def late_extra(self, pl):
        """Rules 23: minutes a Curse of the Late Start adds to the team's next morning."""
        return 60 * len(self.effects('late', pl))

    # ---- live attempts (rules 25, 29 Dec 2026, Jeff's request)
    def lv_par(self, cid, site=-1):
        """How challenge cid behaves in a live race; None: it is rolled in one go. A named site or a second kind of place
        ('alt') can have numbers of its own."""
        par = (self.s.get('live') or {}).get(cid)
        if par and par.get('alt'):
            par = dict(par, **par['alt'].get('site' if site >= 0 else str(site), {}))
        return par

    def lv_start(self, pl, cid, o, t, st, mult, at=None):
        """The state of a live attempt as the team sets off for the spot."""
        P, D, R = self.P(pl), self.D, self.R
        at = P['at'] if at is None else at
        par, hi = self.lv_par(cid, o[0]), self.day_bounds(t)[1]
        k, acc, rec = par['k'], o[1], None
        if k == 'spots':                        # the spot it had got to, if it has searched here before today
            rec = (P.get('srch') or {}).get('%s|%d|%d' % (cid, at, day_of(t)))
            if rec and rec[0]:
                acc = lv_tour(D, par, o[0], at, rec[0])[1] or acc
        auto = bool(st.get('auto'))
        until = min(int(st.get('until') or hi), hi)
        L = {'t0': t, 't': t, 'tt': t + acc, 'bk': acc, 'n': 0, 'x': 0, 'm': mult, 'auto': auto, 'until': until if auto else hi,
             'ask0': t + acc, 'gap': LV_GAP, 'ev': [[t, 'go', acc]], 'site': o[0], 'acc': o[1], 'lb': o[4]}
        if not auto and until < hi:
            L['chk'] = until                    # the team wants to be asked in time to be back by then
        if k == 'step':
            u, s = R.u('lv|%s|%s|%d|%d|s0' % (pl, cid, t, at)), 0
            for s, q in enumerate(par.get('s0') or [1]):
                if u < q:
                    break
                u -= q
            L['st'] = s
            L['ev'].append([L['tt'], 'at', s])
        elif k == 'streak':
            L['st'] = 0
            L['ev'].append([L['tt'], 'at', 0])
        elif k == 'spots':
            L['sp'], L['x'] = rec[:2] if rec else (0, 0)
            if L['x']:
                L['x0'] = L['x']                # misses here from before
            self.lv_arrive(cid, par, L, at)
            if rec:
                L.pop('new', None)              # it knows how it looks here
        elif k == 'visit':
            L['pl'], L['T'], L['seen'] = lv_near(D, par, o[0], o[1], o[4], at)[1], None, {}
            for key, T in (P.get('shut') or {}).items():
                c, pk, d = key.split('|')
                if c == cid and int(d) == day_of(t):
                    L['seen'][pk] = T
        elif k == 'trains':
            L['got'], L['tt'] = [], t + max(1, acc)
        return L

    def lv_fits(self, pl, cid, o, at, t):
        """Is there time for anything at all to happen in an attempt set off on now?"""
        L = self.lv_start(pl, cid, o, t, {'auto': True}, 1, at)
        L.pop('new', None)
        return self.lv_act(pl, cid, self.lv_par(cid, o[0]), L, at) is not None

    def lv_arrive(self, cid, par, L, at):
        """Searching: what a new spot looks like at first sight."""
        day = day_of(L['t0'])
        key = '%s|%d|%d|%d' % (cid, at, day, L['sp'])
        g, b = (LV_GOOD[0], LV_BAD[0]) if self.R.u('sp|' + key) < par['h'] else (LV_GOOD[1], LV_BAD[1])
        u = self.R.u('sg|' + key)
        L['sg'] = 1 if u < g else -1 if u > 1 - b else 0
        L['ev'].append([L['tt'], 'at', L['sp'], L['sg']])
        if L['sg'] < 0 and not L['x']:
            L['new'] = True

    def lv_act(self, pl, cid, par, L, at):
        """The next thing that happens. Returns 'ok' when the challenge is done, a word for anything else, or None when there
        is no time left for it."""
        k, m, tag = par['k'], L['m'], 'lv|%s|%s|%d|%d' % (pl, cid, L['t0'], at)
        if k == 'visit':
            return self.lv_visit(cid, par, L, at)
        if k == 'trains':
            for x, nm, sp in lv_train_iter(self.D, par, at, L['tt']):
                if x + L['bk'] > L['until']:
                    return None
                if par['m'] == 'kinds' and nm in L['got']:
                    continue
                L['n'] += 1
                L['t'], L['tt'] = x, x + 1
                if par['m'] == 'each':
                    p = min(0.95, par['p'] * m)
                    hit = self.R.u('%s|%d' % (tag, L['n'])) < p
                    L['ev'].append([x, 'tr', nm, int(sp), int(hit), round(p, 4)])
                    return 'ok' if hit else 'miss'
                L['got'].append(nm)
                L['ev'].append([x, 'tr', nm, int(sp), 1])
                return 'ok' if len(L['got']) >= par['n'] else 'up'
            return None
        e = L['tt'] + par['att']
        if e + L['bk'] > L['until']:
            return None
        L['n'] += 1
        L['t'], L['tt'] = e, e + par['w']
        u = self.R.u('%s|%d' % (tag, L['n']))
        if k == 'prac':
            p = min(0.95, lv_p(par, L['x']) * m)
            L['ev'].append([e, 'o' if u < p else 'x', round(p, 4)])
            if u < p:
                return 'ok'
            L['x'] += 1
            return 'miss'
        if k in ('step', 'streak'):
            a, s = min(0.95, par['a'] * m), L['st']
            if u < a:
                L['st'] = s + 1
                L['ev'].append([e, 'o' if s + 1 == par['K'] else 's', s + 1])
                return 'ok' if s + 1 == par['K'] else 'up'
            if s and (k == 'streak' or u < a + min(par['b'], 1 - a)):
                L['st'] = 0 if k == 'streak' else s - 1
                L['ev'].append([e, 's', L['st']])
                return 'down'
            L['ev'].append([e, 'x', s])
            return 'miss'
        q = min(0.95, par['q'] * m)
        p = lv_belief(par, L['sg'], L['x'], q) * q
        there = self.R.u('sp|%s|%d|%d|%d' % (cid, at, day_of(L['t0']), L['sp'])) < par['h']
        L['ev'].append([e, 'o' if there and u < q else 'x', round(p, 4)])
        if there and u < q:
            return 'ok'
        L['x'] += 1
        return 'miss'

    def lv_visit(self, cid, par, L, at):
        """Visiting: the place is open, or shut with a note saying when it opens again."""
        near, _ = lv_near(self.D, par, L['site'], L['acc'], L['lb'], at)
        t, pk = L['tt'], near[L['pl']][3] or 'u%d@%d' % (L.get('u', 0), at)
        p = min(0.95, par['h'][1 if near[L['pl']][1] else 0] * L['m'])
        if t + L['bk'] > L['until']:
            return None
        if L['T'] is None:
            key, T = '%s|%s|%d' % (cid, pk, day_of(L['t0'])), L['seen'].get(pk)
            if t < T if T is not None else self.R.u('pv|' + key) >= p:
                if T is None:
                    T = t + 30 + int(self.R.u('pw|' + key) * 90)
                    T += -T % 5
                known = pk in L['seen']
                L['seen'][pk] = L['T'] = T
                L['t'] = t
                L['n'] += 1
                L['ev'].append([t, 'shut', T, None if known else round(p, 4)])
                return 'shut'
        else:
            t, p = max(t, L['T']), 1
        e = t + par['att']
        if e + L['bk'] > L['until']:
            return None
        L['n'] += 1
        L['t'] = L['tt'] = e
        L['ev'].append([e, 'o', round(p, 4)])
        return 'ok'

    def lv_move(self, cid, par, L, at, to=None):
        """Searching or visiting: go on to the next spot or place."""
        t, nm = L['t'], ''
        if par['k'] == 'spots':
            L['sp'] += 1
            L['x'] = 0
            L.pop('cold', None)
            mins, back, nm = lv_tour(self.D, par, L['site'], at, L['sp'])
            L['bk'] = L['bk'] if back is None else back
        else:
            near, _ = lv_near(self.D, par, L['site'], L['acc'], L['lb'], at)
            if near[L['pl']][2]:
                mins, nm = near[L['pl']][2][to], near[to][4]
                L['pl'], L['bk'] = to, near[to][0]
            else:
                mins = par['mv']
                L['u'] = L.get('u', 0) + 1
            L['T'] = None
        L['tt'] = t + mins
        L['ev'].append([t, 'mv', mins, nm])
        if par['k'] == 'spots':
            self.lv_arrive(cid, par, L, at)

    def lv_ways(self, cid, par, L, at):
        """What the team can do from where it stands: (carry on, [move on ...]), each {'end': when the next try would be over,
        'left': expected minutes until it is done and the team is back at the station, 'p': chance of that try}, or None."""
        t, tt, m, k, bk = L['t'], L['tt'], L['m'], par['k'], L['bk']
        go, mv = None, []
        if k == 'prac':
            go = {'end': tt + par['att'], 'left': tt - t + lv_prac_left(par, L['x'], m) + bk, 'p': min(0.95, lv_p(par, L['x']) * m)}
        elif k in ('step', 'streak'):
            e, c = lv_looks(par, m), par['att'] + par['w']
            go = {'end': tt + par['att'], 'left': tt - t + e[L['st']] * c - par['w'] + bk, 'p': min(0.95, par['a'] * m)}
        elif k == 'spots':
            q, V = min(0.95, par['q'] * m), lv_fresh_spot(par, m)
            b = lv_belief(par, L['sg'], L['x'], q)
            w, back, nm = lv_tour(self.D, par, L['site'], at, L['sp'] + 1)
            go = {'end': tt + par['att'], 'left': tt - t + lv_stay(par, b, q, V, w) + bk, 'p': b * q}
            mv = [{'to': 0, 'mins': w, 'name': nm, 'end': t + w + par['att'], 'left': w + V + (bk if back is None else back), 'p': par['h'] * q,
                   'back': bk if back is None else back}]
        elif k == 'visit':
            near, _ = lv_near(self.D, par, L['site'], L['acc'], L['lb'], at)
            j = L['pl']
            h = [min(0.95, par['h'][1 if x[1] else 0] * m) for x in near]
            if L['T'] is not None:
                e = max(t, L['T']) + par['att']
                go = {'end': e, 'left': e - t + bk, 'p': 1}
            if near[j][2]:
                shut = tuple(i for i, x in enumerate(near) if i == j or t < L['seen'].get(x[3], 0))
                for i, x in enumerate(near):
                    if i in shut:
                        continue
                    w = near[j][2][i]
                    kn = x[3] in L['seen']                   # shut earlier, open by now
                    mv.append({'to': i, 'mins': w, 'name': x[4], 'end': t + w + par['att'], 'p': 1 if kn else h[i], 'back': x[0],
                               'left': w + (par['att'] + x[0] if kn else lv_visit_left(par, m, near, i, shut, bk))})
            elif par.get('mv'):
                here = par['att'] + bk
                mv.append({'to': 0, 'mins': par['mv'], 'name': '', 'end': t + par['mv'] + par['att'], 'p': h[0],
                           'left': par['mv'] + h[0] * here + (1 - h[0]) * (LV_WAITS[1] + here)})
        else:
            r = lv_trains_left(self.D, par, at, tt, m, L['got'])
            x = next(lv_train_iter(self.D, par, at, tt), None)
            if x is not None:
                go = {'end': x[0], 'left': tt - t + (r[0] if r else 720) + bk, 'p': min(0.95, par.get('p', 1) * m), 'name': x[1]}
        if go and go['end'] + bk > L['until']:
            go = None
        return go, [x for x in mv if x['end'] + x.get('back', bk) <= L['until']]

    def lv_why(self, pl, cid, par, L, at, r):
        """Is there something to decide now? (reason, detail), or None to carry on. The team is asked when something has
        happened elsewhere, when staying and moving on are close, and now and then when it has another good way out."""
        if L['auto']:
            return None
        t, k, pk = L['t'], par['k'], L.get('pk')
        go, mv = self.lv_ways(cid, par, L, at)
        if not go and not mv:
            return None
        if pk and t >= pk[0]:
            L.pop('pk')
            return pk[1:]
        if L.get('chk') is not None and max(L['tt'], t) + par.get('att', 1) + L['bk'] > L['chk']:
            L.pop('chk')
            return ['check', None]
        b = min((x['left'] for x in mv), default=None)
        if r == 'shut':
            if go and mv and max(go['left'], b) < LV_NEAR * min(go['left'], b) or self.lv_other(pl, cid, L, at, min(x['left'] for x in [go] + mv if x)):
                return ['shut', None]
        elif r == 'sign':
            if go and mv and max(go['left'], b) < LV_NEAR * min(go['left'], b):
                return ['sign', None]
        elif k == 'spots' and not L.get('cold') and go and mv and b < go['left'] < LV_NEAR * b:
            L['cold'] = True
            return ['cold', None]
        if k == 'step' and r == 'down' and not L['st'] and t - L['ask0'] >= LV_GAP / 2:
            return ['back', None]
        if t - L['ask0'] >= 3 * LV_GAP:
            return ['time', None]
        if t - L['ask0'] >= L['gap'] and t >= L.get('look', 0):
            if self.lv_other(pl, cid, L, at, min(x['left'] for x in [go] + mv if x)):
                return ['time', None]
            L['look'] = t + LV_GAP
        if k == 'trains' and go and go['end'] - t > LV_GAP and go['end'] - L['ask0'] > LV_GAP:
            return ['wait', None]
        return None

    def lv_other(self, pl, cid, L, at, left):
        """Has the team another good way out of here: an Unlock card it could play, or another challenge it could do at this
        station in not much more time than it still expects to need?"""
        P, D, t = self.P(pl), self.D, L['t'] + L['bk']
        hi = self.day_bounds(t)[1]
        if any(D.ctype(c)['kind'] == 'unlock' and self.play_check(pl, {'op': 'play', 'card': c}, t) is None for c in P['hand']):
            return True
        for c in self.s['board']:
            if c == cid or self.can_attempt(pl, c, t):
                continue
            for o in options_at(D, c, at):
                if not self.chal_time_check(c, o, at, t, hi, pl):
                    e = self.chal_mins(pl, c, o, at, t)
                    if e is not None and L['bk'] + e < 1.3 * left:
                        return True
        return False

    def lv_run(self, pl, cid, L, at, cut=None):
        """Play the attempt on from state L. Returns (what, time, new state): 'ok' with the time it is done, 'fail' with the
        time the team is back at the station, 'ask' with the time it stops for a choice, or (given `cut`) 'cut': the state at
        that time."""
        L, par = json.loads(json.dumps(L)), self.lv_par(cid, L['site'])
        while True:
            was = json.loads(json.dumps(L)) if cut is not None else None
            r = None
            if L.pop('new', None):              # a new spot that does not look promising
                if cut is not None and L['tt'] > cut:
                    return 'cut', cut, was
                L['t'], r = L['tt'], 'sign'
            else:
                r = self.lv_act(pl, cid, par, L, at)
                if cut is not None and (r is None or L['t'] > cut):
                    return 'cut', cut, was
                if r == 'ok':
                    return 'ok', L['t'], L
                if r is None:
                    return 'fail', L['t'] + (L['bk'] if L['t'] > L['t0'] else 0), L
            why = self.lv_why(pl, cid, par, L, at, r)
            if why:
                L['why'] = why
                return 'ask', L['t'], L
            if par['k'] in ('spots', 'visit') and not L.get('cold'):      # no question about it: take the quicker way on
                go, mv = self.lv_ways(cid, par, L, at)
                b = min(mv, key=lambda x: x['left']) if mv else None
                if b and (go is None or b['left'] < go['left']):
                    self.lv_move(cid, par, L, at, b['to'])
                elif go is None:
                    return 'fail', L['t'] + L['bk'], L

    def lv_leg(self, pl, leg=None):
        """Work out how the attempt goes on from here, up to its end or its next stop, and put that on the calendar."""
        P = self.P(pl)
        a = P['act']
        what, te, a['next'] = leg or self.lv_run(pl, a['c'], a['live'], P['at'])
        a['ok'], a['end'], a['n'] = what == 'ok', te, a['next']['n']
        P['tok'] += 1
        self.push(te, 4, pl, 'lask' if what == 'ask' else 'cend', {}, P['tok'])

    def lv_keep(self, pl, a):
        """What the team has found out here stays known for the day: spots searched, places found shut."""
        P, L = self.P(pl), a['live']
        d = day_of(L['t0'])
        if 'sp' in L:
            P.setdefault('srch', {})['%s|%d|%d' % (a['c'], P['at'], d)] = [L['sp'], L['x'], L['sg']]
        for pk, T in (L.get('seen') or {}).items():
            P.setdefault('shut', {})['%s|%s|%d' % (a['c'], pk, d)] = T

    def ev_lask(self, t, pl, data):
        """A live attempt stops: something has come up that the team can decide about."""
        P = self.P(pl)
        a = P['act']
        a['live'] = a.pop('next')
        self.lv_keep(pl, a)
        P['need'], P['decision_t'], P['orders'] = 'live', t, None
        P['reason'] = '"%s": carry on?' % self.D.chals[a['c']]['name']
        P['opts'] = self.lv_opts(pl, t)
        if pl not in self.s['awaiting']:
            self.s['awaiting'].append(pl)

    def lv_opts(self, pl, t):
        """What a stop puts in front of the team: why it stopped, the ways on, and other challenges it could do from here."""
        P, D = self.P(pl), self.D
        a = P['act']
        L, cid, at = a['live'], a['c'], P['at']
        par = self.lv_par(cid, L['site'])
        go, mv = self.lv_ways(cid, par, L, at)

        def tidy(x):
            return dict(x, left=int(x['left'] + 0.5), p=round(x['p'], 4))
        ways = ([('go', go['left'])] if go else []) + [('move', x['left']) for x in mv]
        o = {'kind': 'live', 'c': cid, 'why': L.get('why') or ['time', None], 'k': par['k'], 'n': L['n'], 'bk': L['bk'],
             'go': tidy(go) if go else None, 'mv': [tidy(x) for x in sorted(mv, key=lambda x: (x['left'], x['to']))],
             'best': min(ways, key=lambda x: x[1])[0] if ways else 'stop', 'alts': []}
        hi = self.day_bounds(t)[1]
        for c2 in list(self.s['board']) + [x for x in P['apprentice'] if x not in self.s['board']]:
            if c2 == cid or self.can_attempt(pl, c2, t):
                continue
            opts = options_at(D, c2, at) if c2 in self.s['board'] else [(-1, 30, max(10, D.chals[c2]['attempt']), D.chals[c2]['p'], 'apprentice')]
            best = None
            for x in opts:
                if self.chal_time_check(c2, x, at, t + L['bk'], hi, pl):
                    continue
                e = self.chal_mins(pl, c2, x, at, t + L['bk'])
                if e is not None and (best is None or e < best[0]):
                    best = (e, x)
            if best:
                o['alts'].append({'c': c2, 'site': best[1][0], 'mins': int(L['bk'] + best[0] + 0.5), 'acc': best[1][1],
                                  'reward': D.chals[c2]['reward'], 'lb': best[1][4]})
        o['alts'].sort(key=lambda x: (x['mins'], x['c']))
        return o

    def lv_est(self, pl, cid, o, at, t):
        """lv_total with what team pl has found out at this station today: the spot it searched, the places it found shut."""
        P, par, d = self.P(pl), self.lv_par(cid, o[0]), day_of(t)
        r = lv_total(self.D, par, cid, o, at, t)
        if r is None or par['k'] not in ('spots', 'visit'):
            return r
        if par['k'] == 'spots':
            rec = (P.get('srch') or {}).get('%s|%d|%d' % (cid, at, d))
            if not rec:
                return r
            q, V = min(0.95, par['q']), lv_fresh_spot(par, 1)
            w, acc = lv_tour(self.D, par, o[0], at, rec[0] + 1)[0], (lv_tour(self.D, par, o[0], at, rec[0])[1] if rec[0] else None) or o[1]
            return 2 * acc + min(lv_stay(par, lv_belief(par, rec[2], rec[1], q), q, V, w), w + V), 2 * acc + par['att']
        if not P.get('shut'):
            return r
        near, j = lv_near(self.D, par, o[0], o[1], o[4], at)
        T = P['shut'].get('%s|%s|%d' % (cid, near[j][3] or 'u0@%d' % at, d))
        if T is None:
            return r
        w = max(t + o[1], T) - t + par['att'] + near[j][0]
        return float(w), w

    def chal_mins(self, pl, cid, o, at, t):
        """Expected minutes for challenge cid by option o from station `at`, setting off at t, until back at the station."""
        D, c = self.D, self.D.chals[cid]
        if self.lv_par(cid):
            r = self.lv_est(pl, cid, o, at, t)
            return None if r is None else r[0]
        site, access, att, p, _ = o
        r = c['retry']
        if r == 'garden':
            return 2 * access + 28
        if r == 'game':
            g = self.game_time(site, day_of(t))
            return None if g is None else max(t + access, g) - t + att + access
        if r == 'office':
            w = self.office_window(cid, site, day_of(t))
            return None if w is None else max(t + access, w[0]) - t + att + access
        if r == 'sunset':
            return day_of(t) * DAY + sunset(D.st[at]['lat'], D.st[at]['lon'], day_of(t)) + 5 + access - t
        if r == 'per_train':
            att = max(3, round(60 / max(0.5, D.sk_tph[at])))
        if r in ('once', 'new_station', 'once_here'):
            return 2 * access + att
        w = int(r.split()[1]) if r.startswith(('wait', 'new_place')) else 0
        return 2 * access + att + (1 / max(p, 0.01) - 1) * (att + w)

    def do_live(self, pl, t, o):
        """The team's answer at a stop: carry on ('go'), move on ('move'), carry on without further stops ('auto'), or stop and
        go back to the station ('stop', perhaps with a plan for afterwards)."""
        P = self.P(pl)
        a = P['act']
        L, w = a['live'], o['live']
        par, why = self.lv_par(a['c'], L['site']), L.pop('why', None) or ['time']
        P['opts'], P['mode'] = None, 'chal'
        L['ev'].append([t, 'ask', why[0], w])
        if w == 'stop':
            a.update({'ok': False, 'quit': True, 'end': t + L['bk'], 'n': L['n']})
            P['plan'] = P['plan'][:1] + [dict(x) for x in o.get('plan') or []]
            P['tok'] += 1
            self.push(a['end'], 4, pl, 'cend', {}, P['tok'])
            return
        L['ask0'] = t
        if why[0] == 'time':
            L['gap'] = min(240, 2 * L['gap'])
        to = o.get('to')
        if w == 'auto':
            L['auto'], L['until'] = True, self.day_bounds(t)[1]
            L.pop('chk', None)
            go, mv = self.lv_ways(a['c'], par, L, P['at'])
            b = min(mv, key=lambda x: x['left']) if mv else None
            if b and (go is None or b['left'] < go['left']):
                w, to = 'move', b['to']
        if w == 'move':
            self.lv_move(a['c'], par, L, P['at'], to)
        self.lv_leg(pl)

    def lv_now(self, pl, t):
        """The state of pl's live attempt at time t (the calendar already holds what comes after)."""
        a = self.P(pl)['act']
        if 'next' not in a:
            return a['live']
        return self.lv_run(pl, a['c'], a['live'], self.P(pl)['at'], cut=t)[2]

    def lv_going(self, pl):
        """pl's live attempt, if it is under way (not already on the way back)."""
        P = self.P(pl)
        a = P['act']
        if P['mode'] != 'chal' or not a or 'live' not in a or a.get('quit') or a.get('lost') or a.get('gone'):
            return None
        return a

    def lv_poke(self, pl, t, why, x):
        """Something has happened elsewhere that bears on pl's live attempt: it stops for a choice after the try in hand."""
        a = self.lv_going(pl)
        if a is None or a['live']['auto'] or a['live'].get('pk') or 'next' not in a:
            return
        a['live']['pk'] = [t, why, x]
        self.lv_leg(pl)

    def lv_break(self, pl, t, why):
        """The challenge is gone ('lost': the other team did it; 'gone': it left the board): the team walks back."""
        P = self.P(pl)
        a = P['act']
        a['live'] = self.lv_now(pl, t)
        a.pop('next', None)
        if P['need'] == 'live' and pl in self.s['awaiting']:
            self.s['awaiting'].remove(pl)
            P['need'] = P['opts'] = P['orders'] = None
        a['live']['ev'].append([t, why])
        a.update({'ok': False, why: True, 'end': t + a['live']['bk'], 'n': a['live']['n']})
        P['tok'] += 1
        self.push(a['end'], 4, pl, 'cend', {}, P['tok'])

    def lv_new_card(self, cid, t):
        """A challenge has just come onto the board: a team in the middle of a live attempt hears of it if it can do it from
        where it is, and sooner than what it is at."""
        for q in PLAYERS:
            a, P = self.lv_going(q), self.P(q)
            if a is None or a['live']['auto'] or 'next' not in a or self.can_attempt(q, cid, t):
                continue
            L = self.lv_now(q, t)
            go, mv = self.lv_ways(a['c'], self.lv_par(a['c'], L['site']), L, P['at'])
            left = min([x['left'] for x in [go] + mv if x], default=None)
            if left is None:
                continue
            left -= t - L['t']
            hi = self.day_bounds(t)[1]
            es = [self.chal_mins(q, cid, x, P['at'], t + L['bk']) for x in options_at(self.D, cid, P['at'])
                  if not self.chal_time_check(cid, x, P['at'], t + L['bk'], hi, q)]
            es = [e for e in es if e is not None]
            if es and L['bk'] + min(es) < 0.8 * left:
                self.lv_poke(q, t, 'fresh', cid)

    def lv_done(self, pl, t, a):
        """The attempt is over: what the team keeps of it (its log, for the screen and the race's diary)."""
        P = self.P(pl)
        L = a.get('live')
        if L:
            self.lv_keep(pl, a)
            ev = L['ev']
        else:
            ev = [[a['start'], 'go', a['access']], [t - (0 if a['ok'] else a['access']), 'o' if a['ok'] else 'x', a.get('p')]]
        r = {'c': a['c'], 'at': P['at'], 'lb': a['label'], 'site': a['site'], 't0': a['start'], 'end': t, 'ok': bool(a['ok']),
             'n': a['n'], 'k': self.lv_par(a['c'])['k'] if L else 'once', 'ev': ev}
        if L:
            r.update({x: L[x] for x in ('m', 'x0') if x in L})
        for w in ('quit', 'lost', 'gone'):
            if a.get(w):
                r[w] = True
        P['last'] = r

    def lv_luck(self, cid, a):
        """For the season's records: how well a finished live attempt went. {'lt': the chance of being done this soon or
        sooner, 'ut': of needing this many tries or more, 'exp': tries it takes on average or None, 'miss': tries that led nowhere}."""
        L, par, m = a['live'], self.lv_par(cid, a['live']['site']), a['live']['m']
        ev, k, n = L['ev'], par['k'], a['n']
        r = {'k': k, 'exp': None, 'lt': None, 'ut': None,
             'miss': sum(1 for i, e in enumerate(ev) if e[1] in ('x', 'shut') or e[1] == 'tr' and not e[4])}
        if k in ('step', 'streak'):
            A, K = min(0.95, par['a'] * m), par['K']
            B = 1 - A if k == 'streak' else min(par['b'], 1 - A)
            d = [0.0] * (K + 1)
            for i, q in enumerate(par.get('s0') or [1]):
                d[i] = q
            r['exp'] = round(sum(q * e for q, e in zip(par.get('s0') or [1], lv_looks(par, m))), 1)
            st = [e[2] for e in ev if e[1] in ('at', 's')]
            r['miss'] += sum(1 for x, y in zip(st, st[1:]) if y < x)
            was = 0.0
            for _ in range(n):
                was, z = d[K], [0.0] * (K + 1)
                z[K] = d[K]
                for i in range(K):
                    z[i + 1] += d[i] * A
                    if k == 'streak':
                        z[0] += d[i] * B
                    else:
                        z[max(0, i - 1)] += d[i] * (B if i else 0)
                        z[i] += d[i] * (1 - A - (B if i else 0))
                d = z
            r['lt'], r['ut'] = d[K], 1 - (was if a['ok'] else d[K])
        else:
            ps = [e[5] for e in ev if e[1] == 'tr' and len(e) > 5] if k == 'trains' else [e[-1] for e in ev if e[1] in ('x', 'o', 'shut') and e[-1] is not None and e[-1] < 1]
            if ps:
                no = 1.0
                for q in ps[:-1]:
                    no *= 1 - q
                r['lt'], r['ut'] = 1 - no * (1 - ps[-1]), no if a['ok'] else no * (1 - ps[-1])
            if k == 'prac':
                r['exp'] = round((lv_prac_left(par, 0, m) + par['w']) / (par['att'] + par['w']), 1)
        return r

    def lv_record(self, pl, t, a):
        """A finished live attempt as the season's luck records keep it (stats/hook.py)."""
        P, D, L, c = self.P(pl), self.D, a['live'], self.D.chals[a['c']]
        par, lv = self.lv_par(a['c'], L['site']), self.lv_luck(a['c'], a)
        p = par.get('p') or (1 / lv['exp'] if lv['exp'] else next((e[-1] for e in L['ev'] if e[1] in ('x', 'o', 'shut') and e[-1]), None))
        return {'pl': pl, 'cid': a['c'], 'name': c['name'], 't': a['start'], 'until': L['until'], 'at': P['at'], 'station': D.sname(P['at']),
                'pref': D.pname(a['pref']), 'site': a['site'], 'access': a['access'], 'att': par['att'], 'p': p, 'label': a['label'],
                'retry': c['retry'], 'reward': c.get('reward'), 'res': {'ok': bool(a['ok']), 'end': t, 'n': a['n']}, 'lv': lv,
                'cut': bool(a.get('lost') or a.get('gone')), 'quit': bool(a.get('quit'))}

    def lv_view(self, pl):
        """pl's own attempt as far as it has got, for its view."""
        P = self.P(pl)
        a = P['act']
        if P['mode'] != 'chal' or not a:
            return None
        r = {'c': a['c'], 'at': P['at'], 'lb': a['label'], 'site': a['site'], 't0': a['start'], 'acc': a['access'], 'k': 'once',
             'ev': [[a['start'], 'go', a['access']]]}
        if a.get('live'):
            L = self.lv_now(pl, P['decision_t']) if self.lv_going(pl) else a['live']
            par = self.lv_par(a['c'], L['site'])
            r.update({x: L[x] for x in ('n', 'x', 'x0', 'm', 'auto', 'bk', 'st', 'sp', 'sg', 'T', 'got', 'chk') if x in L})
            r.update({'k': par['k'], 'ev': L['ev']})
            if par['k'] == 'visit':
                r['near'] = [[x[0], x[1], x[4]] for x in lv_near(self.D, par, L['site'], L['acc'], L['lb'], P['at'])[0]]
                r['pl'] = L['pl']
        return r

    def sim_chal(self, pl, cid, o, t, until, st):
        """Roll the whole attempt now (sealed RNG). Returns (ok, end time, attempts, detail) or None."""
        D, R = self.D, self.R
        c = D.chals[cid]
        site, access, att, p, label = o
        tag = 'ch|%s|%s|%d|%d' % (pl, cid, t, self.P(pl)['at'])
        retry = c['retry']
        t0 = t + access
        P = self.P(pl)
        if retry == 'garden':
            if t0 + 10 + access > until:
                return None
            late = 0 if R.u(tag + '|g') < 0.55 else 1 + int(R.u(tag + '|m') * 12)
            return True, t0 + 10 + late * 6 + access, 1, {'late': late}
        if retry == 'game':
            day = day_of(t)
            g = self.game_time(site, day)
            if g is None:
                return None
            start = max(t0, g)
            if start > g + 150 or start + att + access > until:
                return None
            return R.u(tag) < p, start + att + access, 1, {'game': g}
        if retry == 'office':
            w = self.office_window(cid, site, day_of(t))
            if w is None:
                return None
            start = max(t0, w[0])
            if start + att > w[1] or start + att + access > until:
                return None
            return R.u(tag) < p, start + att + access, 1, {'office': [w[0], w[1]]}
        if retry == 'sunset':
            day = day_of(t)
            ss = day * DAY + sunset(D.st[P['at']]['lat'], D.st[P['at']]['lon'], day)
            if t0 > ss or ss + 5 + access > until:
                return None
            return R.u(tag) < p, ss + 5 + access, 1, {'sunset': ss}
        if retry == 'per_train':
            att = max(3, round(60 / max(0.5, D.sk_tph[P['at']])))
        if retry == 'once_here':
            return True, t0 + att, 1, {}
        n = 0
        tt = t0
        wait = 0
        if retry.startswith('wait'):
            wait = int(retry.split()[1])
        elif retry.startswith('new_place'):
            wait = int(retry.split()[1])
        single = retry in ('once', 'new_station')
        while True:
            if tt + att + access > until:
                break
            n += 1
            tt += att
            if R.u('%s|%d' % (tag, n)) < p:
                return True, tt + access, n, {}
            if single:
                break
            tt += wait
        if n == 0:
            return None
        return False, tt - (0 if single else wait) + access, n, {}

    def chal_time_check(self, cid, o, at, t, until, pl=None):
        """Is there time for at least one attempt? (No dice involved.)"""
        D = self.D
        c = D.chals[cid]
        site, access, att, p, label = o
        lo, hi = self.day_bounds(t)
        if t < lo or t >= hi:
            return 'Challenges can only be attempted between 08:00 and 20:00.'
        par = self.lv_par(cid, o[0])
        if par:
            x = lv_total(D, par, cid, o, at, t)
            if x is None:
                return 'No more trains that count for "%s" call at %s today.' % (c['name'], D.sname(at))
            if t + x[1] > hi:
                return 'Not enough time left today for "%s" from %s (needs at least %s).' % (c['name'], D.sname(at), fmt_dur(x[1]))
            if pl and not self.lv_fits(pl, cid, o, at, t):
                return 'Not enough time left today for "%s" from %s.' % (c['name'], D.sname(at))
            return None
        r = c['retry']
        if r == 'sunset':
            ss = day_of(t) * DAY + sunset(D.st[at]['lat'], D.st[at]['lon'], day_of(t))
            if t + access > ss:
                return 'You cannot reach a sunset spot before sunset (%s) today.' % hm(ss)
            return None
        if r == 'game':
            g = self.game_time(site, day_of(t))
            if g is None:
                return 'No game at %s today.' % D.chals[cid]['where']['sites'][site][0]
            if max(t + access, g) > g + 150 or max(t + access, g) + att + access > until:
                return 'You cannot make the %s game (starts %s).' % (D.chals[cid]['where']['sites'][site][0], hm(g))
            return None
        if r == 'office':
            w = self.office_window(cid, site, day_of(t))
            nm = c['where']['sites'][site][0]
            if w is None:
                return 'The dam card office for %s is closed today.' % nm
            start = max(t + access, w[0])
            if start + att > w[1] or start + att + access > until:
                return 'You cannot reach the dam card office for %s while it is open (%s-%s).' % (nm, hm(w[0]), hm(w[1]))
            return None
        if r == 'garden':
            att = 10
        if r == 'per_train':
            att = max(3, round(60 / max(0.5, D.sk_tph[at])))
        if t + access + att + access > until:
            return 'Not enough time left today for "%s" from %s (needs about %s).' % (c['name'], D.sname(at), fmt_dur(access * 2 + att))
        return None

    def office_window(self, cid, site, day):
        """Dam card office hours (absolute minutes) on game day `day`, or None when it is closed that day."""
        s = self.D.chals[cid]['where']['sites'][site]
        wd = (DAY0 + datetime.timedelta(days=day)).weekday()
        if (s[7] == 'wkd' and wd >= 5) or (s[7] == 'we' and wd < 5):
            return None
        return day * DAY + s[5], day * DAY + s[6]

    def game_time(self, site, day):
        """Baseball: stadium `site` hosts a game on alternate days, none on Mondays; 18:00, weekends 14:00."""
        date = DAY0 + datetime.timedelta(days=day)
        if date.weekday() == 0 or (day + site) % 2:
            return None
        return day * DAY + (14 * 60 if date.weekday() >= 5 else 18 * 60)

    def ev_cend(self, t, pl, data):
        P = self.P(pl)
        a = P['act']
        c = self.D.chals[a['c']]
        if self.s.get('live'):
            if 'next' in a:
                a['live'] = a.pop('next')
            if a['ok']:                      # the challenge is done here and now; the team still has to walk back
                P['ready'] = max(P['ready'], t + (a['live']['bk'] if a.get('live') else a['access']))
            self.lv_done(pl, t, a)
        P['act'] = None
        P['mode'] = 'idle'
        if P['plan'] and P['plan'][0].get('op') == 'chal':
            P['plan'].pop(0)
        if c['retry'] in ('once',):
            P['once'].append(a['c'])
        if c['retry'] == 'new_station':
            P['tried'].setdefault(a['c'], []).append(P['at'])
        still = (a['c'] in self.s['board'] and a['c'] not in self.s['forbidden'][pl]) or a['c'] in P['apprentice']
        if a.get('eat') and a['ok'] and still and a['eat'] in P['hand']:
            P['hand'].remove(a['eat'])
            self.s['pdisc'].append(a['eat'])
        if a['ok'] and still and self.D.pref(P['at']) not in self.unlocked(pl):
            tries = ' after %d tries' % a['n'] if a['n'] > 1 else ''
            self.note(pl, t, 'Completed "%s"%s.' % (c['name'], tries), 'ok')
            P['chal_ok'] += 1
            if a['c'] in P['apprentice']:
                P['apprentice'].remove(a['c'])
            self.complete(pl, t, a['c'], a['pref'])
        else:
            why = 'was completed first by %s' % self.tag(other(pl)) if a.get('lost') or (a['ok'] and not still) else 'failed'
            if a.get('quit') or (a.get('gone') and a.get('live')):
                n = '%d %s' % (a['n'], 'try' if a['n'] == 1 else 'tries')
                self.note(pl, t, 'You gave up "%s" (%s).' % (c['name'], n) if a.get('quit') else
                          '"%s" left the board; your attempt stops.' % c['name'], 'fail')
                self.announce(t, 'chal_fail', '%s %s "%s" at %s.' % (self.tag(pl), 'gave up' if a.get('quit') else 'lost', c['name'],
                                                                     self.D.sname(P['at'])), pl=pl, cid=a['c'])
                return self.lv_after(pl, t)
            if a.get('gone'):
                why = 'went back into the deck (rules change)'
            elif self.s.get('any_fix') and a['ok'] and not still and not a.get('lost'):
                why = 'can no longer be completed (it left the board or was blocked)'
            self.note(pl, t, '"%s" %s (%d %s).' % (c['name'], why, a['n'], 'try' if a['n'] == 1 else 'tries') if why == 'failed'
                      else '"%s" %s; your attempt stops.' % (c['name'], why), 'fail')
            self.announce(t, 'chal_fail', '%s %s "%s" at %s.' % (
                self.tag(pl), 'lost' if why != 'failed' else 'failed', c['name'], self.D.sname(P['at'])), pl=pl, cid=a['c'])
        if t > self.day_bounds(t)[1]:
            P['debt'] = int(math.ceil(t - self.day_bounds(t)[1]))
        if self.check_finish(pl, t):
            return
        if self.settle(pl, t):
            return
        self.cont(pl, t)

    def lv_after(self, pl, t):
        """Back at the station after an attempt the team gave up (or whose challenge left the board): its next plan."""
        if self.settle(pl, t):
            return
        self.cont(pl, t)

    def complete(self, pl, t, cid, pref):
        """pl completed challenge cid in prefecture pref: unlock, take it off the board, rewards."""
        s, D = self.s, self.D
        P = self.P(pl)
        c = D.chals[cid]
        on_board = cid in s['board']
        if on_board:
            s['board'].remove(cid)
            if is_any(D, cid):
                s['adeck'].append(cid)
            else:
                s['cdone'].append(cid)
            self.clear_forbid(cid)
        P['done'][str(pref)] = cid
        if s.get('hide_att'):                # everybody sees that this team has been at it: a Butterfingers it used up is over
            s['effects'] = [e for e in s['effects'] if not (e.get('used') and e['on'] == pl)]
        O = self.P(other(pl))
        oa = O['act']
        if on_board and O['mode'] == 'chal' and oa and oa['c'] == cid and cid not in O['apprentice'] and oa.get('live'):
            if self.lv_going(other(pl)):
                self.lv_break(other(pl), t, 'lost')
        elif on_board and O['mode'] == 'chal' and oa and oa['c'] == cid and cid not in O['apprentice']:
            oa['ok'] = False
            oa['lost'] = True
            oa['end'] = t + oa['access']
            O['tok'] += 1
            self.push(oa['end'], 4, other(pl), 'cend', {}, O['tok'])
        self.announce(t, 'chal_ok', '%s completed "%s" and unlocked %s.' % (self.tag(pl), c['name'], D.pname(pref)),
                      pl=pl, cid=cid, pref=pref)
        # Apprentice: the curser may now attempt this challenge anywhere
        by = s['apprentice_on'].pop(pl, None)
        if by:
            self.P(by)['apprentice'].append(cid)
            self.announce(t, 'curse', 'Curse of the Apprentice: %s may now attempt "%s" in any prefecture.' % (self.tag(by), c['name']))
        n = c['reward']
        tt = D.ctype(P['triple']) if P['triple'] else None
        why = 'reward for "%s"' % c['name']
        if s.get('mult_stack'):
            # rules 27: every reward card played that works in this prefecture counts, one share each on top of the usual one
            # (two 2x Rewards: 3x); one meant for other prefectures stays on
            fit = [x for x in P.get('mults') or [] if self.mult_fits(x, pref)]
            x = 1 + sum(self.mult_of(k) - 1 for k in fit)
            if fit:
                P['mults'] = [k for k in P['mults'] if k not in fit]
                P['triple'] = P['mults'][-1] if P['mults'] else None
                why += ' (%dx)' % x
            draws = (n * x, x)
        elif P['triple'] and tt.get('mult'):
            # rules 23: 2x Reward (a reward card with its own multiplier and prefectures)
            if pref_fits(D, tt.get('in'), pref):
                P['triple'] = None
                draws = (n * tt['mult'], tt['mult'])
            else:
                draws = (n, 1)
        elif P['triple'] and D.prefs[pref]['ends'] == 'e':
            P['triple'] = None
            draws = (n * 3, 3)
        else:
            draws = (n, 1)
        if c.get('gives') == 'dam':
            self.give(pl, t, 'dam#%d' % (1 + sum(1 for q in PLAYERS for x in self.P(q)['hand'] if x.startswith('dam'))))
        self.unlock(pl, t, pref, draws, why)
        if on_board:
            self.refill(t)

    def unlock(self, pl, t, pref, draws, why):
        P = self.P(pl)
        if pref not in P['unlocked']:
            P['unlocked'].append(pref)
        self.wake_opp_wait(other(pl), pref, t)
        funnel = next((e for e in self.effects('funnel', pl) if e['pref'] == pref), None)
        mirror_by = self.s['mirror'].pop(pl, None)
        if draws and draws[0] > 0:
            if funnel:
                self.announce(t, 'curse', 'Curse of the Hidden Funnel: %s gets %s\'s %s.' % (self.tag(funnel['by']), self.tag(pl), why))
                self.offer(funnel['by'], t, draws, why + ' (Hidden Funnel)')
            else:
                self.offer(pl, t, draws, why)
        if mirror_by:
            M = self.P(mirror_by)
            if pref not in M['unlocked']:
                M['unlocked'].append(pref)
            self.announce(t, 'curse', 'Curse of the Magic Mirror: %s also unlocks %s.' % (self.tag(mirror_by), self.D.pname(pref)))
            if draws and draws[0] > 0:
                self.offer(mirror_by, t, draws, why + ' (Magic Mirror)')
        self.check_finish(pl, t)
        if mirror_by:
            self.check_finish(mirror_by, t)

    def wake_opp_wait(self, q, pref, t):
        """flag wait_opp: q was waiting for its opponent to unlock pref; the wait ends now."""
        Q = self.P(q)
        a = Q['act']
        if not self.s.get('wait_opp') or Q['mode'] != 'wait' or not a or a.get('opp') != pref:
            return
        Q['tok'] += 1
        self.push(t, 6, q, 'wend', {}, Q['tok'])

    def offer(self, pl, t, draws, why):
        """Draw cards for pl and ask which to keep."""
        n, keep = draws
        drawn = [x for x in (self.draw_card(t) for _ in range(n)) if x]
        if not drawn:
            return
        P = self.P(pl)
        if P['finished'] is not None:
            for x in drawn:
                self.s['pdisc'].append(x)
            return
        self.s['pending'].append({'kind': 'pick', 'pl': pl, 't': t, 'drawn': drawn, 'n': keep, 'why': why})

    def draw_card(self, t):
        s = self.s
        if not s['pdeck']:
            if not s['pdisc']:
                return None
            s['nshuf'] += 1
            s['pdeck'] = sorted(s['pdisc'], key=lambda c: self.R.u('reshuf|%d|%s' % (s['nshuf'], c)))
            s['pdisc'] = []
            self.announce(t, 'deck', 'The power-up deck was reshuffled.')
        return s['pdeck'].pop(0)

    def give(self, pl, t, card):
        self.P(pl)['hand'].append(card)

    def do_pick(self, pl, t, o):
        P = self.P(pl)
        pk = P['pick']
        P['pick'] = None
        for d in o['discard']:
            if d in P['hand']:
                P['hand'].remove(d)
                self.s['pdisc'].append(d)
        kept = [k for k in o['keep'] if k not in o['discard']]
        for k in kept:
            P['hand'].append(k)
        for x in pk['drawn']:
            if x not in kept:
                self.s['pdisc'].append(x)
        names = ', '.join(self.D.cname(k) for k in kept) or 'nothing'
        self.note(pl, t, 'Kept %s.' % names, 'card')
        if not self.hidden():
            self.announce(t, 'pick', '%s drew %d and kept %s.' % (self.tag(pl), len(pk['drawn']), names), pl=pl)
        if self.check_finish(pl, t):
            return
        if pk.get('back'):                   # a reward handed out late (mult_again): the decision it came before is asked again
            return self.decide(pl, t, pk['back']['reason'], keep_plan=True, opts=pk['back']['opts'])
        if pk.get('night') or self.night_now(t):
            P['mode'] = 'night'
            if self.s.get('pick_wake') and not self.night_now(t):
                # a daytime pick while the team waits to start a late morning (overrun from the night before): the pick's
                # decision re-armed the team's turn, so its start is scheduled again (flag `pick_wake`, fix of 18 Nov 2026)
                P['tok'] += 1
                self.push(max(t, P['ready']), 2, pl, 'wake', {}, P['tok'])
            return
        P['mode'] = 'idle'
        if self.settle(pl, t):
            return
        self.cont(pl, t)

    # ---- the board
    def clear_forbid(self, cid):
        for q in PLAYERS:
            if cid in self.s['forbidden'][q]:
                self.s['forbidden'][q].remove(cid)

    def refill(self, t, no_divine=False):
        s = self.s
        if s.get('any_slot'):
            return self.refill_any(t, no_divine)
        ra = s.get('recycle_at')
        if ra and len(s['cdeck']) < ra and s['cdone'] and len(s['board']) < BOARD_N:
            # keep enough challenges in circulation that a team cannot be left with none it can do
            s['cdeck'] += sorted(s['cdone'], key=lambda c: self.R.u('crc|%d|%s' % (t, c)))
            s['cdone'] = []
        while len(s['board']) < BOARD_N:
            if not s['cdeck']:
                if not s['cdone']:
                    break
                s['cdeck'] = sorted(s['cdone'], key=lambda c: self.R.u('cre|%d|%s' % (t, c)))
                s['cdone'] = []
            c = s['cdeck'].pop(0)
            s['board'].append(c)
            self.announce(t, 'board_new', 'New challenge on the board: "%s" (%d cards).' % (
                self.D.chals[c]['name'], self.D.chals[c]['reward']), cid=c)
            for q in PLAYERS:
                cards = self.response_cards(q, c, no_divine)
                if cards:
                    s['pending'].append({'kind': 'board', 'pl': q, 't': t, 'cid': c, 'cards': cards})

    def refill_any(self, t, no_divine=False):
        """Rule any_slot: four regular challenges (as refill) and, in the fifth slot, one Anywhere challenge."""
        s, D = self.s, self.D
        reg = [c for c in s['board'] if not is_any(D, c)]
        ra = s.get('recycle_at')
        if ra and len(s['cdeck']) < ra and s['cdone'] and len(reg) < BOARD_N - 1:
            s['cdeck'] += sorted(s['cdone'], key=lambda c: self.R.u('crc|%d|%s' % (t, c)))
            s['cdone'] = []
        new = []
        while len(reg) < BOARD_N - 1:
            if not s['cdeck']:
                if not s['cdone']:
                    break
                s['cdeck'] = sorted(s['cdone'], key=lambda c: self.R.u('cre|%d|%s' % (t, c)))
                s['cdone'] = []
            c = s['cdeck'].pop(0)
            if s.get('any_fix') and is_any(D, c):      # never deal an Anywhere challenge into a regular slot
                s['adeck'].append(c)
                continue
            reg.append(c)
            i = next((k for k, x in enumerate(s['board']) if is_any(D, x)), len(s['board']))
            s['board'].insert(i, c)
            new.append(c)
        if not any(is_any(D, x) for x in s['board']) and s['adeck']:
            c = s['adeck'].pop(0)
            s['board'].append(c)
            new.append(c)
        for c in new:
            if is_any(D, c):
                n = D.chals[c]['reward']
                self.announce(t, 'board_new', 'New Anywhere challenge on the board: "%s" (%s, any station).' % (
                    D.chals[c]['name'], 'no cards' if not n else '%d card%s' % (n, '' if n == 1 else 's')), cid=c)
            else:
                n = D.chals[c]['reward']
                self.announce(t, 'board_new', 'New challenge on the board: "%s" (%d card%s).' % (
                    D.chals[c]['name'], n, '' if n == 1 and self.s.get('weave') else 's'), cid=c)   # "1 card" from the weave switch on
            for q in PLAYERS:
                cards = self.response_cards(q, c, no_divine)
                if cards:
                    s['pending'].append({'kind': 'board', 'pl': q, 't': t, 'cid': c, 'cards': cards})
        if s.get('live'):
            for c in new:
                self.lv_new_card(c, t)

    def response_cards(self, q, cid, no_divine=False):
        P = self.P(q)
        if P['finished'] is not None:
            return []
        out = []
        for card in P['hand']:
            ty = self.D.ctype(card)
            if ty.get('response') == 'board' and not (no_divine and ty['id'] == 'divine'):
                out.append(card)
            if ty.get('response') == 'water' and self.D.chals[cid].get('water'):
                out.append(card)
        return out

    def flush_pending(self):
        """Turn queued picks and response windows into decisions, one per team at a time."""
        s = self.s
        keep = []
        for pd in s['pending']:
            pl = pd.get('victim') if pd['kind'] == 'curse' else pd['pl']
            P = self.P(pl)
            if P['finished'] is not None:
                if pd['kind'] == 'pick':
                    s['pdisc'].extend(pd['drawn'])
                continue
            if pl in s['awaiting'] or pl in getattr(self, '_staged', ()):
                # (18 Nov 2026) a team whose orders are staged in the same batch keeps them: before, a pick applied first
                # could flush the other team's queued response window and wipe its staged orders, crashing the referee
                keep.append(pd)
                continue
            if pd['kind'] == 'pick':
                if P['mode'] in ('ride', 'chal', 'wait'):
                    keep.append(pd)        # decided when the team next stops
                    continue
                was_night = P['mode'] == 'night'
                P['pick'] = {'drawn': pd['drawn'], 'n': pd['n'], 'why': pd['why'], 'night': was_night}
                self.decide(pl, s['now'], 'Pick %d of: %s (%s)' % (pd['n'], ', '.join(self.D.cname(x) for x in pd['drawn']), pd['why']),
                            'pick', keep_plan=True)
                continue
            if pd['kind'] == 'board':
                if pd['cid'] not in s['board']:
                    continue
                cards = [c for c in pd['cards'] if c in P['hand']]
                if not cards:
                    continue
                peek = list((s['adeck'] if is_any(self.D, pd['cid']) else s['cdeck'])[:5])
                self.ask_respond(pl, pd['t'], {'kind': 'board', 'cid': pd['cid'], 'cards': cards, 'peek': peek},
                                 'New challenge "%s": respond with %s?' % (self.D.chals[pd['cid']]['name'],
                                                                          ' or '.join(sorted({self.D.cname(c) for c in cards}))))
                continue
            if pd['kind'] == 'curse':
                victim = pd['victim']
                VP = self.P(victim)
                cards = [c for c in VP['hand'] if self.D.ctype(c)['id'] == 'reverse']
                if cards and not pd.get('asked') and (not pd.get('reversed') or s.get('rev_back')):
                    pd['asked'] = True
                    self.ask_respond(victim, pd['t'], {'kind': 'curse', 'curse': pd, 'cards': cards},
                                     ('%s reversed %s back onto you: reverse it again?' if pd.get('reversed') else
                                      '%s played %s on you: reverse it?') % (self.tag(pd['by']), self.D.cname(pd['card'])))
                    continue
                self.apply_curse(pd, pd['t'])
                continue
        s['pending'] = keep

    def ask_respond(self, pl, t, opts, reason):
        P = self.P(pl)
        prev_mode = P['mode']
        P['respond'] = {'opts': opts, 'prev_mode': prev_mode, 'prev_act': P['act'], 'prev_tok': P['tok']}
        # a response is instant: the team's activity (ride, challenge, wait) carries on
        P['need'] = 'respond'
        P['opts'] = opts
        P['decision_t'] = t
        P['reason'] = reason
        P['orders'] = None
        if pl not in self.s['awaiting']:
            self.s['awaiting'].append(pl)

    def reverses(self, pl):
        """The Curse Reverse cards in pl's hand."""
        return [c for c in self.P(pl)['hand'] if self.D.ctype(c)['id'] == 'reverse']

    def golden_again(self):
        """Rule rev_back switched on mid-race (28 Dec 2026, Jeff's report): a Golden Carriage that was reversed onto a team
        holding a Curse Reverse, whose train has not left that team's station yet, is put to it once: reverse it again?"""
        s, D = self.s, self.D
        for e in [e for e in s['effects'] if e['kind'] == 'golden']:
            pl, by = e['on'], e['by']
            P = self.P(pl)
            key = '%s|%s' % (pl, '-'.join(str(x) for x in e['trip']))
            cards = self.reverses(pl)
            if key in s.get('golden_asked', []) or pl not in s['awaiting'] or P['need'] != 'plan' or not cards:
                continue
            txt = '%s reversed %s back onto %s.' % (self.tag(by), D.ctypes['golden']['name'], self.tag(pl))
            if not any(n.get('text') == txt for n in s['public']):
                continue
            rid, k, d = e['trip']
            r = D.routes[rid]
            if P['at'] not in r['stops'][:-1]:
                continue
            t = P['decision_t']
            if d * DAY + D.tt.tr(r, d)[k] + r['dep'][r['stops'].index(P['at'])] < t:
                continue
            card = next((c for c in s['pdisc'] + s['pdeck'] if D.ctype(c)['id'] == 'golden'), None)
            if card is None:
                continue
            s.setdefault('golden_asked', []).append(key)
            s['effects'].remove(e)
            pd = {'kind': 'curse', 'by': by, 'victim': pl, 'card': card, 'type': 'golden', 't': t, 'pref': None,
                  'trip': list(e['trip']), 'steal': None, 'reversed': True, 'asked': True}
            self.ask_respond(pl, t, {'kind': 'curse', 'curse': pd, 'cards': cards},
                             '%s reversed %s back onto you: reverse it again?' % (self.tag(by), D.cname(card)))

    def off_platform(self, pl, t, trip):
        """Rule golden_wait (28 Dec 2026): pl was waiting to board this very train, so it has to plan again. Cards the ride
        carried come back; a Shinkansen pass that would have started on it is unstarted again."""
        P = self.P(pl)
        a = P['act']
        # while pl owes a response, its ride is kept in the response record
        rs = P.get('respond')
        if rs and rs['prev_mode'] == 'ride':
            a = rs['prev_act']
        elif P['mode'] != 'ride':
            return
        if not a or a.get('op') != 'ride' or [a['r'], a['k'], a['d']] != [int(x) for x in trip] or a['dep'] < t:
            return
        for u in a.get('unlocks') or ([a['unlock']] if a.get('unlock') else []):
            if u['card'] in self.s['pdisc']:
                self.s['pdisc'].remove(u['card'])
                P['hand'].append(u['card'])
        if P['pass'] and P['pass'].get('t0') == a['dep']:
            P['pass'] = dict(P['pass'], t0=None)
        msg = 'You cannot board that train (Curse of the Golden Carriage).'
        P['plan'] = []
        self.tox_start(pl, t)
        if rs:
            rs['prev_mode'], rs['prev_act'] = 'await', None
            P['reason_before'] = msg
            P['tok'] += 1
        else:
            self.brk(pl, t, msg)

    def do_respond(self, pl, t, o):
        P = self.P(pl)
        rs = P['respond']
        P['respond'] = None
        P['opts'] = None
        card = o.get('respond')
        op = rs['opts']
        if op['kind'] == 'board':
            cid = op['cid']
            if card and card in P['hand'] and cid in self.s['board']:
                P['hand'].remove(card)
                self.s['pdisc'].append(card)
                ty = self.D.ctype(card)['id']
                if ty == 'divine':
                    ch = o['choose']
                    i = self.s['board'].index(cid)
                    deck = self.s['adeck'] if is_any(self.D, cid) else self.s['cdeck']
                    deck.remove(ch)
                    self.s['board'][i] = ch
                    deck.append(cid)
                    self.announce(t, 'curse', '%s played the Curse of the Divine Quest: "%s" replaces "%s".' % (
                        self.tag(pl), self.D.chals[ch]['name'], self.D.chals[cid]['name']))
                    for q in PLAYERS:
                        cards = self.response_cards(q, ch, no_divine=True)
                        if cards:
                            self.s['pending'].append({'kind': 'board', 'pl': q, 't': t, 'cid': ch, 'cards': cards})
                else:
                    self.s['forbidden'][other(pl)].append(cid)
                    self.announce(t, 'curse', '%s played %s: %s cannot attempt "%s".' % (
                        self.tag(pl), self.D.cname(card), self.tag(other(pl)), self.D.chals[cid]['name']))
        elif op['kind'] == 'curse':
            pd = op['curse']
            if card and card in P['hand']:
                P['hand'].remove(card)
                self.s['pdisc'].append(card)
                self.announce(t, 'curse', '%s reversed %s back onto %s.' % (self.tag(pl), self.D.cname(pd['card']), self.tag(pd['by'])))
                pd = dict(pd, by=pd['victim'], victim=pd['by'], reversed=True)
                if self.s.get('rev_back') and self.reverses(pd['victim']):
                    # rules 24: the team it now hits may reverse it again (flush_pending asks it)
                    pd.pop('asked', None)
                    self.s['pending'].insert(0, dict(pd, t=t))
                    pd = None
            if pd is not None:
                P['respond'] = rs          # off_platform (rules 24) may take this team off the ride kept in rs
                self.apply_curse(pd, t)
                P['respond'] = None
        self.resume_after_decision(pl, t, rs)

    def resume_after_decision(self, pl, t, rs):
        P = self.P(pl)
        if rs['prev_mode'] == 'chal' and P['mode'] == 'chal' and P['act'] and P['act'].get('live'):
            return                           # rules 25: a live attempt went on (or was poked) meanwhile: keep it as it stands
        P['mode'] = rs['prev_mode']
        P['act'] = rs['prev_act']
        if P['mode'] == 'await':
            # it was mid-decision before (e.g. owed a plan): ask again
            P['mode'] = 'idle'
            self.decide(pl, t, P.pop('reason_before', None) or 'Your move', keep_plan=True)
        elif P['mode'] == 'idle':
            if self.night_now(t):
                self.go_night(pl, t)
            else:
                self.cont(pl, t)

    # ---- cards
    def start_play(self, pl, st, t):
        P = self.P(pl)
        D = self.D
        card = st.get('card')
        if card not in P['hand']:
            return self.brk(pl, t, 'You do not hold that card.')
        ty = D.ctype(card)
        err = self.play_check(pl, st, t)
        if err:
            return self.brk(pl, t, err)
        P['hand'].remove(card)
        self.s['pdisc'].append(card)
        here = D.pref(P['at'])
        k = ty['kind']
        if k == 'sk':
            old = P['pass']
            self.end_pass(pl)
            P['pass'] = self.new_pass(old, card)
            more = (': your Shinkansen pass now allows %d minutes' % P['pass']['mins']) if 'mins' in P['pass'] else ''
            if self.hidden():
                self.note(pl, t, 'Played %s%s.' % (ty['name'], more), 'card')
            else:
                self.announce(t, 'card', '%s played %s at %s%s.' % (self.tag(pl), ty['name'], D.sname(P['at']), more), pl=pl)
            return 'next'
        if k == 'unlock':
            if self.hidden():
                self.announce(t, 'card', '%s unlocked %s with an Unlock card.' % (self.tag(pl), D.pname(here)), pl=pl)
            else:
                self.announce(t, 'card', '%s played %s and unlocked %s.' % (self.tag(pl), ty['name'], D.pname(here)), pl=pl)
            self.note(pl, t, 'Unlocked %s with a card.' % D.pname(here), 'ok')
            self.unlock(pl, t, here, None, 'unlock card')
            P['plan'].pop(0)
            self.flush_pending()
            if P['finished'] is not None:
                return 'started'
            if pl in self.s['awaiting']:
                return 'started'
            return self.cont(pl, t) or 'started'
        if ty.get('mult'):
            more = self.play_mult(pl, card, here)    # rules 23: 2x Reward shares 3x Reward's slot (one card at a time until rules 27)
            if self.hidden():
                self.note(pl, t, 'Played %s in %s%s.' % (ty['name'], D.pname(here), more), 'card')
            else:
                self.announce(t, 'card', '%s played %s in %s%s.' % (self.tag(pl), ty['name'], D.pname(here), more), pl=pl)
            return 'next'
        if ty['id'] == 'lucky':
            P['lucky'] = card            # rules 23: the team's next challenge attempt gets better odds per try
            txt = ty.get('mult_txt', 'one and a half times')
            if self.s.get('luck_stack'):     # rules 28: on top of those already played
                P['luckies'] = (P.get('luckies') or []) + [card]
                if len(P['luckies']) > 1:
                    txt = self.times_txt(1 + 0.5 * len(P['luckies']))
            if self.hidden():
                self.note(pl, t, 'Played %s: your next challenge attempt has %s the usual chance per try.' % (ty['name'], txt), 'card')
            else:
                self.announce(t, 'card', '%s played %s.' % (self.tag(pl), ty['name']), pl=pl)
            return 'next'
        if ty['id'] == 'triple':
            more = self.play_mult(pl, card, here)
            if self.hidden():
                self.note(pl, t, 'Played 3x Reward in %s%s.' % (D.pname(here), more), 'card')
            else:
                self.announce(t, 'card', '%s played 3x Reward in %s%s.' % (self.tag(pl), D.pname(here), more), pl=pl)
            return 'next'
        if ty['id'] == 'reshuffle':
            old = list(self.s['board'])
            self.s['board'] = []
            for c in old:
                # flag any_fix (j2, 18 Nov 2026): an Anywhere challenge goes back to its own deck, not the main one
                (self.s['adeck'] if self.s.get('any_fix') and is_any(D, c) else self.s['cdeck']).append(c)
                self.clear_forbid(c)
            self.announce(t, 'card', '%s reshuffled the challenge board.' % self.tag(pl), pl=pl)
            self.refill(t)
            for q in PLAYERS:                # rules 25: an attempt at a challenge that has gone stops at once
                qa = self.lv_going(q)
                if qa and qa['c'] not in self.s['board'] and qa['c'] not in self.P(q)['apprentice']:
                    self.lv_break(q, t, 'gone')
            P['plan'].pop(0)
            self.flush_pending()
            if pl in self.s['awaiting']:
                return 'started'
            return self.cont(pl, t) or 'started'
        if k == 'curse':
            pd = {'kind': 'curse', 'by': pl, 'victim': other(pl), 'card': card, 'type': ty['id'], 't': t,
                  'pref': st.get('pref'), 'trip': st.get('trip'), 'steal': st.get('steal')}
            self.announce(t, 'card', '%s played %s%s.' % (self.tag(pl), ty['name'],
                                                            (' on %s' % D.pname(int(st['pref']))) if st.get('pref') else ''), pl=pl)
            self.s['pending'].append(pd)
            if ty['id'] == 'golden':
                # the player must stay at the station until the chosen train leaves
                rid, k_, d_ = st['trip'][:3]
                r = D.routes[rid]
                i = r['stops'].index(P['at'])
                dep = d_ * DAY + D.tt.tr(r, d_)[k_] + r['dep'][i]
                P['plan'][0] = {'op': 'wait', 'until': dep}
                self.flush_pending()
                if pl in self.s['awaiting']:
                    return 'started'
                return self.start_wait(pl, P['plan'][0], t)
            P['plan'].pop(0)
            self.flush_pending()
            if pl in self.s['awaiting']:
                return 'started'
            return self.cont(pl, t) or 'started'
        return self.brk(pl, t, 'That card cannot be played now.')

    # ---- reward cards (2x Reward in prefectures ending in O, 3x Reward in those ending in E)
    def mult_of(self, card):
        return self.D.ctype(card).get('mult') or 3

    def mult_fits(self, card, pref):
        ty = self.D.ctype(card)
        return pref_fits(self.D, ty.get('in'), pref) if ty.get('mult') else self.D.prefs[pref]['ends'] == 'e'

    def play_mult(self, pl, card, here):
        P = self.P(pl)
        P['triple'] = card
        if not self.s.get('mult_stack'):
            return ''
        P['mults'] = (P.get('mults') or []) + [card]
        fit = [k for k in P['mults'] if self.mult_fits(k, here)]
        return ': your next challenge here pays %dx' % (1 + sum(self.mult_of(k) - 1 for k in fit)) if len(fit) > 1 else ''

    def mult_again(self):
        """Rule mult_stack switched on mid-race (2 Jan 2027, Jeff's report): before, a reward card played while another one was
        still on took its place, and the first was lost. What was lost that way in this race is made good: a card still waiting
        for its challenge counts again, and for a challenge already completed the missing share is drawn now."""
        s, D = self.s, self.D
        s['mult_in'] = True
        kinds = {ty['name']: k for k, ty in D.ctypes.items() if ty.get('mult') or k == 'triple'}
        for pl in PLAYERS:
            P = self.P(pl)
            if P['finished'] is not None:
                continue
            ev = [(e['t'], 0, e) for e in s['public'] if e['kind'] == 'chal_ok' and e.get('pl') == pl]
            for e in P['log']:
                m = re.match(r'Played (.+) in .+\.$', e['msg']) if e['k'] == 'card' else None
                if m and m.group(1) in kinds:
                    ev.append((e['t'], 1, kinds[m.group(1)] + '#1'))
            held, slot, owed = [], None, []
            for _t, played, e in sorted(ev, key=lambda x: x[:2]):
                if played:
                    held.append(e)
                    slot = e
                    continue
                got = 1
                if slot and self.mult_fits(slot, e['pref']):
                    got, slot = self.mult_of(slot), None
                due = 1 + sum(self.mult_of(k) - 1 for k in held if self.mult_fits(k, e['pref']))
                held = [k for k in held if not self.mult_fits(k, e['pref'])]
                if due > got and D.chals[e['cid']]['reward'] and not any(
                        n['kind'] == 'curse' and n['t'] == e['t'] and n['text'].startswith('Curse of the Hidden Funnel: ') for n in s['public']):
                    owed.append((e, got, due))
            if held:
                if P['triple']:
                    held[-1] = P['triple']
                P['mults'], P['triple'] = held, held[-1]
            for e, got, due in owed:
                self.mult_pay(pl, e, got, due)

    def luck_again(self):
        """Rule luck_stack switched on mid-race (2 Jan 2027, Jeff's request): every Lucky Charm a team has played since its last
        attempt counts, also those a later one took the place of. (Curses of Butterfingers were kept one by one all along.)"""
        self.s['luck_in'] = True
        for pl in PLAYERS:
            P = self.P(pl)
            n = 0
            for e in P['log']:
                if e['k'] == 'card' and e['msg'].startswith('Played Lucky Charm: '):
                    n += 1
                elif e['k'] == 'card' and e['msg'].startswith('Lucky Charm') and ': each try at "' in e['msg']:
                    n = 0
            if P.get('lucky'):
                P['luckies'] = [P['lucky']] * max(1, n)

    def mult_pay(self, pl, e, got, due):
        s, D = self.s, self.D
        P = self.P(pl)
        c = D.chals[e['cid']]
        why = 'reward for "%s"' % c['name']
        asked = pl in s['awaiting'] and P['orders'] is None
        open_ = P['pick'] if asked and P['need'] == 'pick' else None
        pk = open_ if open_ and open_['why'] == why else next((p for p in s['pending'] if p['kind'] == 'pick' and p['pl'] == pl and p['why'] == why), None)
        t = P['decision_t'] if asked else s['now']
        text = lambda k: 'Pick %d of: %s (%s)' % (k['n'], ', '.join(D.cname(x) for x in k['drawn']), k['why'])
        if pk:                               # the reward is still to be picked from: it simply gets bigger
            pk['drawn'] += [x for x in (self.draw_card(t) for _ in range(c['reward'] * (due - got))) if x]
            pk['n'] += due - got
            pk['why'] = why + ' (%dx)' % due
            if pk is open_:
                P['reason'] = text(pk)
            return
        self.offer(pl, t, (c['reward'] * (due - got), due - got), 'the rest of your %dx %s' % (due, why))
        self.note(pl, t, 'Your reward cards for "%s" now add up to %dx: the missing share is drawn.' % (c['name'], due), 'card')
        if asked and P['need'] == 'plan' and not P['pick'] and s['pending'] and s['pending'][-1]['kind'] == 'pick' and s['pending'][-1]['pl'] == pl:
            pd = s['pending'].pop()
            P['pick'] = {'drawn': pd['drawn'], 'n': pd['n'], 'why': pd['why'], 'back': {'reason': P['reason'], 'opts': P['opts']}}
            self.decide(pl, t, text(pd), 'pick', keep_plan=True)

    def play_check(self, pl, st, t, at=None, U=None, OU=None):
        D = self.D
        P = self.P(pl)
        card = st.get('card')
        ty = D.ctype(card)
        at = P['at'] if at is None else at
        U = self.unlocked(pl) if U is None else U
        here = D.pref(at)
        opp = other(pl)
        k = ty['kind']
        if ty.get('response'):
            return '%s can only be played in response to a new challenge.' % ty['name']
        if k == 'unlock':
            if here in U:
                return 'You have already unlocked %s.' % D.pname(here)
            cond = ty['cond']
            if not pref_fits(D, cond, here, self.unlocked(opp) | (OU or set())):
                return '%s.' % cond_refusal(D, cond, here, self.tag(opp))
        if ty['id'] == 'triple' and D.prefs[here]['ends'] != 'e':
            return '3x Reward only works in a prefecture ending in E (Iwate, Mie, Ehime).'
        if ty.get('mult') and not pref_fits(D, ty.get('in'), here):
            return '%s only works %s.' % (ty['name'], ty.get('where_txt') or cond_phrase(ty.get('in')))
        if ty['id'] == 'reverse':
            return 'Curse Reverse is played in response to a curse.'
        if k == 'curse':
            needs = ty.get('needs')
            try:
                pf = int(st['pref']) if st.get('pref') is not None else None
            except (TypeError, ValueError):
                return 'Unreadable prefecture.'
            if needs and (pf is None or pf not in D.prefs):
                return 'Choose a prefecture for %s.' % ty['name']
            if needs == 'pref_not_theirs' and pf == D.pref(self.P(opp)['at']):
                return '%s is in %s right now: choose another prefecture.' % (self.tag(opp), D.pname(pf))
            if needs == 'pref_german' and pf in (1, 2):
                return 'German Engineering cannot be played on Aomori or Hokkaido.'
            if ty['id'] == 'burglar' and not self.hidden() and st.get('steal') not in self.P(opp)['hand']:
                return 'Choose a card from %s\'s hand to steal.' % self.tag(opp)
            if ty['id'] == 'golden':
                tr = st.get('trip')
                try:
                    rid, k_, d_ = int(tr[0]), int(tr[1]), int(tr[2])
                    r = D.routes[rid]
                    i = r['stops'].index(at)
                    dep = d_ * DAY + D.tt.tr(r, d_)[k_] + r['dep'][i]
                except Exception:
                    return 'Choose a train that leaves from your station.'
                if i >= len(r['stops']) - 1 or dep < t or day_of(dep) != day_of(t):
                    return 'Choose a train leaving your station later today.'
        return None

    def apply_curse(self, pd, t):
        D = self.D
        by, victim, ty = pd['by'], pd['victim'], pd['type']
        V = self.P(victim)
        B = self.P(by)
        name = D.ctypes[ty]['name']
        if V['finished'] is not None:
            return
        if ty == 'golden':
            self.s['effects'].append({'kind': 'golden', 'by': by, 'on': victim, 'trip': list(pd['trip'][:3])})
            if self.s.get('golden_wait'):
                self.off_platform(victim, t, pd['trip'][:3])
        elif ty in ('toxic', 'german', 'funnel', 'clingy'):
            self.s['effects'].append({'kind': ty, 'by': by, 'on': victim, 'pref': int(pd['pref']), 't': t})
            if ty == 'toxic':
                self.tox_start(victim, t)
        elif self.hidden() and ty in ('pickpocket', 'burglar', 'forgetful'):
            if V['hand']:
                i = int(self.R.u('%s|%d|%s' % ({'pickpocket': 'pick', 'burglar': 'burg', 'forgetful': 'forget'}[ty], t, victim))
                        * len(V['hand']))
                c = V['hand'].pop(i)
                if ty == 'forgetful':
                    self.s['pdisc'].append(c)
                    self.note(victim, t, 'Curse of the Forgetful: you discarded %s.' % D.cname(c), 'curse')
                else:
                    self.note(victim, t, '%s: %s took your %s.' % (name, self.tag(by), D.cname(c)), 'curse')
                    self.note(by, t, '%s: you took %s.' % (name, D.cname(c)), 'card')
                    self.s['pending'].append({'kind': 'pick', 'pl': by, 't': t, 'drawn': [c], 'n': 1, 'why': 'stolen card'})
            else:
                self.note(victim, t, '%s: you had no cards to lose.' % name, 'curse')
                if ty != 'forgetful':
                    self.note(by, t, '%s: the other team had no cards.' % name, 'card')
        elif ty == 'pickpocket':
            if V['hand']:
                i = int(self.R.u('pick|%d|%s' % (t, victim)) * len(V['hand']))
                c = V['hand'].pop(i)
                self.announce(t, 'curse', '%s stole %s from %s.' % (self.tag(by), D.cname(c), self.tag(victim)))
                self.s['pending'].append({'kind': 'pick', 'pl': by, 't': t, 'drawn': [c], 'n': 1, 'why': 'stolen card'})
        elif ty == 'burglar':
            c = pd.get('steal')
            if c not in V['hand'] and V['hand']:
                c = V['hand'][0]
            if c in V['hand']:
                V['hand'].remove(c)
                self.announce(t, 'curse', '%s stole %s from %s.' % (self.tag(by), D.cname(c), self.tag(victim)))
                self.s['pending'].append({'kind': 'pick', 'pl': by, 't': t, 'drawn': [c], 'n': 1, 'why': 'stolen card'})
        elif ty == 'forgetful':
            if V['hand']:
                i = int(self.R.u('forget|%d|%s' % (t, victim)) * len(V['hand']))
                c = V['hand'].pop(i)
                self.s['pdisc'].append(c)
                self.announce(t, 'curse', '%s had to discard %s.' % (self.tag(victim), D.cname(c)))
        elif ty == 'apprentice':
            self.s['apprentice_on'][victim] = by
        elif ty in ('butter', 'late'):
            # rules 23: Butterfingers (the next attempt's chance per try is halved), Late Start (the next morning starts an
            # hour late); both stay in force until used
            self.s['effects'].append({'kind': ty, 'by': by, 'on': victim, 't': t})
        elif ty == 'lostticket':
            # rules 23: the victim loses its Shinkansen pass; with none, a random Shinkansen card from its hand
            if V['pass']:
                V['pass'] = None
                self.note(victim, t, 'Curse of the Lost Ticket: your Shinkansen pass is gone.', 'curse')
                if not self.hidden():
                    self.announce(t, 'curse', '%s lost its Shinkansen pass.' % self.tag(victim))
            else:
                skc = [c for c in V['hand'] if D.ctype(c)['kind'] == 'sk']
                if skc:
                    c = skc[int(self.R.u('lost|%d|%s' % (t, victim)) * len(skc))]
                    V['hand'].remove(c)
                    self.s['pdisc'].append(c)
                    self.note(victim, t, 'Curse of the Lost Ticket: you discarded %s.' % D.cname(c), 'curse')
                    if not self.hidden():
                        self.announce(t, 'curse', '%s had to discard %s.' % (self.tag(victim), D.cname(c)))
                else:
                    self.note(victim, t, 'Curse of the Lost Ticket: you had no Shinkansen pass or card to lose.', 'curse')
        elif ty == 'mirror':
            self.s['mirror'][victim] = by
        self.note(victim, t, '%s hit you with %s.' % (self.tag(by), name), 'curse')

    # ---- toxic cloud
    def tox_start(self, pl, t):
        P = self.P(pl)
        here = self.D.pref(P['at'])
        if any(e['pref'] == here for e in self.effects('toxic', pl)) and not self.night_now(t):
            P['tox_tok'] += 1
            self.push(t + 60, 7, pl, 'tox', {'k': P['tox_tok'], 'pref': here})

    def tox_stop(self, pl):
        self.P(pl)['tox_tok'] += 1

    def ev_tox(self, t, pl, data):
        P = self.P(pl)
        if data['k'] != P['tox_tok'] or self.night_now(t):
            return
        if self.D.pref(P['at']) != data['pref'] or P['mode'] == 'ride':
            return
        tails = self.R.u('tox|%s|%d' % (pl, t)) < 0.5
        if self.hidden():
            if tails and P['hand']:
                i = int(self.R.u('toxc|%s|%d' % (pl, t)) * len(P['hand']))
                c = P['hand'].pop(i)
                self.s['pdisc'].append(c)
                self.note(pl, t, 'Toxic Cloud: tails, you discarded %s.' % self.D.cname(c), 'curse')
            elif tails:
                self.note(pl, t, 'Toxic Cloud: tails, but you had no cards to lose.', 'curse')
            self.announce(t, 'curse', 'Toxic Cloud: %s flipped %s.' % (self.tag(pl), 'tails' if tails else 'heads'))
        elif tails and P['hand']:
            i = int(self.R.u('toxc|%s|%d' % (pl, t)) * len(P['hand']))
            c = P['hand'].pop(i)
            self.s['pdisc'].append(c)
            self.announce(t, 'curse', 'Toxic Cloud: %s flipped tails and discarded %s.' % (self.tag(pl), self.D.cname(c)))
        else:
            self.announce(t, 'curse', 'Toxic Cloud: %s flipped %s.' % (self.tag(pl), 'tails (no cards to lose)' if tails else 'heads'))
        self.push(t + 60, 7, pl, 'tox', {'k': P['tox_tok'], 'pref': data['pref']})

    # ---- finish
    def check_finish(self, pl, t):
        P = self.P(pl)
        if P['finished'] is not None:
            return True
        if P['at'] == self.D.goal and HOKKAIDO in P['unlocked']:
            P['finished'] = t
            P['mode'] = 'done'
            P['act'] = None
            P['plan'] = []
            if pl in self.s['awaiting'] and P['need'] in ('plan',):
                self.s['awaiting'].remove(pl)
            first = self.s['result'] is None
            res = self.s['result']
            if self.s.get('tie_shared') and not first and res['t'] == t and res['winner'] not in (pl, 'tie'):
                self.s['result'] = {'winner': 'tie', 't': t}
                self.announce(t, 'finish', '%s reached Wakkanai with Hokkaido unlocked at %s, on the same train: the race is a '
                                           'shared win.' % (self.tag(pl), fmt_t(t)), pl=pl)
                return True
            if first:
                self.s['result'] = {'winner': pl, 't': t}
            self.announce(t, 'finish', '%s reached Wakkanai with Hokkaido unlocked at %s%s.' % (
                self.tag(pl), fmt_t(t), ' and wins the race' if first else ''), pl=pl)
            return True
        return False

    # -------------------------------------------------------------- validation
    def validate(self, pl, plan, t0):
        """Check a plan as far as it can be checked now. Challenge steps are assumed to succeed."""
        D = self.D
        P = self.P(pl)
        errs, warns = [], []
        if len(plan) > 80:
            return ['Plans are limited to 80 steps.'], []
        at, ready, t = P['at'], max(P['ready'], t0), max(t0, P['ready'])
        U = set(P['unlocked'])
        hand = list(P['hand'])
        passd = P['pass']
        uncertain = False
        first_night = True
        OU = set()                 # prefectures a wait step assumes the opponent will have unlocked
        for n, st in enumerate(plan, 1):
            op = st.get('op') if isinstance(st, dict) else None
            if op in ('ride', 'chal', 'play') and self.night_now(t):
                # executed when play resumes: next morning, after any overrun from tonight
                d = day_of(t) + (1 if t % DAY >= T_END else 0)
                t = d * DAY + T_START + ((P['debt'] + self.late_extra(pl)) if first_night else 0)
                ready = max(ready, t)
                first_night = False
            if op == 'ride':
                err, dep, arr, pa = self.ride_check(pl, st, t, at, ready, U, passd, when_check=not uncertain, hand=hand)
                if err and not (uncertain and dep is not None and 'already left' in err):
                    errs.append('Step %d: %s' % (n, err))
                    break
                if st.get('unlock') is not None:
                    _, plays = self.ride_unlocks(pl, st, at, U, hand)
                    for c, K, _ in plays:
                        if K is not None:
                            U.add(K)
                            hand.remove(c)
                r = D.routes[int(st['r'])]
                passd = pa if r['kind'] == 'sk' else (None if passd and passd.get('t0') is not None else passd)
                at = r['stops'][int(st['a'])]
                t = max(t, arr)
                ready = arr + D.tt.xfer[at]
            elif op == 'chal':
                cid = st.get('c')
                if cid not in D.chals:
                    errs.append('Step %d: unknown challenge.' % n)
                    break
                here = D.pref(at)
                if here in U:
                    errs.append('Step %d: you will already have unlocked %s.' % (n, D.pname(here)))
                    break
                if cid not in self.s['board'] and cid not in P['apprentice']:
                    errs.append('Step %d: "%s" is not on the board.' % (n, D.chals[cid]['name']))
                    break
                if cid in self.s['forbidden'][pl] and cid not in P['apprentice']:
                    errs.append('Step %d: you are blocked from "%s".' % (n, D.chals[cid]['name']))
                    break
                opts = options_at(D, cid, at)
                if cid in P['apprentice'] and cid not in self.s['board']:
                    opts = [(-1, 30, 10, 0.5, 'apprentice')]
                if not any(o[0] == st.get('site', -1) for o in opts):
                    errs.append('Step %d: "%s" cannot be done from %s.' % (n, D.chals[cid]['name'], D.sname(at)))
                    break
                if D.chals[cid].get('needs_card') and not hand:
                    errs.append('Step %d: you need a card to eat.' % n)
                    break
                if not uncertain:
                    o = next(o for o in opts if o[0] == st.get('site', -1))
                    lo, hi = self.day_bounds(t)
                    try:
                        until = min(int(st.get('until') or hi), hi)
                    except (TypeError, ValueError):
                        until = hi
                    e = self.chal_time_check(cid, o, at, t, until, pl)
                    if e:
                        errs.append('Step %d: %s' % (n, e))
                        break
                U.add(here)
                uncertain = True
                passd = None if passd and passd.get('t0') is not None else passd
            elif op == 'play':
                card = st.get('card')
                if card not in hand:
                    errs.append('Step %d: you do not hold %s.' % (n, card))
                    break
                e = self.play_check(pl, st, t, at, U, OU)
                if e:
                    errs.append('Step %d: %s' % (n, e))
                    break
                hand.remove(card)
                ty = D.ctype(card)
                if ty['kind'] == 'sk':
                    passd = self.new_pass(passd, card)
                if ty['kind'] == 'unlock':
                    U.add(D.pref(at))
            elif op == 'wait':
                try:
                    t = max(t, int(st['until']))
                    ready = max(ready, t)
                    q = int(st['opp']) if st.get('opp') is not None else None
                except (KeyError, ValueError, TypeError):
                    errs.append('Step %d: unreadable wait.' % n)
                    break
                if q is not None:
                    if not self.s.get('wait_opp'):
                        errs.append('Step %d: waiting for the opponent is not available in this race.' % n)
                        break
                    if q not in D.prefs:
                        errs.append('Step %d: unknown prefecture.' % n)
                        break
                    OU.add(q)
                    uncertain = True
                passd = None if passd and passd.get('t0') is not None else passd
            else:
                errs.append('Step %d: unknown step.' % n)
                break
        return errs, warns

    # -------------------------------------------------------------- views
    def where(self, pl, t=None):
        P = self.P(pl)
        D = self.D
        a = P['act']
        if P['mode'] == 'ride' and a:
            r = D.routes[a['r']]
            return {'mode': 'ride', 'from': a['from'], 'to': a['to'], 'dep': a['dep'], 'arr': a['arr'], 'name': r['name'],
                    'kind': r['kind'], 'r': a['r'], 'k': a['k'], 'd': a['d'], 'b': a['b'], 'a': a['a']}
        if P['mode'] == 'chal' and a:
            return {'mode': 'chal', 'at': P['at'], 'c': a['c'], 'start': a['start'], 'label': a['label']}
        return {'mode': P['mode'], 'at': P['at']}

    def team_public(self, pl):
        P = self.P(pl)
        if self.hidden():
            d = self._team_public(pl)
            for k in ('hand', 'pass', 'triple'):
                d.pop(k, None)
            return d
        return self._team_public(pl)

    def _team_public(self, pl):
        P = self.P(pl)
        return {'at': P['at'], 'where': self.where(pl), 'unlocked': sorted(P['unlocked']), 'done': P['done'],
                'hand': list(P['hand']), 'finished': P['finished'], 'pass': P['pass'], 'triple': P['triple'],
                'apprentice': list(P['apprentice']), 'forbidden': list(self.s['forbidden'][pl]),
                'trail': P['trail'], 'stats': {'rides': P['rides'], 'chal_n': P['chal_n'], 'chal_ok': P['chal_ok'],
                                               'sk_min': P['sk_min']},
                'awaiting': pl in self.s['awaiting'], 'need': P['need'] if pl in self.s['awaiting'] else None,
                'once': list(P['once']), 'tried': P['tried'], 'debt': P['debt']}

    def public(self):
        s = self.s
        if self.hidden():
            d = self._public()
            d.pop('pdeck_left', None)
            d['hide_hands'] = True
            return d
        return self._public()

    def _public(self):
        s = self.s
        d = {'race': s['race'], 'rules': s['rules'], 'level': s['level'], 'phase': s['phase'], 'now': s['now'],
             'day': s['day'], 'board': list(s['board']), 'deck_left': len(s['cdeck']), 'pdeck_left': len(s['pdeck']),
             'effects': self.effects_seen(), 'mirror': s['mirror'], 'apprentice_on': s['apprentice_on'],
             'teams': {pl: self.team_seen(pl) if self.att_hidden() else self.team_public(pl) for pl in PLAYERS},
             'news': self.news(), 'result': s['result']}
        if s.get('ride_unlock'):
            d['ride_unlock'] = True          # Unlock cards may be played on a train (only present when on, as earlier docs lack it)
        if s.get('sk_stack'):
            d['sk_stack'] = True             # minute Shinkansen cards stack (likewise only when on)
        if s.get('ride_unlock_multi'):
            d['ride_unlock_multi'] = True    # several Unlock cards on one ride (likewise only when on)
        if s.get('ride_late_cards'):
            d['ride_late_cards'] = True      # cards on a train may be played after 20:00 (likewise only when on)
        if s.get('stuck_draw'):
            d['stuck_draw'] = True           # stuck teams draw a private challenge (likewise only when on)
        if s.get('clingy_leave'):
            d['clingy_leave'] = True         # Clingy Lover ends once the other team's ride leaves (likewise only when on)
        if s.get('weave'):
            d['weave'] = True                # the ride-level prefecture rule (likewise only when on)
        if s.get('hide_att'):
            d['hide_att'] = True             # neither team is told what the other is attempting (likewise only when on)
        if s.get('live'):
            d['live'] = True                 # attempts unfold and stop for a choice (likewise only when on)
        if s.get('luck_stack'):
            d['luck_stack'] = True           # so do Lucky Charms and Curses of Butterfingers
        if s.get('mult_stack'):
            d['mult_stack'] = True           # reward cards played together add up (likewise only when on)
        if s.get('rev_back'):
            d['rev_back'] = True             # a reversed curse may be reversed again (likewise only when on)
        if s.get('deck3'):
            d['deck3'] = True                # doubled decks: 120 cards, 180 challenges, 16 Anywhere (likewise only when on)
        if s.get('deck2'):
            d['deck2'] = True                # deck rework: 0-card Anywhere, 3-hour cap, 90 challenges (likewise only when on)
        if s.get('wait_opp'):
            d['wait_opp'] = True             # a wait may end when the opponent unlocks a prefecture (likewise only when on)
        if s.get('any_slot'):
            d['any_slot'] = True             # the fifth board slot holds an Anywhere challenge (likewise only when on)
            d['any_left'] = len(s.get('adeck', []))
        return d

    def view(self, pl):
        """Everything pl may know: the public state plus its own plan and decision."""
        P = self.P(pl)
        v = self.public()
        v.update({'me': pl, 't': P['decision_t'], 'need': P['need'] if pl in self.s['awaiting'] else None,
                  'reason': P['reason'], 'plan': P['plan'], 'pick': P['pick'], 'opts': P['opts'], 'ready': P['ready'],
                  'log': P['log'], 'votes_mine': self.s['votes'].get(pl)})
        if self.s.get('live'):
            v['live'], v['last'] = self.lv_view(pl), P.get('last')
            v['shut'], v['srch'] = P.get('shut') or {}, P.get('srch') or {}
        if self.hidden():
            v['teams'][pl].update({'hand': list(P['hand']), 'pass': P['pass'], 'triple': P['triple']})
            if P.get('mults'):
                v['teams'][pl]['mults'] = list(P['mults'])
            if P.get('lucky'):
                v['teams'][pl]['lucky'] = P['lucky']
            if P.get('luckies'):
                v['teams'][pl]['luckies'] = list(P['luckies'])
            for k in ('need', 'awaiting'):
                v['teams'][other(pl)].pop(k, None)
        if self.att_hidden():                # its own attempts it does see
            v['teams'][pl].update(self._team_public(pl))
            v['effects'], v['news'] = self.effects_seen(pl), self.news(pl)
        return v
