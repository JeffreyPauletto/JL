"""RAPTOR journey planner over the modelled timetable, with the Japanorama prefecture rule.

Times are absolute minutes from the start of game day 0 (00:00). The timetable repeats every day, except that a route
may carry a second trip list for weekends and holidays (`tx.we`, from jn-rules-16 data); Timetable.tr(r, day) picks it.
A ride may cross only unlocked prefectures, plus one new prefecture that it then stays in; once a team is in a
locked prefecture it can only travel inside it. Shinkansen legs need a pass (sk=True) and may be barred from
some prefectures (Curse of German Engineering).
"""
import json, os, bisect, collections, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DAY = 1440
DAY0 = datetime.date(2026, 5, 20)          # game day 0 is Wednesday 20 May 2026
# Japanese public holidays 2026-2027 (incl. substitute holidays) and JR's year-end/new-year days, which run the
# Saturday/holiday timetable.
HOLIDAYS = frozenset(datetime.date.fromisoformat(x) for x in (
    '2026-01-01', '2026-01-02', '2026-01-03', '2026-01-12', '2026-02-11', '2026-02-23', '2026-03-20', '2026-04-29',
    '2026-05-03', '2026-05-04', '2026-05-05', '2026-05-06', '2026-07-20', '2026-08-11', '2026-09-21', '2026-09-22',
    '2026-09-23', '2026-10-12', '2026-11-03', '2026-11-23', '2026-12-30', '2026-12-31', '2027-01-01', '2027-01-02',
    '2027-01-03', '2027-01-11', '2027-02-11', '2027-02-23', '2027-03-21', '2027-03-22', '2027-04-29', '2027-05-03',
    '2027-05-04', '2027-05-05'))


def day_date(d):
    return DAY0 + datetime.timedelta(days=d)


def is_we(d):
    """True when game day d runs JR's Saturday/holiday timetable (Saturday, Sunday or a holiday)."""
    x = day_date(d)
    return x.weekday() >= 5 or x in HOLIDAYS


class Timetable:
    def __init__(self, path=None, world=None):
        T = json.load(open(path or os.path.join(ROOT, 'data', 'timetable.json')))
        self.T = T
        self.routes = T['routes']
        self.xfer = T['xfer']
        W = world or json.load(open(os.path.join(ROOT, 'data', 'world_static.json')))
        self.pref = [s['pref'] for s in W['stations']]
        self.names = [s['en'] for s in W['stations']]
        self.n = len(self.pref)
        self.at = collections.defaultdict(list)          # station -> [(route, stop index)]
        for r in self.routes:
            r['pps'] = [frozenset(p) for p in r['pp']]
            for i, s in enumerate(r['stops']):
                self.at[s].append((r['id'], i))

    def tr(self, r, d):
        """The trip list (first departures, minutes of day) route r runs on game day d."""
        tx = r.get('tx')
        if tx is not None and is_we(d):
            return tx['we']
        return r['trips']

    def trip_times(self, rid, k, day):
        r = self.routes[rid]
        t0 = day * DAY + self.tr(r, day)[k]
        return [t0 + a for a in r['arr']], [t0 + d for d in r['dep']]


def weave_step(tt, r, i, U, sk_ban, K):
    """Rule `weave` (jn-rules-12): may a rider whose ride has so far touched locked prefecture K (None: none yet) travel
    from stop i to stop i+1? A ride may touch at most one locked prefecture and, if it does, must end in it; it may cross
    unlocked prefectures before and after (a line that weaves across a border). Returns (ok, K after)."""
    pp = r['pps'][i]
    if r['kind'] == 'sk' and sk_ban and (pp & sk_ban):
        return False, K
    if U is None:
        return True, K
    lk = pp - U
    if K is not None:
        return not (lk - {K}), K
    if len(lk) > 1:
        return False, K
    return True, (next(iter(lk)) if lk else None)


def ride_ok(tt, r, b, a, U, sk_ban):
    """Whole-ride check under rule `weave`: True if the ride from stop b to stop a is allowed."""
    if U is None:
        return all(weave_step(tt, r, i, U, sk_ban, None)[0] for i in range(b, a))
    p0 = tt.pref[r['stops'][b]]
    K = None if p0 in U else p0
    for i in range(b, a):
        ok, K = weave_step(tt, r, i, U, sk_ban, K)
        if not ok:
            return False
    return K is None or tt.pref[r['stops'][a]] == K


def seg_ok(tt, r, i, U, sk_ban):
    """may a rider on route r travel from stop i to stop i+1?"""
    pp = r['pps'][i]
    if r['kind'] == 'sk' and sk_ban and (pp & sk_ban):
        return False
    if U is None:
        return True
    p0 = tt.pref[r['stops'][i]]
    p1 = tt.pref[r['stops'][i + 1]]
    if p0 in U:
        new = pp - U
        return not new or (len(new) == 1 and p1 in new)
    return pp == {p0}


def plan(tt, src, t0, U=None, sk=False, sk_ban=frozenset(), t_end=None, banned=frozenset(), rounds=8, kinds=None,
         targets=None, board_end=None, init=None):
    """Earliest arrival at every station leaving src at t0. Returns (best, legs_to(station)).
    init: optional start labels for many stations at once (then src is only the station boarded without transfer time);
    legs_to(s, True) then returns (legs, start station)."""
    INF = float('inf')
    day = int(t0 // DAY)
    if init is None:
        best = [INF] * tt.n
        best[src] = t0
        marked = {src}
    else:
        best = list(init)
        marked = {s for s in range(tt.n) if init[s] < INF}
    lab_prev = [best[:]]
    parent = [dict() for _ in range(rounds + 1)]      # round -> station -> (route, trip k, board idx, alight idx, day)
    t_end = t_end if t_end is not None else (day + 1) * DAY + 120
    for k in range(1, rounds + 1):
        prev = lab_prev[-1]
        cur = prev[:]
        q = {}
        for s in marked:
            for rid, i in tt.at[s]:
                if rid not in q or i < q[rid]:
                    q[rid] = i
        marked = set()
        for rid, i0 in q.items():
            r = tt.routes[rid]
            if r['kind'] == 'sk' and not sk:
                continue
            if kinds and r['kind'] not in kinds:
                continue
            TR = {d: tt.tr(r, d) for d in (day, day + 1)}
            stops = r['stops']
            trip = None          # (k, day)
            bi = None
            wv = getattr(tt, 'weave', False) and U is not None
            K = None             # rule weave: the locked prefecture the current trip has touched
            for i in range(i0, len(stops)):
                s = stops[i]
                if trip is not None:
                    tk, td = trip
                    ta = td * DAY + TR[td][tk] + r['arr'][i]
                    if wv and K is not None and tt.pref[s] != K:
                        pass             # cannot end the ride here: it has entered locked K and must end there
                    elif ta <= t_end and ta < cur[s] and ta < best[s]:
                        cur[s] = ta
                        best[s] = ta
                        parent[k][s] = (rid, tk, bi, i, td)
                        marked.add(s)
                # can we board an earlier trip here?
                if i < len(stops) - 1 and prev[s] < INF:
                    ready = prev[s] + (0 if (k == 1 and s == src) else tt.xfer[s])
                    for d in (day, day + 1):
                        trips = TR[d]
                        need = ready - d * DAY - r['dep'][i]
                        j = bisect.bisect_left(trips, need)
                        while j < len(trips) and (rid, j, d) in banned:
                            j += 1
                        if j < len(trips):
                            if board_end is not None and d * DAY + trips[j] + r['dep'][i] > board_end:
                                break
                            cand = (j, d)
                            Kn = None if (not wv or tt.pref[s] in U) else tt.pref[s]
                            if trip is None or d * DAY + trips[j] < trip[1] * DAY + TR[trip[1]][trip[0]] or \
                                    (wv and cand == trip and K is not None and Kn is None):
                                trip = cand
                                bi = i
                                K = Kn
                            break
                if trip is not None and i < len(stops) - 1:
                    if wv:
                        ok, K = weave_step(tt, r, i, U, sk_ban, K)
                        if not ok:
                            trip = None
                            K = None
                    elif not seg_ok(tt, r, i, U, sk_ban):
                        trip = None
        lab_prev.append(cur)
        if not marked:
            break
        if targets and all(best[t] < INF for t in targets):
            pass

    def legs_to(s, with_src=False):
        out = []
        x = s
        k = len(lab_prev) - 1
        while init is not None or x != src:
            # latest round <= k that set x's current label
            kk = None
            for j in range(k, 0, -1):
                if x in parent[j] and lab_prev[j][x] == lab_prev[k][x]:
                    kk = j
                    break
            if kk is None:
                if init is not None and lab_prev[0][x] < INF:
                    break
                return (None, None) if with_src else None
            rid, tk, bi, ai, d = parent[kk][x]
            r = tt.routes[rid]
            dep = d * DAY + tt.tr(r, d)[tk] + r['dep'][bi]
            arr = d * DAY + tt.tr(r, d)[tk] + r['arr'][ai]
            out.append({'route': rid, 'trip': tk, 'day': d, 'from': r['stops'][bi], 'to': r['stops'][ai], 'bi': bi, 'ai': ai,
                        'dep': dep, 'arr': arr, 'kind': r['kind'], 'name': r['name']})
            x = r['stops'][bi]
            k = kk - 1
        out.reverse()
        return (out, x) if with_src else out

    return best, legs_to


def pass_plan(tt, src, t0, U=None, mins=None, board_ok=None, sk_ban=frozenset(), t_end=None, banned=frozenset(), rounds=8,
              board_end=None, A=None):
    """Earliest arrivals using ONE Shinkansen journey on a card: local trains, then Shinkansen (changes between Shinkansen
    trains allowed; at most one change when the card has a minute limit), then local trains.
    mins: minutes allowed from first Shinkansen departure to last arrival (None = no limit); board_ok(prefecture) says where
    the card may be boarded. Returns (best, legs_to). Mirrors passSearch in the page."""
    INF = float('inf')
    day = int(t0 // DAY)
    kw = dict(U=U, t_end=t_end, banned=banned, rounds=rounds, board_end=board_end)
    bestA, legsA = A or plan(tt, src, t0, **kw)
    tE = t_end if t_end is not None else (day + 1) * DAY + 120
    bE = board_end if board_end is not None else INF
    ok = board_ok or (lambda p: True)
    if not hasattr(tt, 'sk_at'):
        tt.sk_at = {s: [(rid, i) for rid, i in v if tt.routes[rid]['kind'] == 'sk' and i < len(tt.routes[rid]['stops']) - 1]
                    for s, v in tt.at.items()}
        tt.sk_rids = [r['id'] for r in tt.routes if r['kind'] == 'sk']
    if mins:
        bestB = [INF] * tt.n
        parB = {}
        for rid in tt.sk_rids:
            r = tt.routes[rid]
            stops, arr, dep, trips = r['stops'], r['arr'], r['dep'], tt.tr(r, day)
            for i in range(len(stops) - 1):
                X = stops[i]
                if bestA[X] == INF or not ok(tt.pref[X]):
                    continue
                ready = bestA[X] + (0 if X == src else tt.xfer[X])
                for k in range(bisect.bisect_left(trips, ready - day * DAY - dep[i]), len(trips)):
                    d = day * DAY + trips[k] + dep[i]
                    if d > bE:
                        break
                    if (rid, k, day) in banned:
                        continue
                    limit = min(d + mins, tE)
                    wv = getattr(tt, 'weave', False) and U is not None
                    K1 = None if (not wv or tt.pref[X] in U) else tt.pref[X]
                    for j in range(i + 1, len(stops)):
                        if wv:
                            okw, K1 = weave_step(tt, r, j - 1, U, sk_ban, K1)
                            if not okw:
                                break
                        elif not seg_ok(tt, r, j - 1, U, sk_ban):
                            break
                        a = day * DAY + trips[k] + arr[j]
                        if a > limit:
                            break
                        Y = stops[j]
                        if wv and K1 is not None and tt.pref[Y] != K1:
                            continue
                        if a < bestB[Y]:
                            bestB[Y] = a
                            parB[Y] = [(rid, k, i, j)]
                        for r2, i2 in tt.sk_at.get(Y, ()):
                            if r2 == rid:
                                continue
                            q = tt.routes[r2]
                            qtr = tt.tr(q, day)
                            k2 = bisect.bisect_left(qtr, a + tt.xfer[Y] - day * DAY - q['dep'][i2])
                            while k2 < len(qtr) and (r2, k2, day) in banned:
                                k2 += 1
                            if k2 >= len(qtr):
                                continue
                            d2 = day * DAY + qtr[k2] + q['dep'][i2]
                            if d2 > bE or d2 >= limit:
                                continue
                            K2 = None if (not wv or tt.pref[Y] in U) else tt.pref[Y]
                            for j2 in range(i2 + 1, len(q['stops'])):
                                if wv:
                                    okw, K2 = weave_step(tt, q, j2 - 1, U, sk_ban, K2)
                                    if not okw:
                                        break
                                elif not seg_ok(tt, q, j2 - 1, U, sk_ban):
                                    break
                                a2 = day * DAY + qtr[k2] + q['arr'][j2]
                                if a2 > limit:
                                    break
                                Z = q['stops'][j2]
                                if wv and K2 is not None and tt.pref[Z] != K2:
                                    continue
                                if a2 < bestB[Z]:
                                    bestB[Z] = a2
                                    parB[Z] = [(rid, k, i, j), (r2, k2, i2, j2)]

        def legsB(s):
            out = []
            for rid, k, bi, ai in parB.get(s, ()):
                r = tt.routes[rid]
                out.append({'route': rid, 'trip': k, 'day': day, 'from': r['stops'][bi], 'to': r['stops'][ai], 'bi': bi, 'ai': ai,
                            'dep': day * DAY + tt.tr(r, day)[k] + r['dep'][bi], 'arr': day * DAY + tt.tr(r, day)[k] + r['arr'][ai],
                            'kind': r['kind'], 'name': r['name']})
            return out or None
    else:
        initB = [bestA[s] if (bestA[s] < INF and tt.sk_at.get(s) and ok(tt.pref[s])) else INF for s in range(tt.n)]
        bestB, lB = plan(tt, src, t0, sk=True, sk_ban=sk_ban, kinds={'sk'}, init=initB, **kw)

        def legsB(s):
            return lB(s, True)[0]
    initC = [bestB[s] if bestB[s] < bestA[s] else INF for s in range(tt.n)]
    if all(x == INF for x in initC):
        return list(bestA), legsA
    bestC, lC = plan(tt, -1, t0, init=initC, **kw)
    best = [min(a, c) for a, c in zip(bestA, bestC)]

    def legs_to(s):
        if bestA[s] <= bestC[s]:
            return legsA(s)
        lc, y = lC(s, True)
        if lc is None:
            return None
        lb = legsB(y)
        if not lb:
            return None
        la = legsA(lb[0]['from'])
        if la is None:
            return None
        return la + lb + lc

    return best, legs_to


def fmt(t):
    d = int(t // DAY)
    m = int(round(t - d * DAY))
    return 'D%d %02d:%02d' % (d, m // 60, m % 60)
