"""Deck rework of 18 Nov 2026 (Jeff's request, rule `deck2`, jn-rules-11) -> data/deck2.json, plus the three state files a
mid-race switch loads (build/deck2_extra.json, build/deck2_any.json, build/deck2_tune.json).

1. Anywhere challenges give no cards and average about 3 hours (10 min each way plus attempt/p = 160 min of tries), so a
   real board challenge is normally the better choice; they stay a way out of any prefecture.
2. No board challenge averages more than 3 hours at a typical station: for those that did, only the odds per try (and,
   when odds alone are not enough, the try length) are changed, never the places. "Typical" = the median over every
   station the challenge can be attempted from, with the page's expected-time formula. Sunset, baseball, ferry and
   one-try challenges have no such average and are left alone.
3. 45 more challenges (90 in the deck). 30 are made up for this game; 15 adapt kinds of challenge from earlier Jet Lag
   seasons, written from memory and not checked against the episodes (source field says which). None is tied to a
   specific named place, so none depends on site data that could be wrong; where they can be done is a kind of station
   (any, towns, rural, coastal, Shinkansen), as for the show's generic challenges.
"""
import json, os, sys, statistics, hashlib, copy

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'engine'))
from game import Data, options_at  # noqa: E402

CAP = 180          # minutes, Jeff's choice
TUNE_TO = 170      # retuned challenges land a little under the cap
D = Data(ROOT)


def exp_mins(c, o, s):
    """Expected minutes from arriving at station s to being back (page's expectMins)."""
    site, access, att, p, _ = o
    r = c['retry']
    if r == 'garden':
        return 2 * access + 10 + 0.45 * 6.5 * 6
    if r in ('sunset', 'game'):
        return None
    if r == 'per_train':
        att = max(3, round(60 / max(0.5, D.sk_tph[s])))
    if r == 'office':
        return 2 * access + att
    wait = int(r.split()[1]) if r.startswith(('wait', 'new_place')) else 0
    if r in ('once', 'new_station', 'once_here'):
        return 2 * access + att
    return 2 * access + att + (1 / max(p, 0.01) - 1) * (att + wait)


def median_exp(c):
    D.chals['__t'] = c
    D._site_idx.pop('__t', None)
    vals = []
    for s in range(len(D.st)):
        for o in options_at(D, '__t', s):
            e = exp_mins(c, o, s)
            if e is not None:
                vals.append(e)
    del D.chals['__t']
    D._site_idx.pop('__t', None)
    return (statistics.median(vals) if vals else None), len(vals)


# ---------------------------------------------------------------- 2. retune
def scaled(c, f, g):
    """odds x f (capped 0.95), try length x g, for the challenge and its 'also' blocks."""
    c = copy.deepcopy(c)
    c['p'] = round(min(0.95, max(c['p'], c['p'] * f)), 3)
    c['attempt'] = max(1, int(round(c['attempt'] * g)))
    for k in ('also', 'also2'):
        b = c['where'].get(k)
        if b and 'p' in b:
            b['p'] = round(min(0.95, max(b['p'], b['p'] * f)), 3)
        if b and 'attempt' in b:
            b['attempt'] = max(1, int(round(b['attempt'] * g)))
    return c


tune, tune_log = {}, []
for cid, c in sorted(D.chals.items()):
    if c.get('slot') == 'any':
        continue
    m0, n = median_exp(c)
    if m0 is None or m0 <= CAP:
        continue
    best = None
    for g in (1.0, 0.85, 0.7, 0.6, 0.5):
        f = 1.0
        while f < 12:
            t = scaled(c, f, g)
            m, _ = median_exp(t)
            if m <= TUNE_TO:
                best = (t, m, f, g)
                break
            f *= 1.05
        if best:
            break
    assert best, cid
    t, m, f, g = best
    ent = {'p': t['p'], 'attempt': t['attempt']}
    if t['where'] != c['where']:
        ent['where'] = t['where']
    tune[cid] = ent
    tune_log.append((cid, c['name'], round(m0), round(m), c['p'], t['p'], c['attempt'], t['attempt']))

# ---------------------------------------------------------------- 1. Anywhere
anyc = []
for c in json.load(open(os.path.join(ROOT, 'data', 'any_chals.json')))['challenges']:
    c = dict(c)
    c['reward'] = 0
    c['attempt'] = int(round(c['p'] * 160))
    assert abs(c['attempt'] / c['p'] - 160) < 1, c['id']
    anyc.append(c)

# ---------------------------------------------------------------- 3. new challenges
X = []
MADE = 'made up for this game (18 Nov 2026)'
JL = 'adapted from a kind of challenge in earlier Jet Lag seasons, written from memory; not checked against the episodes'


def ch(cid, name, text, reward, where, attempt, p, retry='wait 0', src=MADE, water=False):
    c = dict(id=cid, name=name, text=text, reward=reward, where=where, attempt=attempt, p=p, retry=retry, source=src)
    if water:
        c['water'] = True
    X.append(c)


ANY = lambda a: {'kind': 'any', 'access': a}                                  # noqa: E731
URB = lambda a, u: {'kind': 'urban', 'access': a, 'min_u': u}                 # noqa: E731
RUR = lambda a, u: {'kind': 'rural', 'access': a, 'max_u': u}                 # noqa: E731
CST = lambda a: {'kind': 'coastal', 'access': a}                              # noqa: E731
SKS = lambda a: {'kind': 'sk', 'access': a}                                   # noqa: E731

ch('x_sento', 'Soak in a Public Bath', 'Find a sentō or onsen open to the public right now and soak for 15 minutes. It must '
   'have a noren curtain over the entrance.', 2, ANY(25), 30, 0.5, 'wait 15', water=True)
ch('x_kitkat', 'Find a Regional Kit Kat', 'Buy a Kit Kat flavour sold only in this region. Station souvenir shops are a good '
   'bet; convenience stores rarely are.', 2, URB(10, 8), 20, 0.35, 'new_place 10')
ch('x_manhole', 'Photograph a Decorated Manhole Cover', 'Find a manhole cover with this town\'s own picture cast into it '
   'and photograph it, feet in frame.', 1, ANY(10), 15, 0.4)
ch('x_goshuin', 'Get a Goshuin', 'Have a shrine or temple write its seal into a goshuin book for you. Offices keep short '
   'hours and some only stamp on certain days.', 2, ANY(20), 20, 0.45, 'wait 20')
ch('x_torii', 'Walk Through 100 Torii', 'Walk a path of at least 100 torii gates, counting them out loud. Lose count and you '
   'start again at the next shrine.', 3, ANY(30), 40, 0.5, 'new_place 30')
ch('x_lighthouse', 'Touch a Lighthouse', 'Walk, bus or taxi to a lighthouse and touch its wall.', 2, CST(40), 20, 0.8)
ch('x_ekiben', 'Eat an Ekiben on a Moving Train', 'Buy an ekiben at this station and finish it on a train before it reaches '
   'the next stop. Popular boxes sell out.', 2, SKS(0), 45, 0.6)
ch('x_karaoke', 'Score 90 at Karaoke', 'Book a karaoke room and score at least 90 on the machine\'s scoring. Any song.', 2,
   URB(10, 10), 20, 0.25)
ch('x_crane', 'Win a Prize from a Crane Game', 'Win anything from a UFO catcher at a game centre. Budget is your own '
   'problem.', 2, URB(10, 8), 15, 0.15)
ch('x_vending7', 'Find Seven Colours of Vending Machine', 'Photograph vending machines painted in seven different main '
   'colours.', 1, ANY(0), 20, 0.3)
ch('x_rivers', 'Cross Three Rivers on Foot', 'Walk across three different named rivers or streams. Signs on the bridges '
   'count as proof.', 1, ANY(15), 30, 0.7)
ch('x_koi', 'Feed the Koi', 'Find a pond with koi at a shrine, temple or garden and feed them with food sold there.', 2,
   ANY(25), 15, 0.4, 'wait 15', water=True)
ch('x_sake', 'Visit a Sake Brewery', 'Find a sake brewery that takes visitors today and taste from it (the driver of the '
   'team drinks water).', 3, ANY(35), 30, 0.45, 'new_place 30')
ch('x_matcha', 'Drink Matcha Whisked in Front of You', 'Find a tea house where the matcha is whisked at your table, and '
   'drink it in the proper three and a half sips.', 2, ANY(20), 25, 0.4, 'new_place 20')
ch('x_lookout', 'Climb to the Highest Point in Town', 'Reach the highest point you can get to on foot or by public lift '
   'within the town, and photograph the station from there.', 2, ANY(30), 40, 0.7)
ch('x_tunnel', 'Walk Through an Old Tunnel', 'Walk the full length of a disused railway or road tunnel open to walkers.',
   3, RUR(40, 3), 20, 0.4, 'new_place 20')
ch('x_waterfall', 'Stand in the Spray of a Waterfall', 'Reach a waterfall and stand close enough to get wet.', 3,
   RUR(40, 4), 15, 0.5, 'new_place 30', water=True)
ch('x_shells', 'Collect Five Different Shells', 'Find five kinds of shell on one beach and lay them out for a photo; put them '
   'back.', 2, CST(20), 30, 0.45, water=True)
ch('x_ferris', 'Ride a Ferris Wheel', 'Ride a full turn of a Ferris wheel. Many sit on top of shopping centres.', 2,
   URB(20, 15), 20, 0.6, 'wait 10')
ch('x_recommend', 'Eat a Stranger\'s Recommendation', 'Ask someone local where to eat, go there and order what they told '
   'you to.', 1, ANY(10), 40, 0.6)
ch('x_crane_fold', 'Fold a Crane a Local Approves Of', 'Fold an origami crane and get a local to say it is good. Paper from '
   'any source.', 1, ANY(10), 20, 0.35, 'wait 10')
ch('x_bonsai', 'Find a Bonsai Older Than You', 'Find a bonsai whose owner or label says it is older than the youngest '
   'player.', 2, ANY(20), 25, 0.3, 'new_place 15')
ch('x_livery', 'Spot a Train in Special Livery', 'Photograph a train wrapped in a special livery (an anime, a mascot, an '
   'anniversary) at this station.', 2, ANY(0), 30, 0.2)
ch('x_onigiri', 'Guess Three Onigiri Fillings', 'One player buys three onigiri with the labels hidden; the other names all '
   'three fillings by taste.', 1, URB(10, 5), 20, 0.3, 'wait 10')
ch('x_jizo', 'Find Six Jizō in a Row', 'Find a row of six Jizō statues (roku Jizō), often at a temple gate or a crossroads, '
   'and bow to each.', 2, ANY(20), 20, 0.3, 'new_place 20')
ch('x_cape', 'Stand at the Tip of a Cape', 'Reach a cape or headland and stand at its seaward end.', 3, CST(50), 15, 0.9)
ch('x_bell', 'Hear a Temple Bell', 'Be at a temple when its big bell is struck (by a monk, or by you where visitors may).',
   2, ANY(15), 30, 0.3)
ch('x_bridge', 'Cross a Suspension Bridge', 'Walk across a pedestrian suspension bridge over a gorge or river.', 3,
   RUR(45, 3), 15, 0.5, 'new_place 30')
ch('x_craft', 'Make Something at a Craft Workshop', 'Join a hands-on workshop of a local craft (pottery, washi, indigo, '
   'glass) and leave with what you made.', 3, ANY(30), 60, 0.6, 'new_place 30')
ch('x_tanuki', 'Find a Tanuki Wearing a Hat', 'Find a tanuki statue wearing a straw hat and give it a pat.', 1, ANY(10), 20,
   0.3)

ch('j_bottle', 'Land a Bottle Flip', 'Flip a half-full plastic bottle so that it lands upright.', 1, ANY(0), 5, 0.1, src=JL)
ch('j_spicy', 'Finish the Spiciest Dish on the Menu', 'Order the spiciest dish a restaurant offers and finish it without '
   'drinking anything until the plate is empty.', 2, URB(15, 5), 30, 0.5, 'new_place 15', src=JL)
ch('j_juggle', 'Juggle for 30 Seconds', 'Juggle three objects for 30 seconds without a drop.', 2, ANY(0), 10, 0.1, src=JL)
ch('j_bin', 'Throw Into a Bin from 10 Metres', 'Throw a ball of paper into a bin from 10 metres away (then pick it up).', 1,
   ANY(5), 5, 0.06, src=JL)
ch('j_crowd', 'Get Five Strangers in One Photo', 'Get five strangers to pose together with you in one photo.', 2,
   URB(10, 8), 20, 0.25, src=JL)
ch('j_top', 'Reach the Top Floor of the Tallest Building in Sight', 'Pick the tallest building you can see from the station '
   'and get to its highest floor open to the public.', 2, URB(20, 10), 20, 0.7, src=JL)
ch('j_quiz', 'Pass a Quiz About This Prefecture', 'The other team writes five questions about this prefecture; get four '
   'right. One try.', 2, ANY(0), 10, 0.35, 'once', src=JL)
ch('j_handstand', 'Hold a Handstand for 10 Seconds', 'Any surface, any support for the first second only.', 1, ANY(0), 5,
   0.08, src=JL)
ch('j_coins', 'Flip Heads Five Times in a Row', 'One coin, five flips, all heads.', 1, ANY(0), 2, 0.03, src=JL)
ch('j_darts', 'Hit the Bullseye at Darts', 'Find a darts bar or game centre and hit the bullseye.', 2, URB(15, 10), 15, 0.2,
   src=JL)
ch('j_duet', 'Get a Stranger to Sing With You', 'Get a stranger to sing at least one line of a song with you, on camera.', 2,
   URB(0, 5), 20, 0.25, src=JL)
ch('j_summit', 'Hike to a Summit', 'Hike to the top of a named hill or mountain from the nearest trailhead.', 4, RUR(30, 3),
   90, 0.85, src=JL)
ch('j_bowling', 'Bowl a Strike', 'Find a bowling alley and bowl a strike.', 2, URB(15, 10), 10, 0.12, src=JL)
ch('j_rally', 'Keep a Ping-Pong Rally Going for 30 Shots', 'Find a table (game centres and onsen inns have them) and rally '
   '30 shots without a miss.', 2, URB(20, 8), 10, 0.15, src=JL)
ch('j_gestures', 'Order a Meal Using Only Gestures', 'Order a full meal at a restaurant without speaking or writing, and get '
   'what you meant.', 1, URB(10, 5), 45, 0.6, 'wait 15', src=JL)

ids = set(D.chals) | {c['id'] for c in anyc}
assert len({c['id'] for c in X}) == len(X) == 45 and not ({c['id'] for c in X} & ids)
rows = []
for c in X:
    m, n = median_exp(c)
    if not (m is not None and m <= CAP and n >= 100):
        print('OVER', c['id'], m, n)
    rows.append((c['id'], c['reward'], round(m or -1), n))

extra = {c['id']: c for c in X}
tune['_sha'] = hashlib.sha256(json.dumps(tune, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
deck2 = {'version': 1, 'cap_minutes': CAP, 'extra': extra, 'tune': tune, 'any': {'challenges': anyc}}

w = lambda path, obj: open(path, 'w').write(json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True))  # noqa: E731
w(os.path.join(ROOT, 'data', 'deck2.json'), deck2)
w(os.path.join(HERE, 'deck2_extra.json'), extra)
w(os.path.join(HERE, 'deck2_any.json'), {'challenges': anyc})
w(os.path.join(HERE, 'deck2_tune.json'), tune)
print('retuned (median minutes before -> after, p, attempt):')
for r in tune_log:  # noqa
    print('  %-12s %-55s %4d -> %4d   p %s -> %s   att %s -> %s' % r)
print('new challenges (id, cards, median minutes, stations):')
for r in rows:
    print('  %-14s %d %4d %5d' % r)
print('anywhere:', [(c['id'], c['attempt'], c['p']) for c in anyc])
