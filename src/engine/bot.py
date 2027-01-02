"""The Claude bot for Japanorama: three levels. It decides only from its own view (public state plus its own plan)
and the static data, the same information Jeff's page shows him."""
import collections
import heapq
import math
import json
import os

from game import (Rand, DAY, T_START, T_END, LEEWAY, HOKKAIDO, HAND_MAX, VOTES, options_at, sites_in_pref,
                  day_of, sunset, other, pref_fits, lv_total, lv_ps)
from router import plan as rplan, pass_plan
from worldlib import hav

ME = 'claude'
LEVELS = {
    'easy': {'card_v': 10, 'unlock_th': 10 ** 9, 'sk_save': 90, 'curses': False, 'reverse': 0.4, 'board_resp': False,
             'noise': 0.6, 'unlock_cost': 170, 'fail_pen': 120, 'top': 3, 'roam': False},
    'medium': {'card_v': 18, 'unlock_th': 110, 'sk_save': 30, 'curses': True, 'reverse': 1.0, 'board_resp': True,
               'noise': 0.12, 'unlock_cost': 150, 'fail_pen': 110, 'top': 1, 'roam': True},
    'hard': {'card_v': 25, 'unlock_th': 70, 'sk_save': 15, 'curses': True, 'reverse': 1.0, 'board_resp': True,
             'noise': 0.0, 'unlock_cost': 140, 'fail_pen': 100, 'aggr': True, 'top': 1, 'roam': True},
}
PG = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'prefgraph.json')))
HUB = {int(k): v for k, v in PG['hub'].items()}
ADJ = {int(k): {int(q): m for q, m in v.items()} for k, v in PG['adj'].items()}
# with the Shinkansen (rules 15): hub-to-hub minutes riding it, and the Shinkansen minutes a card must cover
ADJ_SK = {int(k): {int(q): tuple(tuple(x) if isinstance(x, list) else x for x in m) for q, m in v.items()}
          for k, v in PG.get('adj_sk', {}).items()}   # (minutes, Shinkansen minutes[, prefectures crossed on the way])
VARY = {'easy': 0.12, 'medium': 0.06, 'hard': 0.03}      # rules 15: per-race spread of the bot's route map (+-)
TIE = {'easy': 60, 'medium': 40, 'hard': 20}             # rules 15: minutes within which near-equal destinations are drawn
SK_FUTURE = 0.3        # rules 15: chance per leg ahead that a Shinkansen card drawn on the way will cover it
SK_CARDS_MAX = 4
_SKP = None


def sk_prefs(D):
    """Prefectures with a Shinkansen station (static data)."""
    global _SKP
    if _SKP is None:
        _SKP = {D.pref(s) for r in D.routes if r['kind'] == 'sk' for s in r['stops']}
    return _SKP


class Ctx:
    def __init__(self, g, level, key):
        level = BASE_LEVEL.get(level, level)
        self.g = g
        self.D = g.D
        self.v = g.view(ME)
        self.L = LEVELS[level]
        self.level = level
        self.R = Rand(key)
        me = self.v['teams'][ME]
        op = self.v['teams'][other(ME)]
        self.me, self.op = me, op
        self.t = self.v['t']
        self.at = me['at']
        self.here = self.D.pref(self.at)
        self.U = set(me['unlocked'])
        self.OU = set(op['unlocked'])
        self.hand = list(me['hand'])
        self.lo = day_of(self.t) * DAY + T_START
        self.hi = day_of(self.t) * DAY + T_END
        self.b2 = bool(g.s.get('bot2'))        # card-smart play (rules 3, or switched on with a logged rules entry)
        self.skmap = bool(g.s.get('bot_skmap'))  # rules 15: Shinkansen cards (held and to come) in the route map
        self.vary = bool(g.s.get('bot_vary'))    # rules 15: a route map that differs a little from race to race
        self.skmids = bool(g.s.get('bot_skmids'))  # rules 19: a Shinkansen leg of the map counts only once the prefectures it crosses are unlocked
        self.skl = self.sk_list(self.hand) if self.skmap else []
        self.Fm = {}
        self.F = self.finish_costs(self.U, layers=self.Fm)

    def u(self, tag):
        return self.R.u('%s|%d|%s' % (tag, self.t, self.at))

    def noisy(self, x, tag):
        n = self.L['noise']
        return x * (1 + n * (self.u(tag) - 0.5) * 2) if n else x

    # ---- strategic map: minutes to finish from each prefecture's hub, with that prefecture unlocked
    def unlock_cost(self, q, U):
        if q in U:
            return 0
        c = self.L['unlock_cost']
        if q in self.OU and any(self.D.ctype(x)['id'] == 'un_opp' for x in self.hand):
            c = 25
        return c

    def edge(self, p, q):
        """Conventional hub-to-hub minutes p -> q; with rule bot_vary, spread by a factor fixed for the whole race (from the
        bot's sealed key), so each race's bot leans to its own routes but never changes its mind from turn to turn."""
        m = ADJ[p][q]
        if self.vary:
            a, b = min(p, q), max(p, q)
            m *= 1 + VARY[self.level] * (self.R.u('vary|%d|%d' % (a, b)) - 0.5) * 2
        return m

    def sk_list(self, hand):
        """The Shinkansen cards the route map may spend: (card, minutes or None, boarding condition or None, cost)."""
        out = []
        for c in hand:
            ty = self.D.ctype(c)
            if ty['kind'] == 'sk':
                out.append((c, ty.get('mins'), ty.get('frm'), self.card_value(c) * 0.5))
        out.sort(key=lambda x: (-(x[1] or 999), x[0]))
        return out[:SK_CARDS_MAX]

    def sk_ok(self, card, p, span):
        """Can this card cover a Shinkansen ride boarded in prefecture p that needs `span` minutes?"""
        _, mins, frm, _ = card
        if mins and span > mins:
            return False
        if frm == 'opp':
            return p in self.OU
        if frm == 'landlocked':
            return bool(self.D.prefs[p]['landlocked'])
        if frm == 'ends_i':
            return self.D.prefs[p]['ends'] == 'i'
        if frm:
            return pref_fits(self.D, frm, p, self.OU)       # rules 23: region and name-ending cards
        return True

    def finish_costs(self, U, layers=None, cards=None):
        """F[q]: minutes to finish standing at q's hub with q unlocked (Sapporo hub to Wakkanai ~330).
        Rule bot_skmap (24 Nov 2026): the map also knows the Shinkansen. Each Shinkansen card held can cover one leg it fits
        (its minutes, where it must be boarded), at half its value; F is computed for every subset of the cards held, so
        a ride that spends a card is scored with what is left (`F_after`). Legs no held card covers count a share
        (SK_FUTURE) of the time a Shinkansen card drawn on the way would save. Without the rule: the plain map."""
        if self.skmap:
            return self.finish_costs_sk(U, layers, self.skl if cards is None else cards)
        F = {HOKKAIDO: 330}
        pq = [(330, HOKKAIDO)]
        while pq:
            f, q = heapq.heappop(pq)
            if f > F.get(q, 1e18):
                continue
            for p, m in ADJ.items():
                if q in m:
                    c = f + (self.edge(p, q) if self.vary else m[q]) + self.unlock_cost(q, U)
                    if c < F.get(p, 1e18):
                        F[p] = c
                        heapq.heappush(pq, (c, p))
        return F

    def finish_costs_sk(self, U, layers, cards):
        n = len(cards)
        FM = {}
        fut = 18          # what the map counts for spending a card drawn later (about half a typical card's value)
        for mask in sorted(range(1 << n), key=lambda m: (bin(m).count('1'), m)):
            F = {HOKKAIDO: 330}
            pq = [(330, HOKKAIDO)]
            # legs that spend a card lead into a layer with fewer cards, already done
            for p, m in ADJ_SK.items():
                for q, v in m.items():
                    mins, span = v[0], v[1]
                    if self.skmids and not all(x in U for x in (v[2] if len(v) > 2 else ())):
                        continue        # e.g. Saitama -> Miyagi on the non-stop Hayabusa crosses Tochigi and Fukushima
                    for i in range(n):
                        if mask >> i & 1 and self.sk_ok(cards[i], p, span) and q in FM[mask ^ (1 << i)]:
                            c = FM[mask ^ (1 << i)][q] + mins + cards[i][3] + self.unlock_cost(q, U)
                            if c < F.get(p, 1e18):
                                F[p] = c
                                heapq.heappush(pq, (c, p))
            while pq:
                f, q = heapq.heappop(pq)
                if f > F.get(q, 1e18):
                    continue
                for p, m in ADJ.items():
                    if q in m:
                        e = self.edge(p, q)
                        sk = ADJ_SK.get(p, {}).get(q)
                        if sk and self.skmids and not all(x in U for x in (sk[2] if len(sk) > 2 else ())):
                            sk = None
                        if sk:
                            e -= SK_FUTURE * max(0, e - sk[0] - fut)     # a card drawn on the way may cover this leg
                        c = f + e + self.unlock_cost(q, U)
                        if c < F.get(p, 1e18):
                            F[p] = c
                            heapq.heappush(pq, (c, p))
            FM[mask] = F
        if layers is not None:
            layers.update(FM)
        return FM[(1 << n) - 1]

    def F_after(self, q, spent=None):
        """F[q] once the Shinkansen card(s) `spent` (a card, a tuple of cards, or None) are gone."""
        if not self.skmap or not spent:
            return self.F.get(q, 1e6)
        spent = set(spent) if isinstance(spent, tuple) else {spent}
        mask = 0
        for i, c in enumerate(self.skl):
            if c[0] not in spent:
                mask |= 1 << i
        return self.Fm.get(mask, self.F).get(q, 1e6)

    def hub_gap(self, s):
        q = self.D.pref(s)
        h = HUB.get(q)
        if h is None:
            return 0
        return hav((self.D.st[s]['lat'], self.D.st[s]['lon']), (self.D.st[h]['lat'], self.D.st[h]['lon'])) / 45 * 60

    # ---- card values
    def card_value(self, card):
        D = self.D
        ty = D.ctype(card)
        i = ty['id']
        behind = len(self.OU - self.U) > 0
        base = {'sk30': 25, 'sk45': 35, 'sk60': 45, 'sk_opp': 40 if behind else 22, 'sk_land': 28, 'sk_i': 38,
                'un_any': 130, 'un_opp': 95 if behind else 55, 'un_land': 55, 'un_kanto': 50, 'reverse': 40,
                'triple': 25, 'reshuffle': 30, 'pickpocket': 40, 'burglar': 50, 'forgetful': 30, 'german': 30,
                'toxic': 30, 'funnel': 35, 'mirror': 50, 'apprentice': 30, 'clingy': 15, 'golden': 10, 'divine': 25,
                'forbidden': 35, 'dam': 30,
                # rules 23 (deck3): the new kinds
                'sk15': 12, 'sk90': 60, 'sk_chubu': 34, 'sk_kyushu': 24, 'sk_o': 32, 'un_tohoku': 60, 'un_kyushu': 40,
                'un_kansai': 45, 'un_chubu': 55, 'un_west': 50, 'un_a': 90, 'double': 22, 'lucky': 30, 'butter': 30,
                'late': 35, 'lostticket': 30}.get(i, 20)
        if not self.L['curses'] and ty['kind'] == 'curse':
            base *= 0.5
        return base

    # ---- challenge options
    def chal_cost(self, cid, o, s, ta, end):
        """(cost, success prob, minutes needed, until) for attempting cid via option o at station s, arriving ta."""
        D, L = self.D, self.L
        c = D.chals[cid]
        par = self.g.lv_par(cid, o[0])
        if par:
            return self.live_cost(cid, o, s, ta, end, par)
        site, access, att, p, label = o
        B = end - ta
        r = c['retry']
        if r == 'garden':
            et = 2 * access + 10 + 0.45 * 6.5 * 6
            ps = 1.0
            need = 2 * access + 10
        elif r == 'game':
            gt = self.g.game_time(site, day_of(ta))
            if gt is None or ta + access > gt + 150 or max(ta + access, gt) + att + access > end:
                return None
            et = max(ta + access, gt) - ta + att + access
            ps, need = p, et
        elif r == 'office':
            w = self.g.office_window(cid, site, day_of(ta))
            if w is None:
                return None
            st0 = max(ta + access, w[0])
            if st0 + att > w[1] or st0 + att + access > end:
                return None
            et = st0 - ta + att + access
            ps, need = p, et
        elif r == 'sunset':
            ss = day_of(ta) * DAY + sunset(D.st[s]['lat'], D.st[s]['lon'], day_of(ta))
            if ta + access > ss:
                return None
            et = ss + 5 + access - ta
            ps, need = p, et
            if et > 240:
                return None
        else:
            if r == 'per_train':
                att = max(3, round(60 / max(0.5, D.sk_tph[s])))
            wait = 0
            if r.startswith('wait') or r.startswith('new_place'):
                wait = int(r.split()[1])
            need = 2 * access + att
            if need > B:
                return None
            if r in ('once', 'new_station', 'once_here'):
                ps = p
                et = need
            else:
                cyc = att + wait
                nmax = max(1, int((B - 2 * access + wait) // cyc))
                cap = min(nmax, max(3, int(math.ceil(3.0 / max(p, 0.02)))))
                ps = 1 - (1 - p) ** cap
                eg = att + (1 / max(p, 0.01) - 1) * cyc
                et = 2 * access + min(eg, cap * cyc - wait)
                need = 2 * access + cap * cyc - wait
        if r == 'once_here' and c.get('needs_card'):
            if not self.hand:
                return None
        val = self.card_v_draw(c['reward'])
        if c.get('needs_card'):
            val = -min(self.card_value(x) for x in self.hand) * 0.6
        cost = (ta - self.t) + et + (1 - ps) * L['fail_pen'] - ps * val
        return cost, ps, need, min(end, ta + need)

    def live_cost(self, cid, o, s, ta, end, par):
        """chal_cost for a challenge that unfolds (rules 25): its expected time if played through, and the chance that the day
        is long enough for it."""
        r = self.g.lv_est(ME, cid, o, s, ta) if s == self.at else lv_total(self.D, par, cid, o, s, ta)
        if r is None:
            return None
        et, first = r
        if ta + first > end or s == self.at and not self.g.lv_fits(ME, cid, o, s, ta):
            return None
        cyc = {'visit': 40, 'trains': 15}.get(par['k'], par['att'] + par['w'])
        ps = 1.0 if par['k'] == 'trains' and par['m'] != 'each' else lv_ps((end - ta - first + cyc) / (max(0, et - first) + cyc))
        cost = (ta - self.t) + min(et, end - ta) + (1 - ps) * self.L['fail_pen'] - ps * self.card_v_draw(self.D.chals[cid]['reward'])
        return cost, ps, first, end

    def live_spot(self, cid, q, t):
        """The least expected time for a challenge that unfolds, over the stations of prefecture q where it can be done."""
        D = self.D
        key = ('pmin', cid, q)
        if key not in D._lvc:
            v = [lv_total(D, self.g.lv_par(cid, o[0]), cid, o, s, t) for s in sites_in_pref(D, cid, q) or [] for o in options_at(D, cid, s)]
            D._lvc[key] = min([x[0] for x in v if x], default=None)
        return D._lvc[key]

    def card_v_draw(self, n):
        if n <= 0:
            return 0
        return self.L['card_v'] * (1 + 0.35 * (n - 1))

    def attemptable(self, cid, s):
        me = self.me
        if cid in self.v['teams'][ME]['forbidden'] and cid not in me['apprentice']:
            return False
        if cid in me['once']:
            return False
        c = self.D.chals[cid]
        if c['retry'] == 'new_station' and s in me['tried'].get(cid, []):
            return False
        if c.get('needs_card') and not self.hand:
            return False
        return True

    def best_option_at(self, s, ta, end, board=None):
        best = None
        for cid in (board if board is not None else list(self.v['board'])) + [x for x in self.me['apprentice'] if x not in self.v['board']]:
            if not self.attemptable(cid, s):
                continue
            opts = options_at(self.D, cid, s)
            if cid in self.me['apprentice'] and cid not in self.v['board']:
                c = self.D.chals[cid]
                opts = [(-1, 30, max(10, c['attempt']), c['p'], 'apprentice')]
            for o in opts:
                r = self.chal_cost(cid, o, s, ta, end)
                if r is None:
                    continue
                cost = self.noisy(r[0], 'opt|%s|%d|%d' % (cid, s, o[0]))
                if best is None or cost < best[0]:
                    best = (cost, cid, o, r)
        return best

    def unlock_estimate(self, s):
        """Rough minutes to unlock pref(s) starting at station s (for travel scoring)."""
        D = self.D
        q = D.pref(s)
        best = None
        for cid in self.v['board']:
            if cid in self.me['forbidden']:
                continue
            for o in options_at(D, cid, s):
                r = self.chal_cost(cid, o, s, self.t, self.t + 600)
                if r and (best is None or r[0] < best):
                    best = r[0]
            if self.g.lv_par(cid):
                m = self.live_spot(cid, q, self.t)
                if m is not None and (best is None or 40 + m - self.card_v_draw(D.chals[cid]['reward']) < best):
                    best = 40 + m - self.card_v_draw(D.chals[cid]['reward'])
                continue
            ss = sites_in_pref(D, cid, q)
            if ss:
                c = D.chals[cid]
                est = 40 + 2 * min(x[2] for x in c['where']['sites'] if x[4] == q) + c['attempt'] / max(c['p'], 0.05) * 0.6 \
                    - self.card_v_draw(c['reward'])
                if best is None or est < best:
                    best = est
        if any(self.D.ctype(x)['id'] == 'un_opp' for x in self.hand) and q in self.OU:
            best = min(best if best is not None else 999, 20)
        return best if best is not None else 200


def legs_to_steps(legs):
    return [{'op': 'ride', 'r': l['route'], 'k': l['trip'], 'd': l['day'], 'b': l['bi'], 'a': l['ai']} for l in legs]


def next_morning(t):
    return (day_of(t) + 1) * DAY + T_START


# ---------------------------------------------------------------- decisions
def vote(cx):
    D = cx.D
    board = list(cx.v['board'])
    scores = []
    jeff_here = D.pref(cx.op['at'])
    for cid in board:
        mine = cx.best_option_at(cx.at, cx.t + 60, cx.t + 600, [cid])
        s_me = -mine[0] if mine else -300
        if cx.L.get('aggr'):
            useful_j = any(options_at(D, cid, cx.op['at'])) or bool(sites_in_pref(D, cid, jeff_here))
            s_me -= 40 if useful_j else 0
        scores.append((cx.noisy(s_me + 1000, 'vote|' + cid), cid))
    scores.sort()
    return {'vote': [c for _, c in scores[:min(VOTES, len(board))]]}


def pool_values(cx, cards):
    """Value of each card given the others held: an Unlock card only counts if there is a prefecture ahead it could open,
    and spare copies of anything are worth less."""
    D = cx.D
    fh = cx.F.get(cx.here, 1e6)
    ahead = [q for q in cx.F if q not in cx.U and cx.F[q] < fh + 1]
    room = {'un_opp': sum(1 for q in ahead if q in cx.OU), 'un_land': sum(1 for q in ahead if D.prefs[q]['landlocked']),
            'un_kanto': sum(1 for q in ahead if D.prefs[q].get('kanto')), 'un_any': len(ahead)}
    seen = collections.Counter()
    out = {}
    for c in sorted(cards, key=lambda c: (-cx.card_value(c), c)):
        ty = D.ctype(c)
        i = ty['id']
        v = cx.card_value(c)
        grp = 'sk' if ty['kind'] == 'sk' else i
        k = seen[grp]
        seen[grp] += 1
        if i in room:
            v = v if k < room[i] else 8
        elif grp == 'sk':
            v = v * (1.0 if k < 2 else 0.5)
        elif k >= 1:
            v = v * 0.5
        out[c] = v
    return out


def pick(cx):
    pk = cx.v['pick']
    drawn = pk['drawn']
    n = min(pk['n'], len(drawn))
    if n > 3:                                # several reward cards together (rules 27): weigh the likeliest ones only
        drawn = sorted(drawn, key=lambda c: (-cx.card_value(c), c))[:n + 3]
    if cx.b2:
        best = None
        import itertools
        for keep in itertools.combinations(sorted(drawn), n):
            pv = pool_values(cx, list(cx.hand) + list(keep))
            pool = sorted(pv, key=lambda c: (-pv[c], c))
            tot = sum(pv[c] for c in pool[:HAND_MAX])
            if best is None or tot > best[0]:
                best = (tot, list(keep), pool[HAND_MAX:])
        return {'keep': best[1], 'discard': best[2]}
    keep = sorted(drawn, key=lambda c: -cx.card_value(c))[:n]
    pool = list(cx.hand) + keep
    excess = len(pool) - HAND_MAX
    disc = sorted(pool, key=cx.card_value)[:max(0, excess)]
    return {'keep': keep, 'discard': disc}


def respond(cx):
    D = cx.D
    op = cx.v['opts']
    if op['kind'] == 'curse':
        pd = op['curse']
        big = pd['type'] in ('german', 'clingy', 'toxic', 'funnel', 'mirror', 'burglar', 'pickpocket', 'golden', 'apprentice',
                             'late', 'butter')
        if big and cx.u('rev') < cx.L['reverse']:
            return {'respond': op['cards'][0]}
        return {'respond': None}
    if not cx.L['board_resp']:
        return {'respond': None}
    cid = op['cid']
    jat = cx.op['at']
    jq = D.pref(jat)
    good_for_j = jq not in cx.OU and (any(options_at(D, cid, jat)) or bool(sites_in_pref(D, cid, jq)))
    mine = cx.best_option_at(cx.at, cx.t, cx.hi, [cid]) if cx.here not in cx.U else None
    if not good_for_j:
        return {'respond': None}
    for c in op['cards']:
        ty = D.ctype(c)['id']
        if ty in ('forbidden', 'dam'):
            return {'respond': c}
    for c in op['cards']:
        if D.ctype(c)['id'] == 'divine' and not mine:
            best = None
            for ch in op.get('peek', []):
                r = cx.best_option_at(cx.at, cx.t, cx.hi, [ch]) if cx.here not in cx.U else None
                jgood = any(options_at(D, ch, jat)) or bool(sites_in_pref(D, ch, jq))
                sc = (-(r[0]) if r else -500) - (200 if jgood else 0)
                if best is None or sc > best[0]:
                    best = (sc, ch)
            if best:
                return {'respond': c, 'choose': best[1]}
    return {'respond': None}


def live(cx):
    """A stop in the bot's own attempt (rules 25): carry on, move on, turn to another challenge here, or play an Unlock card."""
    D, g, op = cx.D, cx.g, cx.v['opts']
    left_today = cx.hi - cx.t

    def cost(left):
        ps = lv_ps(left_today / max(1, left))
        return left + (1 - ps) * cx.L['fail_pen'] - ps * cx.card_v_draw(D.chals[op['c']]['reward'])
    ways = ([(cost(op['go']['left']), 0, {'live': 'go'})] if op['go'] else []) + \
        [(cost(m['left']), 1 + i, {'live': 'move', 'to': m['to']}) for i, m in enumerate(op['mv'])]
    if not ways:
        return {'live': 'stop'}
    c0, _, o = min(ways, key=lambda x: x[:2])
    t2 = cx.t + op['bk']
    b = cx.best_option_at(cx.at, t2, cx.hi, [c for c in cx.v['board'] if c != op['c']]) if t2 < cx.hi - 20 else None
    if b and b[1] == op['c']:
        b = None
    unl = [c for c in cx.hand if D.ctype(c)['kind'] == 'unlock' and g.play_check(ME, {'op': 'play', 'card': c}, cx.t) is None]
    if unl and min(c0, b[0] if b else 1e9) > cx.L['unlock_th'] and t2 < cx.hi:
        return {'live': 'stop', 'plan': [{'op': 'play', 'card': min(unl, key=cx.card_value)}]}
    if b and b[0] + 10 < c0:
        st = {'op': 'chal', 'c': b[1], 'site': b[2][0], 'until': int(b[3][3])}
        if D.chals[b[1]].get('needs_card'):
            st['eat'] = min(cx.hand, key=cx.card_value)
        return {'live': 'stop', 'plan': [st]}
    return o


def curse_steps(cx):
    """At most one curse a decision (medium/hard)."""
    if not cx.L['curses']:
        return []
    D = cx.D
    g = cx.g
    t = cx.t
    jq = D.pref(cx.op['at'])
    jhand = cx.op.get('hand')
    secret = jhand is None          # secret hands: the bot never sees or counts Jeff's cards
    for c in cx.hand:
        ty = D.ctype(c)
        if ty['kind'] != 'curse' or ty.get('response'):
            continue
        i = ty['id']
        st = {'op': 'play', 'card': c}
        if secret and i in ('pickpocket', 'forgetful', 'burglar'):
            if day_of(t) < 1:
                continue
        elif secret and i == 'german':
            if jq in (1, 2) or jq not in sk_prefs(D):
                continue
            st['pref'] = jq
        elif i in ('pickpocket', 'forgetful') and jhand:
            pass
        elif i == 'burglar' and jhand:
            st['steal'] = max(jhand, key=cx.card_value)
        elif i == 'apprentice' and jq not in cx.OU:
            pass
        elif i == 'mirror' and jq not in cx.OU and jq not in cx.U and cx.F.get(jq, 1e9) < cx.F.get(cx.here, 1e9):
            pass
        elif i == 'german' and any(D.ctype(x)['kind'] == 'sk' for x in jhand) and jq not in (1, 2):
            st['pref'] = jq
        elif i in ('toxic', 'funnel'):
            nxt = [q for q in ADJ.get(jq, {}) if q not in cx.OU and q != jq]
            if not nxt:
                continue
            # their likely next prefecture: the neighbour nearest the goal
            Fj = cx.finish_costs(cx.OU)
            st['pref'] = min(nxt, key=lambda q: Fj.get(q, 1e9))
            if st['pref'] == jq:
                continue
        elif i == 'clingy' and cx.L.get('aggr') and jq == cx.here and jq in cx.OU and cx.here not in cx.U:
            st['pref'] = jq
        elif i == 'butter' and jq not in cx.OU:
            pass                         # rules 23: Jeff is in a locked prefecture, so a challenge attempt is coming
        elif i == 'late' and t % DAY >= 12 * 60:
            pass                         # rules 23: hits his next morning; played in the afternoon
        elif i == 'lostticket' and day_of(t) >= 1 and jq in sk_prefs(D):
            pass                         # rules 23: he may hold a Shinkansen pass or card here
        else:
            continue
        if g.play_check(ME, st, t) is None:
            return [st]
    return []


def unlock_steps(cx):
    """In a locked prefecture: the best way to unlock it today, or wait for tomorrow."""
    D, g = cx.D, cx.g
    t = max(cx.t, cx.me.get('ready_t', cx.t))
    end = cx.hi
    cands = []
    b = cx.best_option_at(cx.at, max(t, cx.v['ready']), end)
    if b:
        cands.append((b[0], cx.at, None, b))
    # other stations in this prefecture reachable today
    if cx.t < end - 30:
        best, legs_to = rplan(D.tt, cx.at, max(cx.t, cx.v['ready']), U=cx.U, t_end=end - 20, rounds=4,
                              banned=frozenset(tuple(x) for x in g.banned_trips(ME)), board_end=cx.hi)
        stations = [s for s in range(len(D.st)) if best[s] < 1e17 and s != cx.at and D.pref(s) == cx.here]
        # site stations for board challenges first, then a sample of others
        sites = set()
        for cid in cx.v['board']:
            ss = sites_in_pref(D, cid, cx.here)
            if ss:
                sites.update(ss)
        pool = [s for s in stations if s in sites]
        others = sorted([s for s in stations if s not in sites], key=lambda s: (best[s], s))[:25] if cx.L['roam'] else []
        for s in pool + others:
            bb = cx.best_option_at(s, best[s] + 3, end)
            if bb:
                cands.append((bb[0], s, legs_to, bb))
    unl = [c for c in cx.hand if D.ctype(c)['kind'] == 'unlock' and g.play_check(ME, {'op': 'play', 'card': c}, cx.t) is None]
    best_c = min(cands, key=lambda x: x[0]) if cands else None
    w = opp_wait_steps(cx, best_c, unl)
    if w:
        return w
    if unl:
        card = min(unl, key=cx.card_value)
        use = best_c is None or best_c[0] - (-cx.card_value(card)) > cx.L['unlock_th'] and best_c[0] > cx.L['unlock_th'] - cx.card_value(card)
        if best_c is None or best_c[0] > cx.L['unlock_th']:
            return [{'op': 'play', 'card': card}]
    if best_c is None:
        rs = [c for c in cx.hand if D.ctype(c)['id'] == 'reshuffle']
        if rs and cx.t < cx.hi - 120:
            return [{'op': 'play', 'card': rs[0]}]
        return [{'op': 'wait', 'until': next_morning(cx.t)}]
    cost, s, legs_to, (c0, cid, o, r) = best_c
    steps = []
    if s != cx.at:
        L = legs_to(s)
        if not L:
            return [{'op': 'wait', 'until': next_morning(cx.t)}]
        steps += legs_to_steps(L)
    # 3x reward
    tri = [c for c in cx.hand if D.ctype(c)['id'] == 'triple']
    add_up = cx.g.s.get('mult_stack')        # rules 27: every reward card that works here counts
    if tri and D.prefs[cx.here]['ends'] == 'e' and (add_up or not cx.me['triple']) and D.chals[cid]['reward'] >= 2:
        steps += [{'op': 'play', 'card': c} for c in (tri if add_up else tri[:1])]
    # rules 23: 2x Reward where it works, and a Lucky Charm before a long-odds attempt
    dbl = [c for c in cx.hand if D.ctype(c).get('mult') and pref_fits(D, D.ctype(c).get('in'), cx.here)]
    if dbl and not any(x.get('op') == 'play' and x['card'] in tri for x in steps) and (add_up or not cx.me['triple']) \
            and D.chals[cid]['reward'] >= 2:
        steps += [{'op': 'play', 'card': c} for c in (dbl if add_up else dbl[:1])]
    luck = [c for c in cx.hand if D.ctype(c)['id'] == 'lucky']
    if luck and not cx.me.get('lucky') and o[3] <= 0.5 and D.chals[cid]['retry'] not in ('garden', 'once_here', 'sunset', 'game'):
        steps.append({'op': 'play', 'card': luck[0]})
        if cx.g.s.get('luck_stack'):         # rules 28: more of them while the odds stay long
            steps += [{'op': 'play', 'card': c} for k, c in enumerate(luck[1:], 1) if o[3] * (1 + 0.5 * k) <= 0.5]
    st = {'op': 'chal', 'c': cid, 'site': o[0], 'until': int(r[3])}
    if D.chals[cid].get('needs_card'):
        st['eat'] = min(cx.hand, key=cx.card_value)
        if add_up:                           # not one it plays first
            gone = [x['card'] for x in steps if x['op'] == 'play']
            left = [c for c in cx.hand if c not in gone]
            if not left and gone:
                left = [steps.pop()['card']]
            if left:
                st['eat'] = min(left, key=cx.card_value)
    steps.append(st)
    return steps


def opp_wait_steps(cx, best_c, unl):
    """flag wait_opp: holding 'Unlock: your opponent's prefecture' while the opponent is publicly attempting a challenge
    in this prefecture, wait for them to unlock it (bounded) and then play the card, when that is cheaper than unlocking.
    With hidden attempts (rules 26) the bot goes by where the opponent is: at a station here, it has to unlock the prefecture
    before it can leave, so it is counted as busy with that, but for no more than two hours after it arrived."""
    D, g = cx.D, cx.g
    if not g.s.get('wait_opp') or unl:
        return None
    card = next((c for c in cx.hand if D.ctype(c)['kind'] == 'unlock' and D.ctype(c)['cond'] == 'opp'), None)
    w = cx.op.get('where') or {}
    hid = g.s.get('hide_att')
    if card is None or w.get('mode') not in (('idle', 'night') if hid else ('chal',)) or D.pref(w.get('at', -1)) != cx.here or cx.here in cx.OU:
        return None
    c = D.chals.get(w.get('c'))
    est = int(w.get('start', cx.t)) + int(c['attempt'] if c else 60)
    until = min(cx.hi, int(cx.op['trail'][-1][0]) + 120 if hid else max(est, cx.t) + 30)
    wait_cost = until - cx.t
    if wait_cost <= 0 or wait_cost > 180:
        return None
    if best_c is not None and best_c[0] <= wait_cost + cx.card_value(card):
        return None
    return [{'op': 'wait', 'until': until, 'opp': cx.here}, {'op': 'play', 'card': card}]


def sk_cards(cx):
    """Shinkansen cards playable here: list of (card, minutes limit or None)."""
    D = cx.D
    out = []
    for c in cx.hand:
        ty = D.ctype(c)
        if ty['kind'] != 'sk':
            continue
        frm = ty.get('frm')
        if frm == 'opp' and cx.here not in cx.OU:
            continue
        if frm == 'landlocked' and not D.prefs[cx.here]['landlocked']:
            continue
        if frm == 'ends_i' and D.prefs[cx.here]['ends'] != 'i':
            continue
        if frm and frm not in ('opp', 'landlocked', 'ends_i') and not pref_fits(D, frm, cx.here, cx.OU):
            continue
        out.append((c, ty.get('mins')))
    return out


def sk_span(legs):
    sk = [l for l in legs if l['kind'] == 'sk']
    if not sk:
        return 0, True
    i0 = legs.index(sk[0])
    i1 = legs.index(sk[-1])
    consecutive = all(l['kind'] == 'sk' for l in legs[i0:i1 + 1]) and i0 == 0
    return sk[-1]['arr'] - sk[0]['dep'], consecutive


def sk_stacks(cx):
    """Rule `sk_stack`: sets of two or more minute Shinkansen cards played together (their minutes add up), one per total
    beyond what any single card gives, the cheapest set for each total. Returns [(cards, minutes)]."""
    import itertools
    D = cx.D
    mc = sorted((c for c in cx.hand if D.ctype(c)['kind'] == 'sk' and D.ctype(c).get('mins')),
                key=lambda c: (cx.card_value(c), c))
    if len(mc) < 2:
        return []
    single = max(D.ctype(c)['mins'] for c in mc)
    best = {}
    for n in range(2, len(mc) + 1):
        for comb in itertools.combinations(mc, n):
            tot = sum(D.ctype(c)['mins'] for c in comb)
            if tot <= single:
                continue
            v = sum(cx.card_value(c) for c in comb)
            if tot not in best or (v, comb) < best[tot]:
                best[tot] = (v, comb)
    return [(best[t][1], t) for t in sorted(best)]


def cards_value(cx, card):
    """Value of a Shinkansen card, or of a stack of them (a tuple)."""
    return sum(cx.card_value(c) for c in card) if isinstance(card, tuple) else cx.card_value(card)


def play_steps(card):
    return [{'op': 'play', 'card': c} for c in (card if isinstance(card, tuple) else (card,))]


def unlock_fits(D, card, K, OU):
    """Can this Unlock card unlock prefecture K? (same conditions as the referee)"""
    cond = D.ctype(card)['cond']
    if cond == 'opp':
        return K in OU
    if cond == 'landlocked':
        return bool(D.prefs[K]['landlocked'])
    if cond == 'kanto':
        return bool(D.prefs[K].get('kanto'))
    if cond and cond != 'any':
        return pref_fits(D, cond, K, OU)         # rules 23: region and name-ending cards
    return True


def ride_card_cost(cx, card):
    """Minutes the bot counts for spending an Unlock card on a train: as at a station (an opponent's-prefecture card
    counts 20, as in unlock_estimate; others no more than the level's threshold for playing one instead of a challenge)."""
    if cx.D.ctype(card)['cond'] == 'opp':
        return 20
    return min(cx.card_value(card), cx.L['unlock_th'])


def chain_cards(cx, T, unl):
    """Distinct Unlock cards for the prefectures in T, cheapest assignment (one card per prefecture), or None."""
    from itertools import permutations
    best = None
    for cs in permutations(unl, len(T)):
        if len(set(cs)) < len(cs) or not all(unlock_fits(cx.D, c, q, cx.OU) for c, q in zip(cs, T)):
            continue
        cost = (sum(ride_card_cost(cx, c) for c in cs), cs)
        if best is None or cost < best:
            best = cost
    return None if best is None else dict(zip(T, best[1]))


def chain_plays(D, L, U, T):
    """The locked prefectures a route enters, in order, as [(leg index, prefecture)], the way the referee times Unlock
    cards (Game.ride_unlocks). Every one must be in T, except that the route may end in one more; all of T must be
    entered. None otherwise."""
    Uc = set(U)
    seq = []
    for j, l in enumerate(L):
        r = D.routes[l['route']]
        for i in range(l['bi'], l['ai']):
            while True:
                new = set(r['pps'][i]) - Uc
                if not new:
                    break
                p1 = D.pref(r['stops'][i + 1])
                K = p1 if new == {p1} else min(new - {p1})
                seq.append((j, K))
                Uc.add(K)
    if seq and seq[-1][1] not in T and seq[-1][0] == len(L) - 1 and seq[-1][1] == D.pref(L[-1]['to']):
        seq.pop()
    if any(q not in T for _, q in seq) or sorted(q for _, q in seq) != sorted(T):
        return None
    return seq


def ride_unlock_best(cx, t0, end, ban, skb, runs):
    """Rule `ride_unlock`: rides that pass through a locked prefecture K, unlocking it with a card as the train gets there,
    and end beyond it. Scored like travel_steps' rides plus the card's cost. Returns (score, steps) or None."""
    D, g = cx.D, cx.g
    goal = D.goal
    unl = sorted(c for c in cx.hand if D.ctype(c)['kind'] == 'unlock')
    if not unl:
        return None
    reach = set()
    for _, _, bb, _ in runs:
        reach.update(D.pref(s) for s in range(len(D.st)) if bb[s] < 1e17)
    Ks = sorted((q for q in reach if q not in cx.U and any(unlock_fits(D, c, q, cx.OU) for c in unl)),
                key=lambda q: (cx.F.get(q, 1e6), q))[:6]
    hand0 = cx.hand
    f_here = cx.F.get(cx.here, 1e6)
    out = None
    # rule bot_chain (jn-rules-19, Jeff's request of 27 Nov 2026): with ride_unlock_multi, also rides that unlock two
    # prefectures with two cards, played in order as the train enters each
    # The second prefecture of a pair is one reachable once the first is unlocked (Kanagawa beyond Shizuoka).
    chain = bool(g.s.get('bot_chain') and g.s.get('ride_unlock_multi') and len(unl) >= 2)
    sets = [(K,) for K in Ks]
    seen_pairs = set()
    try:
        for T in sets:
            asg = chain_cards(cx, T, unl)
            if asg is None:
                continue
            K = T[0]
            card = asg[K]
            ccost = sum(ride_card_cost(cx, asg[q]) for q in T)
            U2 = cx.U | set(T)
            spent = [asg[q] for q in T]
            cx.hand = list(hand0)
            for c in spent:
                cx.hand.remove(c)                              # the cards are spent on the way
            F2 = cx.finish_costs(U2)
            ue = {}
            bU, lU = rplan(D.tt, cx.at, t0, U=U2, t_end=end, rounds=7, banned=ban, board_end=cx.hi)
            kr = [(None, bU, lU)]
            if chain and len(T) == 1:
                reach2 = {D.pref(x) for x in range(len(D.st)) if bU[x] < 1e17}
                K2s = sorted((q for q in reach2 if q not in U2 and any(unlock_fits(D, c, q, cx.OU) for c in unl)),
                             key=lambda q: (cx.F.get(q, 1e6), q))[:4]
                for q in K2s:
                    pr = tuple(sorted((K, q)))
                    if pr not in seen_pairs:
                        seen_pairs.add(pr)
                        sets.append((K, q))
            if cx.b2:
                seen_cfg = set()
                for c in sorted((c for c in cx.hand if D.ctype(c)['kind'] == 'sk'), key=lambda c: (cx.card_value(c), c)):
                    ty = D.ctype(c)
                    cfg = (ty.get('mins'), ty.get('frm'))
                    if cfg in seen_cfg:
                        continue
                    seen_cfg.add(cfg)
                    frm = ty.get('frm')
                    ok = (lambda p: p in cx.OU) if frm == 'opp' else (lambda p: bool(D.prefs[p]['landlocked'])) if frm == 'landlocked' \
                        else (lambda p: D.prefs[p]['ends'] == 'i') if frm == 'ends_i' else (lambda p, f=frm: pref_fits(D, f, p, cx.OU)) if frm else None
                    b1, l1 = pass_plan(D.tt, cx.at, t0, U=U2, mins=ty.get('mins'), board_ok=ok, sk_ban=skb, t_end=end, rounds=7,
                                       banned=ban, board_end=cx.hi, A=(bU, lU))
                    kr.append((c, b1, l1))
                if g.s.get('sk_stack'):
                    for stack, tot in sk_stacks(cx):
                        b1, l1 = pass_plan(D.tt, cx.at, t0, U=U2, mins=tot, sk_ban=skb, t_end=end, rounds=7, banned=ban,
                                           board_end=cx.hi, A=(bU, lU))
                        kr.append((stack, b1, l1))
            for skc, bb, lt in kr:
                cand = sorted((s for s in range(len(D.st)) if bb[s] < 1e17 and s != cx.at and
                               (D.pref(s) not in U2 or (s == goal and HOKKAIDO in U2))), key=lambda s: (bb[s], s))
                for s in cand:
                    q = D.pref(s)
                    fin = s == goal and HOKKAIDO in U2
                    if fin:
                        sc = bb[s] - cx.t - 10000 + ccost
                    else:
                        base = bb[s] - cx.t + cx.hub_gap(s) + F2.get(q, 1e6) + ccost
                        if out is not None and base - 60 >= out[0]:
                            continue
                        if s not in ue:
                            ue[s] = cx.unlock_estimate(s)
                        sc = base + ue[s]
                    if out is not None and sc >= out[0]:
                        continue
                    if cx.b2 and not fin and F2.get(q, 1e6) > f_here + 120:
                        continue            # leads away from Wakkanai (the same hold-course rule as without a card)
                    L = lt(s)
                    if not L:
                        continue
                    if skc is not None:
                        if not any(l['kind'] == 'sk' for l in L) or bb[s] + cx.L['sk_save'] + cards_value(cx, skc) * 0.5 > bU[s]:
                            continue
                        if isinstance(skc, tuple) and bb[s] + cards_value(cx, skc) * 0.5 >= min(
                                [kb[s] + cards_value(cx, kc) * 0.5 for kc, kb, _ in kr if kc is not None and not isinstance(kc, tuple)]
                                or [1e18]):
                            continue        # a single card does as well
                    steps = legs_to_steps(L)
                    if len(T) == 1:
                        j = next((n for n, l in enumerate(L) if any(D.routes[l['route']]['pps'][i] - cx.U
                                                                    for i in range(l['bi'], l['ai']))), None)
                        if j is None:
                            continue
                        steps[j]['unlock'] = card
                        e, K2, _ = g.ride_unlock(ME, steps[j], L[j]['from'], cx.U, hand0)
                        if e or K2 != K:
                            continue            # the card would be played somewhere else: an ordinary ride covers that
                    else:
                        per = chain_plays(D, L, cx.U, T)
                        if per is None:
                            continue            # the route does not enter both, in a way the cards can cover
                        for j in sorted(set(jj for jj, _ in per)):
                            cs = [asg[q] for jj, q in per if jj == j]
                            steps[j]['unlock'] = cs if len(cs) > 1 else cs[0]
                        Uc, hc, bad = set(cx.U), list(hand0), False
                        for j, st in enumerate(steps):
                            if 'unlock' in st:
                                e, plays = g.ride_unlocks(ME, st, L[j]['from'], Uc, hc)
                                if e or [q for _, q, _ in plays] != [q for jj, q in per if jj == j]:
                                    bad = True
                                    break
                                for c, q, _ in plays:
                                    Uc.add(q)
                                    hc.remove(c)
                        if bad:
                            continue
                    if skc is not None:
                        steps = play_steps(skc) + steps
                    out = (sc, steps)
    finally:
        cx.hand = hand0
    return out


def travel_steps(cx):
    """Here is unlocked: head for the best next station (usually in a new prefecture toward Wakkanai)."""
    D, g = cx.D, cx.g
    t0 = max(cx.t, cx.v['ready'])
    end = cx.hi + LEEWAY
    if cx.t >= cx.hi - 5:
        return [{'op': 'wait', 'until': next_morning(cx.t)}]
    ban = frozenset(tuple(x) for x in g.banned_trips(ME))
    skb = g.sk_ban(ME)
    best0, lt0 = rplan(D.tt, cx.at, t0, U=cx.U, t_end=end, rounds=7, banned=ban, board_end=cx.hi)
    runs = [(None, None, best0, lt0)]
    if cx.b2:
        seen_cfg = set()
        for c in sorted((c for c in cx.hand if D.ctype(c)['kind'] == 'sk'), key=lambda c: (cx.card_value(c), c)):
            ty = D.ctype(c)
            cfg = (ty.get('mins'), ty.get('frm'))
            if cfg in seen_cfg:
                continue
            seen_cfg.add(cfg)
            frm = ty.get('frm')
            ok = (lambda p: p in cx.OU) if frm == 'opp' else (lambda p: bool(D.prefs[p]['landlocked'])) if frm == 'landlocked' \
                else (lambda p: D.prefs[p]['ends'] == 'i') if frm == 'ends_i' else (lambda p, f=frm: pref_fits(D, f, p, cx.OU)) if frm else None
            b1, l1 = pass_plan(D.tt, cx.at, t0, U=cx.U, mins=ty.get('mins'), board_ok=ok, sk_ban=skb, t_end=end, rounds=7,
                               banned=ban, board_end=cx.hi, A=(best0, lt0))
            runs.append((c, None, b1, l1))
        if g.s.get('sk_stack'):
            for stack, tot in sk_stacks(cx):
                b1, l1 = pass_plan(D.tt, cx.at, t0, U=cx.U, mins=tot, sk_ban=skb, t_end=end, rounds=7, banned=ban,
                                   board_end=cx.hi, A=(best0, lt0))
                runs.append((stack, None, b1, l1))
    else:
        for card, mins in sk_cards(cx):
            b1, l1 = rplan(D.tt, cx.at, t0, U=cx.U, sk=True, sk_ban=skb, t_end=end, rounds=7, banned=ban, board_end=cx.hi)
            runs.append((card, mins, b1, l1))
            break
    goal = D.goal

    def score(s, arr, card=None):
        q = D.pref(s)
        if s == goal and HOKKAIDO in cx.U:
            return arr - cx.t - 10000
        base = arr - cx.t + cx.hub_gap(s)
        if q not in cx.U:
            base += cx.unlock_estimate(s)
        return base + (cx.F_after(q, card) if cx.skmap else cx.F.get(q, 1e6))

    best = None
    pool = []
    for card, mins, bb, lt in runs:
        cand = [s for s in range(len(D.st)) if bb[s] < 1e17 and s != cx.at and
                (D.pref(s) not in cx.U or (s == goal and HOKKAIDO in cx.U))]
        cand.sort(key=lambda s: bb[s])
        for s in cand:
            sc = score(s, bb[s], card)
            if best is None or sc < best[0]:
                if card is not None:
                    L = lt(s)
                    if not L or not any(l['kind'] == 'sk' for l in L):
                        continue
                    span, ok = sk_span(L)
                    if not cx.b2 and (not ok or (mins and span > mins)):
                        continue
                    # only worth a card if it saves enough time over the no-card route (rule bot_skmap: the score already
                    # counts what the card would be worth later on the way, so it only needs to save some time now)
                    if cx.skmap:
                        if bb[s] + cx.L['sk_save'] > best0[s]:
                            continue
                    elif bb[s] + cx.L['sk_save'] + cards_value(cx, card) * 0.5 > best0[s]:
                        continue
                    if isinstance(card, tuple) and bb[s] + cards_value(cx, card) * 0.5 >= min(
                            [rb[s] + cx.card_value(rc) * 0.5 for rc, _, rb, _ in runs if rc is not None and not isinstance(rc, tuple)]
                            or [1e18]):
                        continue        # a single card does as well
                best = (sc, s, card, lt)
            if card is None:
                pool.append((sc, s))
    if cx.L['top'] > 1 and best is not None and best[2] is None and pool:
        # easy: one of the few best destinations, by prefecture
        pool.sort()
        seen, top = set(), []
        for sc, s in pool:
            if D.pref(s) in seen:
                continue
            seen.add(D.pref(s))
            top.append((sc, s))
            if len(top) >= cx.L['top']:
                break
        top = [x for x in top if x[0] < top[0][0] + 240]
        k = int(cx.u('travel') * len(top))
        best = (top[k][0], top[k][1], None, lt0)
    elif cx.vary and best is not None and best[2] is None and pool:
        # rule bot_vary: when other prefectures score nearly as well as the best (within TIE minutes), pick among them at
        # random (sealed bot key), so near-equal choices do not always go the same way
        tie = TIE[cx.level]
        pool.sort()
        seen, top = set(), []
        for sc, s in pool:
            if sc > pool[0][0] + tie:
                break
            if D.pref(s) not in seen:
                seen.add(D.pref(s))
                top.append((sc, s))
        if len(top) > 1:
            k = int(cx.u('tie') * len(top))
            best = (top[k][0], top[k][1], None, lt0)
    if cx.b2 and best is not None and not (best[1] == goal and HOKKAIDO in cx.U) and \
            cx.F.get(D.pref(best[1]), 1e6) > cx.F.get(cx.here, 1e6) + 120:
        best = None        # the only new prefectures in reach today lead away from Wakkanai: hold course instead
    if g.s.get('ride_unlock') and cx.t < cx.hi:
        cb = ride_unlock_best(cx, t0, end, ban, skb, runs)
        if cb is not None and (best is None or cb[0] < best[0]):
            errs, _ = g.validate(ME, cb[1], cx.t)
            if not errs:
                return cb[1]
    if g.s.get('bot_stage') and not (best is not None and best[1] == goal and HOKKAIDO in cx.U):
        st = stage_steps(cx, best, best0, lt0, ban)
        if st is not None:
            return st
    if best is None:
        # no new prefecture reachable today: move toward the frontier if that clearly helps
        here_v = cx.F.get(cx.here, 1e6) + cx.hub_gap(cx.at)
        cand = [s for s in range(len(D.st)) if best0[s] < 1e17 and s != cx.at and D.pref(s) in cx.U]
        if cand:
            s = min(cand, key=lambda s: cx.F.get(D.pref(s), 1e6) + cx.hub_gap(s) + (best0[s] - cx.t) * 0.2)
            if cx.F.get(D.pref(s), 1e6) + cx.hub_gap(s) < here_v - 30:
                best = (0, s, None, lt0)
    if best is None:
        # nothing reachable today: sleep (or wait a little and re-plan)
        if cx.t > cx.hi - 90:
            return [{'op': 'wait', 'until': next_morning(cx.t)}]
        return [{'op': 'wait', 'until': min(cx.hi, cx.t + 60)}]
    sc, s, card, lt = best
    L = lt(s)
    if not L:
        return [{'op': 'wait', 'until': min(cx.hi, cx.t + 60)}]
    steps = []
    if card and any(l['kind'] == 'sk' for l in L):
        steps += play_steps(card)
    steps += legs_to_steps(L)
    return steps


STAGE_MARGIN = 60


def stage_steps(cx, best, best0, lt0, ban):
    """Rules 14 (flag bot_stage): look one night ahead before committing to today's best new prefecture.

    Today's scoring only sees prefectures reachable before the day ends. A late arrival there cannot be unlocked until
    the next morning, so it is compared with ending the day at a station in an unlocked prefecture and crossing into a
    better prefecture first thing tomorrow (j3 and j6: from Niigata to Tadami, Fukushima, at night, then back west to
    Yamagata). Both are valued from tomorrow's 08:00: minutes still to ride, the gap to the prefecture's hub, the unlock
    estimate if not unlocked tonight, and the finish map. Staging wins only by more than STAGE_MARGIN minutes. Returns
    the steps that ride to the staging station (or wait there), or None to keep today's choice."""
    D, g = cx.D, cx.g
    goal = D.goal
    nm = next_morning(cx.t)
    nm_hi = day_of(nm) * DAY + T_END
    INF = float('inf')
    init = [INF] * len(D.st)
    for s in range(len(D.st)):
        if best0[s] < 1e17 and D.pref(s) in cx.U:
            init[s] = nm                   # end today here, start again tomorrow at 08:00
    init[cx.at] = nm
    bb2, lt2 = rplan(D.tt, cx.at, nm, U=cx.U, t_end=nm_hi + LEEWAY, rounds=7, banned=ban, board_end=nm_hi, init=init)
    stage = None
    for s in range(len(D.st)):
        if bb2[s] >= 1e17 or init[s] < INF:
            continue
        q = D.pref(s)
        if q in cx.U and not (s == goal and HOKKAIDO in cx.U):
            continue
        v = bb2[s] - nm + cx.hub_gap(s) + cx.unlock_estimate(s) + cx.F.get(q, 1e6)
        if stage is None or v < stage[0]:
            stage = (v, s)
    if stage is None:
        return None
    if best is not None:
        sc, s, card, _ = best
        q = D.pref(s)
        gap, unl, f = cx.hub_gap(s), cx.unlock_estimate(s), cx.F.get(q, 1e6)
        arr = sc + cx.t - gap - unl - f
        today = gap + f if arr + unl <= cx.hi else gap + unl + f
        if stage[0] >= today - STAGE_MARGIN:
            return None
    legs2, u = lt2(stage[1], True)
    if (u is None or u == cx.at or not legs2) and best is None and cx.g.s.get('bot_nostall') and not (
            cx.g.s.get('bot_stagegoal') and stage[1] == goal and HOKKAIDO in cx.U):
        # rule bot_nostall (rules 19, 27 Nov 2026): staging here only means waiting; with no new prefecture in reach today
        # that wait repeated every day (a bot-vs-bot race stalled in Aomori with Hokkaido unlocked from Day 10 to Day 771).
        # Leave it to the normal move toward the frontier instead.
        # Exception, rule bot_stagegoal (rules 21, 30 Nov 2026; j10: Asahikawa -> Sapporo -> Asahikawa cost 4 h 35 min): when the
        # staging search finds Wakkanai itself (Hokkaido unlocked), waiting at this station for tomorrow's first train IS the move.
        return None
    if u is None or u == cx.at or not legs2:
        if cx.t > cx.hi - 90:
            return [{'op': 'wait', 'until': nm}]
        return [{'op': 'wait', 'until': min(cx.hi, cx.t + 60)}]
    L = lt0(u)
    if not L:
        return None
    return legs_to_steps(L)


def make_plan(cx):
    steps = curse_steps(cx)
    if cx.t >= cx.hi or cx.t < cx.lo:
        return steps + [{'op': 'wait', 'until': next_morning(cx.t) if cx.t >= cx.hi else cx.lo}]
    if cx.here not in cx.U:
        return steps + unlock_steps(cx)
    return steps + travel_steps(cx)


BASE_LEVEL = {'hard_sk60': 'hard'}   # rules 22: the Hard + Shinkansen 60 bot plays exactly as Hard


def turn(g, level, key):
    level = BASE_LEVEL.get(level, level)
    cx = Ctx(g, level, key)
    need = cx.v['need']
    if need == 'vote':
        o = vote(cx)
    elif need == 'pick':
        o = pick(cx)
    elif need == 'respond':
        o = respond(cx)
    elif need == 'live':
        o = live(cx)
        if o.get('plan') and g.validate(ME, o['plan'], cx.t + cx.v['opts']['bk'])[0]:
            o = {'live': cx.v['opts']['best']} if cx.v['opts']['best'] != 'move' else {'live': 'move', 'to': cx.v['opts']['mv'][0]['to']}
    else:
        steps = make_plan(cx)
        errs, _ = g.validate(ME, steps, cx.t)
        if errs:
            # fall back: drop curse steps, then a plain wait
            steps2 = [s for s in steps if not (s.get('op') == 'play' and cx.D.ctype(s['card'])['kind'] == 'curse')]
            errs2, _ = g.validate(ME, steps2, cx.t)
            if errs2:
                steps2 = [{'op': 'wait', 'until': min(cx.hi, cx.t + 30) if cx.t < cx.hi else next_morning(cx.t)}]
            steps = steps2
        o = {'plan': steps}
    o['t'] = cx.t
    return o
