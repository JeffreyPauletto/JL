#!/usr/bin/env python3
"""How each challenge behaves when an attempt unfolds (rules 25, 29 Dec 2026, Jeff's request) -> data/live.json.

Every challenge played by repeated tries gets one of the engine's kinds (see game.py, "live attempts") and one of the four
ways the rules describe them: P practising, S searching, W waiting, V visiting. The numbers are solved so that the
average time to do a challenge stays what it was under rules 24 (for challenges tied to real places and trains: at the
typical station). Challenges not listed here are done in one go, as before.

  python3 build/live.py            solve, write data/live.json, print old and new average times
"""
import json, os, statistics as st, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'engine'))
import game as G  # noqa: E402

# id: (way, kind, settings). att / w: minutes per try and between tries (default: the challenge's own)
P, S, W, V = 'P', 'S', 'W', 'V'
T = {
 # ---- practising: better with every miss, lost when you leave
 'bullseye': (P, 'prac', {}), 'suikawari': (P, 'prac', {'pl': 'beach'}), 'batting': (P, 'prac', {}), 'water': (P, 'prac', {}),
 'rice': (P, 'prac', {}), 'strawberry': (P, 'prac', {}), 'ropeway': (P, 'prac', {}), 'gassho': (P, 'prac', {}),
 'sushi': (P, 'prac', {}), 'bamboo': (P, 'prac', {}), 'meisho': (P, 'prac', {}), 'smell': (P, 'prac', {}), 'unesco': (P, 'prac', {}),
 'castle': (P, 'prac', {}), 'konbini': (P, 'prac', {}), 'ghibli': (P, 'prac', {}), 'tom': (P, 'prac', {}), 'stone': (P, 'prac', {}),
 'hideseek': (P, 'prac', {}), 'market': (P, 'prac', {}), 'kenzobutsu': (P, 'prac', {}),
 'j_bin': (P, 'prac', {}), 'j_bottle': (P, 'prac', {}), 'j_bowling': (P, 'prac', {'pl': 'bowling'}), 'j_darts': (P, 'prac', {}),
 'j_handstand': (P, 'prac', {}), 'j_juggle': (P, 'prac', {}), 'j_rally': (P, 'prac', {}), 'j_spicy': (P, 'prac', {}),
 'j_gestures': (P, 'prac', {}), 'x_crane': (P, 'prac', {'pl': 'arcade'}), 'x_crane_fold': (P, 'prac', {}),
 'x_karaoke': (P, 'prac', {'pl': 'karaoke'}), 'x_onigiri': (P, 'prac', {}), 'g_benches': (P, 'prac', {}), 'g_gacha': (P, 'prac', {}),
 'g_haiku': (P, 'prac', {}), 'g_hyakkin': (P, 'prac', {}), 'g_kanji': (P, 'prac', {}), 'g_poster': (P, 'prac', {}),
 'g_shogi': (P, 'prac', {}), 'g_taiko': (P, 'prac', {'pl': 'arcade'}), 'g_thumb': (P, 'prac', {}), 'g_zazen': (P, 'prac', {'pl': 'temple+'}),
 'g_mahjong': (P, 'prac', {}), 'n_ninja': (P, 'prac', {}), 'n_manga': (P, 'prac', {}), 'n_dunes': (P, 'prac', {}),
 'n_pagoda': (P, 'prac', {}), 'n_steps': (P, 'prac', {}), 'g_purikura': (P, 'prac', {'pl': 'arcade'}),
 'g_kendama': (P, 'streak', {'K': 3, 'att': 3}),
 # ---- searching: is it here at all? every miss makes that less likely
 'monkey': (S, 'spots', {'att': 20, 'mv': 20}), 'bird': (S, 'spots', {'att': 15, 'w': 0, 'mv': 15}), 'clam': (S, 'spots', {'att': 15, 'mv': 12, 'pl': 'beach'}),
 'deer': (S, 'spots', {'att': 15, 'mv': 20}), 'filming': (S, 'spots', {'att': 10, 'mv': 10}), 'alone': (S, 'spots', {'one': 1}),
 'x_bonsai': (S, 'spots', {'one': 1}), 'x_jizo': (S, 'spots', {'one': 1, 'pl': 'temple', 'tour': 1}), 'x_kitkat': (S, 'spots', {'one': 1}),
 'x_manhole': (S, 'spots', {'att': 8, 'mv': 8}), 'x_matcha': (S, 'spots', {'one': 1}), 'x_recommend': (S, 'spots', {'att': 20, 'mv': 8}),
 'x_tanuki': (S, 'spots', {'att': 10, 'mv': 10}), 'x_tunnel': (S, 'spots', {'one': 1}), 'x_torii': (S, 'spots', {'one': 1}),
 'x_bridge': (S, 'spots', {'one': 1}), 'x_craft': (S, 'spots', {'one': 1}), 'g_akachochin': (S, 'spots', {'att': 10, 'mv': 8}),
 'g_azalea': (S, 'spots', {'one': 1}), 'g_busker': (S, 'spots', {'att': 10, 'mv': 10}), 'g_cosplay': (S, 'spots', {'att': 10, 'mv': 12}),
 'g_curry': (S, 'spots', {'att': 15, 'mv': 6}), 'g_daruma': (S, 'spots', {'one': 1}), 'g_eki_soba': (S, 'spots', {'att': 20, 'mv': 8}),
 'g_engrish': (S, 'spots', {'att': 8, 'mv': 8}), 'g_hanko': (S, 'spots', {'one': 1}), 'g_heron': (S, 'spots', {'att': 10, 'mv': 10}),
 'g_hotsnack': (S, 'spots', {'att': 5, 'mv': 6}), 'g_kakigori': (S, 'spots', {'one': 1}), 'g_kappa': (S, 'spots', {'att': 12, 'mv': 12}),
 'g_kimono': (S, 'spots', {'one': 1}), 'g_kissaten': (S, 'spots', {'one': 1}), 'g_koinobori': (S, 'spots', {'att': 15, 'mv': 15}),
 'g_lookouttower': (S, 'spots', {'att': 12, 'mv': 12}), 'g_manekineko': (S, 'spots', {'att': 10, 'mv': 8}),
 'g_meishi': (S, 'spots', {'att': 10, 'mv': 8}), 'g_mujin': (S, 'spots', {'att': 10, 'mv': 10}), 'g_onsenegg': (S, 'spots', {'one': 1}),
 'g_robot': (S, 'spots', {'one': 1}), 'g_scarecrow': (S, 'spots', {'att': 10, 'mv': 10}), 'g_schooltrip': (S, 'spots', {'att': 10, 'mv': 12}),
 'g_seaweed': (S, 'spots', {'one': 1}), 'g_shiba': (S, 'spots', {'att': 10, 'mv': 10}), 'g_signs': (S, 'spots', {'att': 8, 'mv': 8}),
 'g_skbento': (S, 'spots', {'one': 1}), 'g_snow': (S, 'spots', {'att': 20, 'mv': 20}), 'g_softserve': (S, 'spots', {'one': 1}),
 'g_tachigui': (S, 'spots', {'one': 1}), 'g_toilet': (S, 'spots', {'att': 8, 'mv': 8}), 'g_wagashi': (S, 'spots', {'one': 1}),
 'g_yakitori': (S, 'spots', {'one': 1, 'mv': 8}), 'j_duet': (S, 'spots', {'att': 10, 'mv': 8}), 'j_top': (S, 'spots', {'one': 1, 'mv': 12}),
 'n_ramen': (S, 'spots', {'one': 1}), 'n_seafood': (S, 'spots', {'one': 1}), 'n_oldbridge': (S, 'spots', {'one': 1, 'mv': 5}),
 'a_dialect': (S, 'spots', {'att': 15, 'mv': 10}), 'a_dogclothes': (S, 'spots', {'att': 12, 'mv': 12}),
 'a_fox': (S, 'spots', {'one': 1, 'att': 20, 'mv': 15, 'pl': 'inari', 'tour': 1, 'gen': 1}), 'a_oldest': (S, 'spots', {'att': 20, 'mv': 12}), 'a_phone': (S, 'spots', {'att': 10, 'mv': 12}),
 'a_sent': (S, 'spots', {'att': 20, 'mv': 10}), 'a_shop': (S, 'spots', {'att': 15, 'mv': 12}), 'a_taxi': (S, 'spots', {'att': 20, 'mv': 10}),
 'a_vending': (S, 'spots', {'att': 12, 'mv': 12}),
 # searching for several things: what you have found stays found until you leave
 'cats': (S, 'step', {'K': 4, 'att': 15}), 'a_kanji3': (S, 'step', {'K': 3, 'att': 15}), 'a_konbini3': (S, 'step', {'K': 3, 'att': 15}),
 'a_mascot': (S, 'step', {'K': 2, 'att': 12}), 'a_stamps': (S, 'step', {'K': 5, 'att': 15}), 'a_trade': (S, 'step', {'K': 3, 'att': 15, 'b': .12}),
 'x_rivers': (S, 'step', {'K': 3, 'att': 10}), 'x_shells': (S, 'step', {'K': 5, 'att': 8, 'pl': 'beach'}), 'x_vending7': (S, 'step', {'K': 7, 'att': 6}),
 'g_vendingcount': (S, 'step', {'K': 4, 'att': 6}), 'j_crowd': (S, 'step', {'K': 5, 'att': 6, 'b': .18}),
 # ---- waiting: signs build up, trains come when they come
 'fish': (W, 'step', {'K': 3, 'att': 10, 'b': .35}), 'g_freight': (W, 'step', {'K': 2, 'att': 10, 'b': .3}), 'g_boats': (W, 'step', {'K': 5, 'att': 8}),
 'g_frogs': (W, 'step', {'K': 2, 'att': 6, 'b': .25}), 'n_fuji': (W, 'step', {'K': 3, 'att': 10, 'w': 0, 'b': .4, 's0': [.6, .3, .1]}),
 'x_bell': (W, 'step', {'K': 3, 'att': 10, 'b': .15, 'pl': 'temple'}), 'g_pachinko': (W, 'step', {'K': 3, 'att': 6, 'b': .7}),
 'g_steps': (W, 'step', {'K': 4, 'att': 20}),
 'j_coins': (W, 'streak', {'K': 5, 'att': 1}), 'g_rps': (W, 'streak', {'K': 3, 'att': 4}),
 'views': (W, 'flat', {}), 'g_plate': (W, 'flat', {'att': 5}), 'g_oldcoin': (W, 'flat', {'att': 5}), 'g_sandnames': (W, 'flat', {}),
 'x_ekiben': (W, 'flat', {}), 'sound': (W, 'flat', {}),
 'shinkansen': (W, 'trains', {'m': 'each', 'what': 'sk'}), 'g_skfront': (W, 'trains', {'m': 'each', 'what': 'sk', 'stop': 1}),
 'g_crossing': (W, 'trains', {'m': 'count', 'n': 3, 'what': 'all'}), 'g_melody': (W, 'trains', {'m': 'each', 'what': 'dep'}),
 'x_livery': (W, 'trains', {'m': 'each', 'what': 'all'}), 'g_greencar': (W, 'trains', {'m': 'each', 'what': 'all'}),
 'g_trains5': (W, 'step', {'K': 5, 'att': 8}),
 # ---- visiting: a real place at its real distance, which may be shut
 'x_cape': (V, 'visit', {'pl': 'cape', 'range': (20, 35)}), 'x_lighthouse': (V, 'visit', {'pl': 'lighthouse', 'range': (15, 25)}), 'x_waterfall': (V, 'visit', {'pl': 'waterfall', 'range': (20, 45)}),
 'x_goshuin': (V, 'visit', {'pl': 'temple+', 'range': (15, 45)}), 'x_koi': (V, 'visit', {'pl': 'garden', 'range': (20, 45)}), 'x_lookout': (V, 'visit', {'pl': 'viewpoint', 'range': (30, 50)}),
 'x_ferris': (V, 'visit', {'pl': 'ferris'}), 'x_sake': (V, 'visit', {'pl': 'brewery', 'range': (30, 75), 'gen': 1, 'mv': 25}), 'x_sento': (V, 'visit', {'pl': 'bath', 'range': (30, 45)}),
 'j_summit': (V, 'visit', {'pl': 'peak'}), 'g_ema': (V, 'visit', {'pl': 'shrine+'}), 'g_shakyo': (V, 'visit', {'pl': 'temple+'}),
 'g_postcard': (V, 'visit', {'pl': 'post', 'range': (15, 30)}), 'a_omikuji': (V, 'spots', {'one': 1, 'att': 15, 'mv': 12, 'pl': 'shrine', 'tour': 1, 'gen': 1}), 'g_cliffwalk': (V, 'visit', {'pl': 'cape'}),
 'g_bike': (V, 'visit', {'mv': 12}), 'g_ferryride': (V, 'visit', {'mv': 25, 'att': 60}), 'a_bus': (V, 'visit', {'mv': 15}),
 'n_ashiyu': (V, 'visit', {}), 'n_canal': (V, 'visit', {}), 'n_daibutsu': (V, 'visit', {}), 'n_falls': (V, 'visit', {}), 'n_henro': (V, 'visit', {}),
 'n_kokeshi': (V, 'visit', {}), 'n_kumano': (V, 'visit', {}), 'n_posttown': (V, 'visit', {}), 'n_samurai': (V, 'visit', {}),
 'n_seatorii': (V, 'visit', {}), 'n_shrine': (V, 'visit', {}), 'n_tea': (V, 'visit', {}), 'island': (V, 'visit', {}),
}
ONE_GO = 'scavenger riddle boat garden baseball abandoned sunset dam eatcard mystery dish foodhunt j_quiz g_mountain'.split()


def waits(c):
    r = c['retry']
    return int(r.split()[1]) if r.startswith(('wait', 'new_place')) else 0


def core(att, w, p):
    """Average minutes at the spot under rules 24: tries at a fixed chance."""
    return att + (1 / p - 1) * (att + w)


def solve(f, lo, hi, want, up):
    """x in [lo, hi] with f(x) = want; up: f rises with x."""
    for _ in range(60):
        m = (lo + hi) / 2
        if (f(m) < want) == up:
            lo = m
        else:
            hi = m
    return (lo + hi) / 2


def r4(x):
    return round(x, 4)


def solve_kind(k, o, att0, w0, p0):
    """The engine's numbers for one kind, so that the time at the spot averages what it did."""
    want = core(att0, w0, p0)
    att, w = o.get('att', att0), o.get('w', w0 if 'att' not in o else 0)
    if k == 'flat':
        c = att + w                         # want = att + (1/p - 1) c
        return {'k': 'prac', 'att': att, 'w': w, 'p0': r4(min(.95, c / (want - att + c))), 'g': 0, 'cap': .95}
    if k == 'prac':
        f0, cap = (.5, min(.85, 2.6 * p0)) if p0 < .4 else (.65, .85) if p0 < .55 else (.8, .95)
        par = {'k': 'prac', 'att': att, 'w': w, 'p0': r4(f0 * p0), 'cap': r4(cap)}
        par['g'] = round(solve(lambda g: G.lv_prac_left(dict(par, g=g), 0, 1), 1e-5, 1, want, False), 5)
        return par
    if k in ('step', 'streak'):
        par = {'k': k, 'K': o['K'], 'att': att, 'w': w}
        s0 = o.get('s0') or [1]
        if 's0' in o:
            par['s0'] = s0

        def f(a):
            q = dict(par, a=a, b=o.get('b', 0) * a)
            e = G.lv_looks(q, 1)
            return sum(x * e[i] for i, x in enumerate(s0)) * (att + w) - w
        par['a'] = r4(solve(f, .02, .95, want, False))
        par['b'] = r4(o.get('b', 0) * par['a'])
        return par
    if k == 'spots':
        if o.get('one'):                    # one try per spot settles it: q near 1, the chance that it is there does the work
            mv = o.get('mv', w0 or 10)
            par = {'k': 'spots', 'att': att, 'w': 15, 'q': .92, 'mv': mv}
            par['h'] = r4(solve(lambda h: G.lv_fresh_spot(dict(par, h=h), 1), .05, .97, want, False))
            return par
        par = {'k': 'spots', 'att': att, 'w': w, 'mv': o['mv'], 'h': .6}
        par['q'] = r4(solve(lambda q: G.lv_fresh_spot(dict(par, q=q), 1), .02, .95, want, False))
        if par['q'] > .8:                   # nearly always there: the chance of that does the work instead
            par['q'] = .85
            par['h'] = r4(solve(lambda h: G.lv_fresh_spot(dict(par, h=h), 1), .05, .99, want, False))
        return par
    raise ValueError(k)


def main():
    D = G.Data(ROOT)
    g = G.Game.initial(D, G.Rand(b'x' * 32), 'calib', 'medium', 'jn-rules-24')
    out, rep = {}, []
    ids = set(D.chals)
    assert set(T) | set(ONE_GO) == ids, (sorted(ids - set(T) - set(ONE_GO)), sorted((set(T) | set(ONE_GO)) - ids))
    for cid, (way, k, o) in T.items():
        c = D.chals[cid]
        att, w, p, wh = c['attempt'], waits(c), c['p'], c['where']
        acc = wh.get('access') or 0
        if k in ('trains', 'visit'):
            continue
        if o.get('pl'):                    # the walk to the real place takes its own time: the rest of the trip makes up for it
            near = st.median(G.places_near(D, o['pl'], int(i))[0][1] for i in list(D.places['at'][o['pl']])[::9])
            c0 = core(att, w, p)
            want = max(.6 * c0, 2 * acc + c0 - 2 * near)
            p = min(.95, (att + w) / (want - att + att + w)) if want > att else .95
        par = solve_kind(k, o, att, w, p)
        if wh['kind'] == 'sites':
            alt = {}
            for code, b in (('-1', wh.get('also')), ('-2', wh.get('also2'))):
                if b:
                    a2, p2 = b.get('attempt', att), b.get('p', p)
                    alt[code] = {x: y for x, y in solve_kind(k, o, a2, w, p2).items() if par.get(x) != y}
            if alt:
                par['alt'] = alt
        if o.get('pl'):
            par['pl'] = o['pl']
        if o.get('tour'):
            par['tour'] = 1
        if o.get('gen'):
            par['gen'] = 1                 # Anywhere challenges: also where the map knows no such place
        par['way'] = way
        out[cid] = par
        rep.append((cid, way, k, core(att, w, p), 2 * acc + core(att, w, p), ''))
    visits_and_trains(D, g, out, rep)
    json.dump({'version': 1, 'ch': out}, open(os.path.join(ROOT, 'data', 'live.json'), 'w'), ensure_ascii=False, separators=(',', ':'), sort_keys=True)
    print(len(out), 'challenges unfold,', len(ONE_GO), 'in one go;', os.path.getsize(os.path.join(ROOT, 'data', 'live.json')), 'bytes')
    return D, g, out, rep


def visits_and_trains(D, g, out, rep):
    """Challenges tied to real places and trains: solved so that the typical station's average stays what it was."""
    for cid, (way, k, o) in T.items():
        c = D.chals[cid]
        att, w, p, wh = c['attempt'], waits(c), c['p'], c['where']
        acc = wh.get('access') or 0
        if k == 'trains':
            par = {'k': 'trains', 'm': o['m'], 'what': o['what'], 'att': 1, 'w': 0, 'way': way}
            if 'n' in o:
                par['n'] = o['n']
            if 'stop' in o:
                par['stop'] = 1
            sts = [i for i in range(len(D.st)) if G.generic_ok(D, wh, i) and len(G.lv_calls(D, i, o['what'], 0)[1]) >= 12][::7 if o['what'] != 'sk' else 1]
            ts = [8 * 60 + 30 + 75 * i for i in range(8)]

            def f(p_, one=None):
                v = []
                for i in sts:
                    x = [G.lv_trains_left(D, dict(par, p=p_), i, t, 1) for t in ts]
                    x = [y[0] for y in x if y]
                    if x:
                        a = core(max(3, round(60 / max(.5, D.sk_tph[i]))), 0, p) if c['retry'] == 'per_train' else core(att, w, p)
                        v.append(st.mean(x) / a)
                return st.median(v)
            if o['m'] == 'each':
                par['p'] = r4(solve(f, .02, .9, 1, False))
            old = core(att, w, p) if c['retry'] != 'per_train' else 0
            rep.append((cid, way, k, old, 2 * acc + old, 'typical x%.2f' % f(par.get('p', 1))))
            out[cid] = par
        elif k == 'visit':
            want = 2 * acc + core(att, w, p)
            par = {'k': 'visit', 'att': o.get('att', att), 'w': 0, 'way': way}
            if o.get('mv'):
                par['mv'] = o['mv']
            if not o.get('pl'):                    # named sites (or a place the map does not name): the same trip as before
                near = [(acc, False, [], '', '')]

                def f(h):
                    return acc + G.lv_visit_left(dict(par, h=[h, h]), 1, near, 0, (), acc)
                h = r4(solve(f, .2, .97, want, False))
                par['h'] = [h, h]
                rep.append((cid, way, k, core(att, w, p), want, 'x%.2f' % (f(h) / want)))
            else:
                par['pl'] = o['pl']
                if o.get('gen'):
                    par['gen'] = 1                 # the map does not know them all: elsewhere the team finds one by asking
                sts = sorted(int(x) for x in D.places['at'].get(o['pl'], {}))
                sts = sts[::max(1, len(sts) // 160)]
                if not sts:
                    print('  no places yet for', cid)
                    continue

                def f(h, a):
                    q = dict(par, att=int(a + .5), h=[h, min(.95, h * 1.5)])
                    v = []
                    for i in sts:
                        near, j = G.lv_near(D, q, -11, 0, '', i)
                        v.append(near[j][0] + G.lv_visit_left(q, 1, near, j, (), near[j][0]))
                    return st.median(v)
                lo, hi = o.get('range', (max(5, att * .6), max(20, att * 1.6)))
                a = solve(lambda a: f(.62, a), lo, hi, want, True)
                par['att'] = int(a + .5)
                h = solve(lambda h: f(h, par['att']), .45, .92, want, False)
                par['h'] = [round(h, 3), round(min(.95, h * 1.5), 3)]
                rep.append((cid, way, k, core(att, w, p), want, 'typical x%.2f, %d stations' % (f(h, par['att']) / want, len(D.places['at'][o['pl']]))))
            out[cid] = par


if __name__ == '__main__':
    D, g, out, rep = main()
    for x in rep:
        q = out[x[0]]
        print('%-13s %s %-7s old %4.0f/%4.0f %s %s' % (x[0], x[1], x[2], x[3], x[4], x[5], {a: b for a, b in q.items() if a not in ('k', 'way')}))
