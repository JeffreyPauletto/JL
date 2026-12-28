"""Public result record for a finished Japanorama race (the page's Results tab and its replay)."""
from game import PLAYERS, NAMES


def unlock_times(g):
    """When each team unlocked each prefecture, from the public news: challenges (chal_ok), Unlock cards (at a station or
    on a train) and the Curse of the Magic Mirror. Returns {pl: [[t, pref, how], ...]}; a prefecture the news does not
    explain (none expected) is listed at the team's finish with how 'other'."""
    D = g.D
    by_name = {g.tag(p): p for p in PLAYERS}        # the race's own names (profiles, 19 Dec 2026)
    names = sorted(((p['en'], p['id']) for p in D.W['prefs']), key=lambda x: -len(x[0]))
    out = {pl: [] for pl in PLAYERS}
    seen = {pl: set() for pl in PLAYERS}

    def add(pl, t, q, how):
        if pl in out and q is not None and q not in seen[pl]:
            seen[pl].add(q)
            out[pl].append([t, q, how])

    def pref_after(text, key):
        i = text.find(key)
        if i < 0:
            return None
        rest = text[i + len(key):]
        return next((q for n, q in names if rest.startswith(n)), None)
    for e in g.s['public']:
        k, txt = e['kind'], e['text']
        if k == 'chal_ok':
            add(e.get('pl'), e['t'], e.get('pref'), 'challenge')
        elif k == 'card' and 'unlocked ' in txt:
            add(e.get('pl'), e['t'], pref_after(txt, 'unlocked '), 'train card' if 'on the train' in txt else 'card')
        elif k == 'curse' and 'Magic Mirror:' in txt and ' also unlocks ' in txt:
            who = txt.split('Magic Mirror: ', 1)[1].split(' also unlocks ', 1)[0]
            add(by_name.get(who), e['t'], pref_after(txt, ' also unlocks '), 'mirror')
    for pl in PLAYERS:
        P = g.P(pl)
        for q in P['unlocked']:
            if q not in seen[pl]:
                add(pl, P['finished'] if P['finished'] is not None else g.s['now'], q, 'other')
    return out


def attempts(g):
    """Challenge attempts per team from the public news: [start, end, challenge id, completed?]."""
    out = {pl: [] for pl in PLAYERS}
    open_ = {}
    for e in g.s['public']:
        pl = e.get('pl')
        if e['kind'] == 'chal_start' and pl in out:
            open_[pl] = [e['t'], None, e.get('cid'), None]
        elif e['kind'] in ('chal_ok', 'chal_fail') and pl in out:
            a = open_.pop(pl, None)
            if a is None or a[2] != e.get('cid'):
                a = [e['t'], None, e.get('cid'), None]
            a[1], a[3] = e['t'], e['kind'] == 'chal_ok'
            out[pl].append(a)
    return out


def ride_paths(trail, routes, tr):
    """Each ride of a trail resolved to timed stops, so the replay never depends on the page's current timetable (route
    ids and trip lists change between data versions: the Tachibana fix renumbered routes, rules 16 added weekend trips).
    trail entries are [t, station, [route, trip, day, board idx, alight idx] or None]; tr(route, day) is the trip list.
    Returns [[name, kind, [[t, station], ...]], ...]: arrival then departure at each intermediate stop."""
    out = []
    for e in trail:
        x = e[2]
        if not x:
            continue
        r, k, d, b, a = x
        R = routes[r]
        base = d * 1440 + tr(R, d)[k]
        pts = []
        for i in range(b, a + 1):
            if i > b:
                pts.append([base + R['arr'][i], R['stops'][i]])
            if i < a:
                pts.append([base + R['dep'][i], R['stops'][i]])
        out.append([R['name'], R['kind'], pts])
    return out


def golden_trains(g):
    """Each Curse of the Golden Carriage in force at the end: who played it on whom, and the train with its departures
    ([time, station], last stop left out), for the achievement about it (28 Dec 2026)."""
    out = []
    for e in g.s['effects']:
        if e['kind'] != 'golden':
            continue
        r, k, d = (int(x) for x in e['trip'])
        R = g.D.routes[r]
        base = d * 1440 + g.D.tt.tr(R, d)[k]
        out.append({'by': e['by'], 'on': e['on'], 'name': R['name'],
                    'stops': [[base + R['dep'][i], R['stops'][i]] for i in range(len(R['stops']) - 1)]})
    return out


def result_doc(g, meta, status=None):
    s = g.s
    teams = {}
    un = unlock_times(g)
    at = attempts(g)
    for pl in PLAYERS:
        P = g.P(pl)
        teams[pl] = {'name': g.tag(pl), 'finished': P['finished'], 'unlocked': list(P['unlocked']),
                     'done': P['done'], 'trail': P['trail'], 'rides': P['rides'], 'chal_n': P['chal_n'],
                     'chal_ok': P['chal_ok'], 'sk_min': P['sk_min'], 'unlocks': un[pl], 'attempts': at[pl],
                     'paths': ride_paths(P['trail'], g.D.routes, g.D.tt.tr)}
    return {'race': s['race'], 'rules': s['rules'], 'level': s['level'], 'status': status or 'finished',
            'result': s['result'], 'teams': teams, 'created': meta.get('created'), 'commit': meta.get('commit'),
            'start': 480, 'end': s['now'], 'v': 3, 'golden': golden_trains(g),
            # every public announcement (what the public doc showed, so picks stay out when hands were secret): the replay's news
            'news': g.public()['news']}
