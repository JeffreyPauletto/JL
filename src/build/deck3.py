"""Doubled decks of 18 Dec 2026 (Jeff's request, rule `deck3`, jn-rules-23) -> data/deck3.json.

1. Power-up cards: 60 more (120 in all). 16 new kinds, most of them variants of rules the engine already has
   (Shinkansen cards with other minute limits or boarding prefectures, Unlock cards for regions or name endings, a 2x
   Reward), plus four new mechanics: Lucky Charm, Curse of Butterfingers, Curse of the Late Start and Curse of the
   Lost Ticket. The rest are more copies of existing kinds. The mix of kinds stays near the old one (about a third
   Shinkansen, a quarter Unlock, a sixth utility, a quarter curses).
2. Board challenges: 90 more (180 in all). 69 are tied to a kind of station, as the 45 extras of rules 11 are; 21 are
   tied to real named places, each with the stations they are reached from and a walk/bus/taxi time (`access`) set
   here from the place's distance, written from general knowledge and not checked against timetables. All are made up
   for this game. The 3-hour cap of rules 11 holds: no challenge averages more than 180 minutes at a typical station.
3. Anywhere challenges: 8 more (16 in all), same rules (no cards, any station, about 3 hours on average).
"""
import json, os, sys, statistics, hashlib, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'engine'))
from game import Data, options_at  # noqa: E402

CAP = 180
D = Data(ROOT)
MADE = 'made up for this game (18 Dec 2026)'
PLACES = 'made up for this game (18 Dec 2026); places and access times written from general knowledge, not checked on the ground'

# ---------------------------------------------------------------- 1. power-up cards
def plist(cond):
    out = []
    for p in sorted(D.prefs):
        if p == 47:
            continue
        pr = D.prefs[p]
        if cond.startswith('region:') and pr['region'] in cond[7:].split('|'):
            out.append(pr['en'])
        if cond.startswith('ends_') and pr['ends'] == cond[5:]:
            out.append(pr['en'])
    return ', '.join(out)


SK_UNL = 'ride Shinkansen trains as far as you like.'
TYPES = {
    'sk15': {'id': 'sk15', 'kind': 'sk', 'name': 'Shinkansen: 15 minutes', 'mins': 15,
             'text': 'Ride Shinkansen trains for up to 15 minutes, first departure to last arrival.'},
    'sk90': {'id': 'sk90', 'kind': 'sk', 'name': 'Shinkansen: 90 minutes', 'mins': 90,
             'text': 'Ride Shinkansen trains for up to 90 minutes, first departure to last arrival.'},
    'sk_chubu': {'id': 'sk_chubu', 'kind': 'sk', 'name': 'Shinkansen: unlimited from a Chubu prefecture', 'frm': 'region:Chubu',
                 'text': 'Board in a Chubu prefecture (%s) and %s' % (plist('region:Chubu'), SK_UNL)},
    'sk_kyushu': {'id': 'sk_kyushu', 'kind': 'sk', 'name': 'Shinkansen: unlimited from a Kyushu prefecture', 'frm': 'region:Kyushu',
                  'text': 'Board in a Kyushu prefecture (%s) and %s' % (plist('region:Kyushu'), SK_UNL)},
    'sk_o': {'id': 'sk_o', 'kind': 'sk', 'name': 'Shinkansen: unlimited from a prefecture ending in O', 'frm': 'ends_o',
             'text': 'Board in a prefecture whose name ends in O (%s) and %s' % (plist('ends_o'), SK_UNL)},
    'un_tohoku': {'id': 'un_tohoku', 'kind': 'unlock', 'name': 'Unlock: Tohoku prefecture', 'cond': 'region:Tohoku',
                  'text': 'Unlock the Tohoku prefecture you are in (%s). You get no reward cards.' % plist('region:Tohoku')},
    'un_kyushu': {'id': 'un_kyushu', 'kind': 'unlock', 'name': 'Unlock: Kyushu prefecture', 'cond': 'region:Kyushu',
                  'text': 'Unlock the Kyushu prefecture you are in (%s). You get no reward cards.' % plist('region:Kyushu')},
    'un_kansai': {'id': 'un_kansai', 'kind': 'unlock', 'name': 'Unlock: Kansai prefecture', 'cond': 'region:Kansai',
                  'text': 'Unlock the Kansai prefecture you are in (%s). You get no reward cards.' % plist('region:Kansai')},
    'un_chubu': {'id': 'un_chubu', 'kind': 'unlock', 'name': 'Unlock: Chubu prefecture', 'cond': 'region:Chubu',
                 'text': 'Unlock the Chubu prefecture you are in (%s). You get no reward cards.' % plist('region:Chubu')},
    'un_west': {'id': 'un_west', 'kind': 'unlock', 'name': 'Unlock: Chugoku or Shikoku prefecture', 'cond': 'region:Chugoku|Shikoku',
                'text': 'Unlock the Chugoku or Shikoku prefecture you are in (%s). You get no reward cards.' % plist('region:Chugoku|Shikoku')},
    'un_a': {'id': 'un_a', 'kind': 'unlock', 'name': 'Unlock: prefecture ending in A', 'cond': 'ends_a',
             'text': 'Unlock the prefecture you are in, if its name ends in A (%s). You get no reward cards.' % plist('ends_a')},
    'double': {'id': 'double', 'kind': 'util', 'name': '2x Reward', 'mult': 2, 'in': 'ends_o',
               'where_txt': 'in a prefecture ending in O (%s)' % plist('ends_o'),
               'text': 'Play before a challenge in a prefecture ending in O (%s): draw twice the cards and keep two.' % plist('ends_o')},
    'lucky': {'id': 'lucky', 'kind': 'util', 'name': 'Lucky Charm', 'mult_txt': 'one and a half times',
              'text': 'Play before a challenge: on your next attempt, each try has one and a half times its usual chance (at most 95%).'},
    'butter': {'id': 'butter', 'kind': 'curse', 'name': 'Curse of Butterfingers',
               'text': 'On the other team\'s next challenge attempt, each try has half its usual chance.'},
    'late': {'id': 'late', 'kind': 'curse', 'name': 'Curse of the Late Start',
             'text': 'The other team\'s next day starts an hour late (09:00, or an hour after any overrun from the night before).'},
    'lostticket': {'id': 'lostticket', 'kind': 'curse', 'name': 'Curse of the Lost Ticket',
                   'text': 'The other team loses its Shinkansen pass (a Shinkansen card it has played and not used up). '
                           'If it has none, it discards a random Shinkansen card from its hand.'},
}
# The base "ending in I" text left out Ibaraki, Tochigi, Aichi and Yamaguchi, which the rule (name ends in I) has always
# included: corrected text for races on this deck.
TYPES['sk_i'] = dict(D.ctypes['sk_i'], text='Board in a prefecture whose name ends in I (%s) and %s' % (plist('ends_i'), SK_UNL))
COUNTS = {  # new copies: 19 Shinkansen, 16 Unlock, 9 utility, 16 curses
    'sk15': 4, 'sk90': 3, 'sk_chubu': 2, 'sk_kyushu': 2, 'sk_o': 2, 'sk30': 2, 'sk45': 2, 'sk60': 1, 'sk_land': 1, 'sk_i': 0,
    'un_tohoku': 2, 'un_kyushu': 2, 'un_kansai': 2, 'un_chubu': 2, 'un_west': 2, 'un_a': 1, 'un_opp': 4, 'un_any': 1,
    'reverse': 3, 'reshuffle': 1, 'double': 2, 'lucky': 3,
    'butter': 2, 'late': 2, 'lostticket': 2, 'pickpocket': 1, 'forgetful': 1, 'forbidden': 1, 'german': 1, 'funnel': 1,
    'toxic': 1, 'mirror': 1, 'apprentice': 1, 'divine': 1, 'burglar': 1,
}
for k, v in TYPES.items():
    if k in COUNTS:
        v['n'] = COUNTS[k]
base_n = {}
for c in D.deck_cards:
    k, i = c.split('#')
    base_n[k] = max(base_n.get(k, 0), int(i))
CARDS = []
for k, n in COUNTS.items():
    s0 = base_n.get(k, 0)
    CARDS += ['%s#%d' % (k, s0 + j + 1) for j in range(n)]
assert len(CARDS) == 60, len(CARDS)
assert len(set(CARDS) | set(D.deck_cards)) == 120

# ---------------------------------------------------------------- 2. challenges
def fold(x):
    return ''.join(c for c in unicodedata.normalize('NFD', x) if unicodedata.category(c) != 'Mn').lower()


BYNAME = {}
for i, s in enumerate(D.st):
    BYNAME.setdefault(fold(s['en']), []).append(i)


def site(name, station, access):
    ix = BYNAME.get(fold(station))
    if not ix or len(ix) > 1:
        raise SystemExit('station %r: %s' % (station, ix))
    i = ix[0]
    return [name, D.st[i]['en'], access, i, D.st[i]['pref']]


EX = {}


def ch(cid, name, text, reward, where, attempt, p, retry='wait 0', src=MADE, water=False):
    assert cid not in EX and cid not in D.chals, cid
    c = {'id': cid, 'name': name, 'text': text, 'reward': reward, 'where': where, 'attempt': attempt, 'p': p, 'retry': retry,
         'source': src}
    if water:
        c['water'] = True
    EX[cid] = c


def gen(kind, access, **kw):
    w = {'kind': kind, 'access': access}
    w.update(kw)
    return w


def sites(*ss):
    return {'kind': 'sites', 'sites': [site(*x) for x in ss]}


# -- named places (21)
ch('n_ashiyu', 'Soak Your Feet in an Onsen Town\'s Foot Bath',
   'Find a free ashiyu (public foot bath) in one of these hot-spring towns and soak your feet for ten minutes. Some close for '
   'cleaning or are full: then walk to the next.', 2,
   sites(('Beppu', 'Beppu', 10), ('Yufuin', 'Yufuin', 10), ('Ibusuki', 'Ibusuki', 15), ('Kinosaki Onsen', 'Kinosaki Onsen', 5),
         ('Gero', 'Gero', 5), ('Atami', 'Atami', 5), ('Dōgo Onsen', 'Matsuyama', 25), ('Kusatsu', 'Naganohara-Kusatsuguchi', 40),
         ('Noboribetsu', 'Noboribetsu', 20), ('Naruko', 'Naruko-Onsen', 5), ('Wakura', 'Wakura-Onsen', 15),
         ('Tamatsukuri', 'Tamatsukuri-Onsen', 20), ('Takeo', 'Takeo-Onsen', 10), ('Ureshino', 'Ureshino-Onsen', 15),
         ('Kaminoyama', 'Kaminoyama-Onsen', 5), ('Ōwani', 'Ōwani-onsen', 5), ('Asamushi', 'Asamushi-Onsen', 5),
         ('Shirahama', 'Shirahama', 20), ('Kawayu', 'Kawayu-Onsen', 15), ('Iwaki-Yumoto', 'Yumoto', 10),
         ('Kintaichi', 'Kintaichi-Onsen', 10), ('Ikaho', 'Shibukawa', 30)), 15, 0.7, 'wait 10', PLACES, water=True)
ch('n_daibutsu', 'Bow to a Giant Buddha or Kannon',
   'Visit one of these giant Buddha or Kannon statues and take a photo with all of it in frame, both of you in front. '
   'Crowds, scaffolding and bad light can mean waiting for a better moment.', 2,
   sites(('Kamakura Daibutsu', 'Kamakura', 25), ('Tōdai-ji Daibutsu', 'Nara', 25), ('Ushiku Daibutsu', 'Ushiku', 40),
         ('Takaoka Daibutsu', 'Takaoka', 15), ('Gifu Daibutsu', 'Gifu', 25), ('Hyōgo Daibutsu', 'Hyōgo', 15),
         ('Nihon-ji Daibutsu', 'Hamakanaya', 30), ('Shōwa Daibutsu', 'Aomori', 35), ('Ōfuna Kannon', 'Ōfuna', 5),
         ('Takasaki Byakue Kannon', 'Takasaki', 30), ('Sendai Daikannon', 'Sendai (Miyagi)', 40), ('Kurume Jibo Kannon', 'Kurume', 15)),
   15, 0.8, 'wait 10', PLACES)
ch('n_oldbridge', 'Cross a Famous Old Bridge',
   'Walk across one of these old bridges and back, and get a stranger to photograph you on it.', 2,
   sites(('Kintai-kyō', 'Kawanishi', 15), ('Kintai-kyō', 'Iwakuni', 25), ('Saru-hashi', 'Saruhashi', 15), ('Shinkyō', 'Nikkō', 15),
         ('Megane-bashi', 'Nagasaki', 20), ('Togetsu-kyō', 'Saga-Arashiyama', 10), ('Iya no Kazurabashi', 'Ōboke', 45)),
   15, 0.6, 'wait 5', PLACES, water=True)
ch('n_fuji', 'Photograph Mount Fuji Without a Cloud on It',
   'From near one of these stations, photograph Mount Fuji with no cloud touching it. Wait for the cloud to move, or go '
   'somewhere else.', 3,
   sites(('Fuji', 'Fuji', 10), ('Mishima', 'Mishima', 10), ('Gotemba', 'Gotemba', 5), ('Fujinomiya', 'Fujinomiya', 10),
         ('Numazu', 'Numazu', 15), ('Kōfu', 'Kōfu', 15)), 10, 0.35, 'wait 30', PLACES)
ch('n_henro', 'Get a Stamp at a Shikoku Pilgrimage Temple',
   'Reach one of the 88 temples of the Shikoku pilgrimage and get its stamp at the temple office.', 3,
   sites(('Ryōzen-ji (1)', 'Bandō', 10), ('Zentsū-ji (75)', 'Zentsūji', 20), ('Ishite-ji (51)', 'Matsuyama', 30),
         ('Chikurin-ji (31)', 'Kōchi (Kochi)', 40), ('Yashima-ji (84)', 'Yashima', 25), ('Motoyama-ji (70)', 'Motoyama', 10),
         ('Sanuki Kokubun-ji (80)', 'Kokubu (Kagawa)', 10), ('Iyo Kokubun-ji (59)', 'Iyo-Sakurai', 15)), 15, 0.85, 'wait 0', PLACES)
ch('n_falls', 'Stand Before One of Japan\'s Three Great Waterfalls',
   'Reach Kegon, Fukuroda or Nachi falls and record ten seconds of video with both of you in front of it.', 3,
   sites(('Kegon Falls', 'Nikkō', 50), ('Fukuroda Falls', 'Fukuroda', 30), ('Nachi Falls', 'Kii-Katsuura', 30), ('Nachi Falls', 'Nachi', 25)),
   20, 0.9, 'wait 0', PLACES, water=True)
ch('n_posttown', 'Walk the Main Street of an Old Post Town',
   'Walk the whole preserved main street of one of these Nakasendō post towns, end to end, and buy something there.', 2,
   sites(('Narai-juku', 'Narai', 5), ('Tsumago-juku', 'Nagiso', 45), ('Magome-juku', 'Nakatsugawa', 35),
         ('Fukushima-juku', 'Kiso-Fukushima', 10), ('Kiso-Hirasawa', 'Kiso-Hirasawa', 10)), 30, 0.9, 'wait 0', PLACES)
ch('n_samurai', 'Step Inside a Samurai House',
   'In one of these old castle towns, find a samurai house open to visitors and see the armour or swords on show. Some '
   'are closed on the day, or by appointment only.', 2,
   sites(('Kakunodate', 'Kakunodate', 15), ('Hagi', 'Higashi-Hagi', 25), ('Nagamachi, Kanazawa', 'Kanazawa', 20),
         ('Usuki', 'Usuki (Oita)', 15), ('Kitsuki', 'Kitsuki', 25), ('Matsue', 'Matsue', 20), ('Tsuwano', 'Tsuwano', 15),
         ('Aizu-Wakamatsu', 'Aizu-Wakamatsu', 25), ('Hirosaki', 'Hirosaki', 25), ('Ōzu', 'Iyo-Ōzu', 15),
         ('Takahashi', 'Bitchū-Takahashi', 15)), 30, 0.6, 'wait 10', PLACES)
ch('n_pagoda', 'Frame a Five-Storey Pagoda',
   'Photograph a five-storey pagoda framed by something else: a torii, a branch, a gate. Your partner judges the frame.', 2,
   sites(('Hōryū-ji', 'Hōryūji', 20), ('Tō-ji', 'Kyōto', 15), ('Kōfuku-ji', 'Nara', 20), ('Sensō-ji', 'Ueno', 25),
         ('Dewa Sanzan, Haguro', 'Tsuruoka', 60), ('Itsukushima', 'Miyajimaguchi', 30), ('Rurikō-ji', 'Yamaguchi', 25),
         ('Daigo-ji', 'Yamashina', 30), ('Myōō-in', 'Fukuyama', 35), ('Bitchū Kokubun-ji', 'Sōja', 30),
         ('Nikkō Tōshō-gū', 'Nikkō', 20)), 15, 0.6, 'wait 0', PLACES)
ch('n_canal', 'Take a Boat Along a Canal',
   'Ride a sightseeing boat along the canals of one of these towns. Boats run to a timetable and fill up.', 2,
   sites(('Otaru Canal', 'Otaru', 15), ('Kurashiki Bikan', 'Kurashiki', 10), ('Yanagawa', 'Nishitetsu Yanagawa', 10),
         ('Ōmi-Hachiman', 'Ōmi-Hachiman', 25), ('Horikawa, Matsue', 'Matsue', 15), ('Sawara', 'Sawara', 10)),
   40, 0.6, 'wait 15', PLACES, water=True)
ch('n_kokeshi', 'Watch a Kokeshi Doll Being Painted',
   'In one of these Tohoku kokeshi towns, find a craftsman painting a kokeshi doll and watch one face get its features.', 3,
   sites(('Naruko', 'Naruko-Onsen', 10), ('Sakunami', 'Sakunami', 15), ('Yajirō', 'Shiroishi-Zaō', 40),
         ('Tsuchiyu', 'Fukushima (Fukushima)', 50)), 20, 0.5, 'wait 15', PLACES)
ch('n_ramen', 'Eat Ramen in a Ramen Town',
   'In one of these cities known for its own ramen, finish a bowl at a shop with a queue of locals. No queue: find another.', 2,
   sites(('Sapporo', 'Sapporo', 10), ('Asahikawa', 'Asahikawa', 10), ('Hakodate', 'Hakodate', 10), ('Kitakata', 'Kitakata', 10),
         ('Hakata', 'Hakata', 10), ('Kurume', 'Kurume', 10), ('Onomichi', 'Onomichi', 10), ('Tokushima', 'Tokushima', 10),
         ('Wakayama', 'Wakayama', 10), ('Kumamoto', 'Kumamoto', 10), ('Kagoshima', 'Kagoshima-Chūō', 10), ('Sano', 'Sano', 15),
         ('Takayama', 'Takayama', 10), ('Toyama', 'Toyama', 10)), 40, 0.7, 'new_place 10', PLACES)
ch('n_shrine', 'Pray at a Great Shrine',
   'At one of these great shrines, wash your hands, pray in the proper way (two bows, two claps, one bow) and buy an omamori.', 2,
   sites(('Ise Jingū (Gekū)', 'Iseshi', 15), ('Izumo Taisha', 'Izumoshi', 30), ('Kashima Jingū', 'Kashima-Jingū', 10),
         ('Atsuta Jingū', 'Atsuta', 5), ('Usa Jingū', 'Usa', 20), ('Kirishima Jingū', 'Kirishima-Jingū', 30),
         ('Konpira-san', 'Kotohira', 30), ('Fushimi Inari', 'Inari', 5), ('Itsukushima', 'Miyajimaguchi', 30),
         ('Tsurugaoka Hachiman-gū', 'Kamakura', 15), ('Meiji Jingū', 'Harajuku', 10), ('Ōmiwa Jinja', 'Miwa', 10)),
   25, 0.95, 'wait 0', PLACES)
ch('n_seatorii', 'See a Torii by the Water',
   'Reach one of these torii that stand in or beside the water, and photograph it with the water behind it.', 3,
   sites(('Itsukushima', 'Miyajimaguchi', 25), ('Shirahige Jinja', 'Ōmi-Takashima', 20), ('Ōarai Isosaki', 'Mito', 45),
         ('Meoto Iwa, Futami', 'Futaminoura', 15)), 20, 0.9, 'wait 0', PLACES, water=True)
ch('n_dunes', 'Run Down a Sand Dune',
   'Climb to the top of a sand dune and run all the way down without falling.', 3,
   sites(('Tottori Sand Dunes', 'Tottori', 25), ('Nakatajima Dunes', 'Hamamatsu', 35)), 30, 0.8, 'wait 0', PLACES)
ch('n_manga', 'Pose with a Statue on a Manga Street',
   'On one of these streets of bronze manga characters, copy one statue\'s pose exactly. Your partner judges.', 2,
   sites(('Mizuki Shigeru Road', 'Sakaiminato', 5), ('Ishinomaki', 'Ishinomaki', 10), ('Kameari', 'Kameari', 5),
         ('Hokuei', 'Yura', 10), ('Takarazuka', 'Takarazuka', 15)), 20, 0.9, 'wait 0', PLACES)
ch('n_seafood', 'Eat a Seafood Bowl at a Fish Market',
   'At one of these fish markets, eat a kaisen-don (seafood on rice). Stalls sell out and some close early.', 2,
   sites(('Hakodate Morning Market', 'Hakodate', 5), ('Ōmichō Market', 'Kanazawa', 20), ('Karato Market', 'Shimonoseki', 15),
         ('Kuromon Market', 'JR Namba', 20), ('Nishiki Market', 'Kyōto', 20), ('Hasshoku Center', 'Mutsu-Minato', 5),
         ('Shiogama fish market', 'Hon-Shiogama', 15), ('Washō Market', 'Kushiro (Hokkaido)', 10), ('Nijō Market', 'Sapporo', 15),
         ('Tsukiji outer market', 'Yūrakuchō', 20)), 40, 0.7, 'new_place 15', PLACES)
ch('n_ninja', 'Hit the Target with a Shuriken',
   'At one of these ninja houses or villages, throw shuriken until one sticks in the target.', 3,
   sites(('Iga-ryū Ninja Museum', 'Iga-Ueno', 25), ('Kōka Ninja House', 'Kōnan (Shiga)', 25), ('Togakushi', 'Nagano', 60)),
   15, 0.3, 'wait 0', PLACES)
ch('n_kumano', 'Walk a Stretch of the Kumano Kodō',
   'Walk an hour of the Kumano Kodō pilgrimage trail and back.', 3,
   sites(('Takijiri-ōji', 'Kii-Tanabe', 45), ('Daimon-zaka', 'Kii-Katsuura', 30), ('Kumano Hayatama Taisha', 'Shingū', 30),
         ('Daimon-zaka', 'Nachi', 25)), 60, 0.95, 'wait 0', PLACES)
ch('n_tea', 'Walk Between the Rows of a Tea Field',
   'Walk into a tea plantation in one of these tea districts and photograph the rows running to the horizon.', 2,
   sites(('Makinohara', 'Kanaya', 15), ('Kakegawa', 'Kakegawa', 30), ('Uji', 'Uji', 15), ('Wazuka', 'Kamo (Kyoto)', 35),
         ('Ureshino', 'Ureshino-Onsen', 20)), 25, 0.9, 'wait 0', PLACES)
ch('n_steps', 'Climb a Thousand Shrine Steps',
   'Climb all the stone steps of one of these mountain temples or shrines (over 1,000 each) without stopping.', 3,
   sites(('Yamadera (1,015 steps)', 'Yamadera', 5), ('Konpira-san (1,368 steps)', 'Kotohira', 15),
         ('Haguro-san (2,446 steps)', 'Tsuruoka', 60)), 60, 0.85, 'wait 15', PLACES)

# -- kinds of station (69)
A, U, R, C, S = 'any', 'urban', 'rural', 'coastal', 'sk'
G = [
    ('g_haiku', 'Get a Stranger to Approve Your Haiku', 'Write a haiku about this station and read it to a passer-by. They must say they like it.', 1, gen(A, 0), 15, 0.35, 'wait 5'),
    ('g_rps', 'Win Rock-Paper-Scissors Three Times in a Row', 'Against one stranger, win three rounds of janken in a row. Lose one and find someone new.', 1, gen(A, 0), 8, 0.15, 'wait 0'),
    ('g_ema', 'Hang an Ema', 'At a shrine near the station, buy an ema (wooden wish plaque), write a wish and hang it.', 1, gen(A, 15), 20, 0.85, 'wait 0'),
    ('g_kanji', 'Write the Prefecture\'s Name for a Local', 'Write this prefecture\'s name in kanji from memory, well enough that a local can read it.', 1, gen(A, 0), 10, 0.3, 'wait 5'),
    ('g_poster', 'Recreate a Tourist Poster', 'Find a tourist poster in or near the station and recreate it in a photo. Your partner judges.', 2, gen(A, 0), 20, 0.4, 'wait 0'),
    ('g_kendama', 'Land a Kendama Trick', 'Buy a kendama and land the ball in the big cup three times in a row.', 1, gen(U, 15, min_u=5), 5, 0.08, 'wait 0'),
    ('g_thumb', 'Win a Thumb-Wrestling Match', 'Beat a stranger at thumb wrestling.', 1, gen(A, 0), 10, 0.3, 'wait 0'),
    ('g_shogi', 'Beat a Stranger at Shogi', 'Find a shogi club, park or café and win one game against a stranger.', 3, gen(U, 20, min_u=10), 40, 0.35, 'wait 0'),
    ('g_pachinko', 'Win Balls at Pachinko', 'At a pachinko parlour, end with more balls than you bought.', 2, gen(U, 10, min_u=8), 20, 0.3, 'wait 0'),
    ('g_purikura', 'Take Purikura Photos', 'Take a set of photo-booth purikura stickers together, decorated.', 1, gen(U, 10, min_u=10), 15, 0.9, 'wait 0'),
    ('g_taiko', 'Full Combo on a Taiko Drum Game', 'At an arcade, finish a song on the drum game without missing a note.', 2, gen(U, 10, min_u=10), 10, 0.15, 'wait 0'),
    ('g_gacha', 'Get the Capsule You Wanted', 'Choose one item on a capsule-toy machine before you turn the handle. Get it.', 1, gen(A, 10), 3, 0.17, 'wait 0'),
    ('g_daruma', 'Paint the First Eye of a Daruma', 'Buy a daruma doll, make a wish and paint in its first eye.', 2, gen(A, 20), 20, 0.5, 'new_place 20'),
    ('g_kakigori', 'Eat a Kakigōri', 'Find shaved ice with syrup and finish it before it melts.', 1, gen(A, 15), 15, 0.55, 'new_place 15'),
    ('g_softserve', 'Eat a Local Soft-Serve Flavour', 'Find a soft-serve ice cream in a flavour made from something local (not vanilla, chocolate or matcha).', 1, gen(A, 10), 10, 0.45, 'new_place 10'),
    ('g_wagashi', 'Buy a Wagashi Shaped Like Something Local', 'Find a traditional sweet shaped or named after something from this place.', 1, gen(U, 15, min_u=5), 15, 0.5, 'new_place 10'),
    ('g_kimono', 'Wear a Kimono for a Photo', 'Rent a kimono or yukata and take a photo in it.', 3, gen(U, 20, min_u=5), 40, 0.4, 'new_place 20'),
    ('g_zazen', 'Sit Zazen Without Being Corrected', 'Join a zazen sitting at a temple and get through it without the priest correcting your posture.', 3, gen(A, 30), 30, 0.45, 'new_place 30'),
    ('g_shakyo', 'Copy a Sutra', 'At a temple that offers shakyō, copy a sutra by brush.', 2, gen(A, 25), 45, 0.6, 'new_place 20'),
    ('g_hyakkin', 'Stump Your Partner at a 100-Yen Shop', 'Buy something at a 100-yen shop that your partner cannot name the use of.', 1, gen(U, 10, min_u=5), 15, 0.5, 'wait 0'),
    ('g_trains5', 'Photograph Five Kinds of Train', 'From one station, photograph five different kinds of train.', 2, gen(U, 0, min_u=15), 30, 0.4, 'wait 0'),
    ('g_freight', 'Photograph a Freight Train', 'Photograph a freight train passing through.', 2, gen(A, 0), 30, 0.25, 'wait 0'),
    ('g_crossing', 'Watch a Level Crossing Close Three Times', 'Stand by a level crossing until its barriers come down three times.', 1, gen(A, 10), 20, 0.5, 'wait 0'),
    ('g_signs', 'Find a Sign in Three Languages Besides Japanese', 'Find one sign that says the same thing in at least three other languages.', 1, gen(U, 0, min_u=8), 15, 0.35, 'wait 0'),
    ('g_engrish', 'Find an English Sign with a Mistake', 'Find an English sign with a spelling or grammar mistake. Your partner must agree it is one.', 1, gen(U, 0, min_u=5), 20, 0.3, 'wait 0'),
    ('g_shiba', 'Pet a Shiba Inu', 'Ask the owner first.', 2, gen(A, 0), 20, 0.2, 'wait 0'),
    ('g_frogs', 'Hear Frogs in a Rice Paddy', 'Late May is planting time: stand by a flooded rice field until you hear frogs.', 1, gen(R, 15, max_u=3), 15, 0.6, 'wait 0'),
    ('g_scarecrow', 'Find a Scarecrow', 'Find a kakashi (scarecrow) standing in a field.', 2, gen(R, 20, max_u=3), 20, 0.35, 'wait 0'),
    ('g_onsenegg', 'Eat an Onsen Egg', 'Find and eat an onsen tamago, an egg slow-cooked in hot-spring water or in that style.', 2, gen(A, 25), 15, 0.4, 'new_place 15'),
    ('g_ferryride', 'Ride a Short Ferry and Back', 'Ride any boat across water and come back.', 2, gen(C, 15), 40, 0.5, 'wait 15', True),
    ('g_sandnames', 'Write Your Names Before a Wave Takes Them', 'On a beach, write both your names in the sand and photograph them before a wave reaches them.', 1, gen(C, 25), 10, 0.6, 'wait 0', True),
    ('g_seaweed', 'Eat Something Made with Local Seaweed', 'Find and eat a dish or snack made with seaweed from this coast.', 1, gen(C, 15), 15, 0.5, 'new_place 15'),
    ('g_boats', 'Count Ten Fishing Boats Coming In', 'At a fishing port, see ten boats come in or go out.', 2, gen(C, 25), 30, 0.35, 'wait 0', True),
    ('g_mountain', 'Name the Mountain You Can See', 'Name the highest mountain you can see from the platform. One guess; a local or a map settles it.', 1, gen(A, 0), 10, 0.6, 'once'),
    ('g_azalea', 'Photograph Azaleas in Bloom', 'Late May is azalea time in many places: photograph a bush in full flower.', 2, gen(A, 20), 15, 0.5, 'new_place 20'),
    ('g_koinobori', 'Spot a Carp Streamer', 'Children\'s Day is over, but some koinobori stay up: find one flying.', 2, gen(A, 0), 30, 0.2, 'wait 0'),
    ('g_schooltrip', 'Spot a School Trip in Matching Uniforms', 'May is school-trip season: find a group of students in matching uniforms with a guide flag.', 2, gen(U, 10, min_u=8), 30, 0.35, 'wait 0'),
    ('g_meishi', 'Get a Business Card from a Stranger', 'Exchange business cards (meishi) with a stranger, properly, with both hands.', 2, gen(U, 0, min_u=15), 20, 0.25, 'wait 0'),
    ('g_hotsnack', 'Eat a Konbini Hot Snack You Can\'t Name', 'From the counter hot case of a konbini, buy and eat something neither of you can name.', 1, gen(A, 5), 10, 0.6, 'wait 0'),
    ('g_toilet', 'Find a Toilet with Ten Buttons', 'Find a toilet whose control panel has at least ten buttons.', 1, gen(U, 5, min_u=5), 15, 0.35, 'wait 0'),
    ('g_manekineko', 'Find a Big Maneki-neko', 'Find a beckoning cat statue taller than your knee.', 1, gen(A, 10), 20, 0.3, 'wait 0'),
    ('g_kappa', 'Find a Kappa', 'Find a statue, sign or carving of a kappa, the river spirit.', 2, gen(R, 15, max_u=4), 20, 0.2, 'wait 0'),
    ('g_bike', 'Ride a Rental Bike to the Next Station and Back', 'Rent a bicycle and ride it to the next station along the line and back.', 2, gen(A, 10), 40, 0.8, 'wait 10'),
    ('g_steps', 'Walk 10,000 Steps Without Leaving Town', 'Walk 10,000 steps starting and ending at the station.', 2, gen(A, 0), 90, 0.95, 'wait 0'),
    ('g_plate', 'Find a Number Plate That Adds Up to 20', 'Find a car whose four-digit number plate adds up to exactly 20.', 1, gen(A, 0), 10, 0.3, 'wait 0'),
    ('g_kissaten', 'Drink Coffee in a Kissaten Older Than Your Parents', 'Find an old-style coffee house (kissaten) open since before you both were born and order coffee.', 2, gen(U, 15, min_u=5), 30, 0.4, 'new_place 15'),
    ('g_curry', 'Eat Curry at a Station Stand', 'Eat Japanese curry rice at a stand in or by the station.', 1, gen(U, 5, min_u=5), 20, 0.8, 'wait 0'),
    ('g_tachigui', 'Eat Udon or Soba Standing Up', 'Eat a bowl at a standing noodle counter (tachigui).', 1, gen(U, 5, min_u=5), 15, 0.6, 'new_place 5'),
    ('g_yakitori', 'Order Five Different Yakitori', 'At a yakitori place, order and eat five different kinds of skewer.', 1, gen(U, 10, min_u=8), 40, 0.9, 'wait 0'),
    ('g_mujin', 'Buy from an Unmanned Vegetable Stand', 'Find a roadside stand where farmers leave vegetables and an honesty box, and pay for something.', 2, gen(R, 15, max_u=3), 20, 0.4, 'wait 0'),
    ('g_heron', 'Spot a Heron in a Rice Field', 'Photograph a heron or egret standing in a rice field.', 1, gen(R, 10, max_u=3), 20, 0.4, 'wait 0'),
    ('g_snow', 'Touch Snow in Late May', 'Find snow still lying in late May and touch it. Only the north and the high mountains have any.', 4,
     gen(R, 60, max_u=2, prefs=[1, 2, 3, 5, 6, 15, 16, 20]), 30, 0.6, 'wait 0'),
    ('g_hanko', 'Get a Name Stamp Made', 'Have a hanko (name seal) carved or made with your name.', 2, gen(U, 15, min_u=8), 40, 0.6, 'new_place 15'),
    ('g_akachochin', 'Find a Red-Lantern Bar Open in Daylight', 'Find an izakaya with a red lantern outside that is already open.', 1, gen(U, 10, min_u=8), 20, 0.4, 'wait 0'),
    ('g_postcard', 'Send a Local Postcard', 'Buy a postcard of this place, write it and post it.', 1, gen(A, 15), 20, 0.6, 'new_place 15'),
    ('g_lookouttower', 'Find a Fire Lookout Tower', 'Find a hinomi-yagura, the tall steel ladder towers with a bell on top.', 2, gen(R, 15, max_u=4), 20, 0.3, 'wait 0'),
    ('g_mahjong', 'Win a Hand of Mahjong', 'At a mahjong parlour that takes newcomers, win one hand.', 3, gen(U, 15, min_u=10), 30, 0.25, 'wait 0'),
    ('g_cosplay', 'Spot Someone in Cosplay', 'Find someone dressed as a character, and ask who it is.', 2, gen(U, 10, min_u=25), 30, 0.25, 'wait 0'),
    ('g_busker', 'Hear Live Street Music', 'Find someone playing music live in the street and listen to a whole song.', 2, gen(U, 10, min_u=15), 30, 0.35, 'wait 0'),
    ('g_robot', 'Be Served by a Robot', 'Eat somewhere your food is brought to the table by a robot.', 2, gen(U, 10, min_u=10), 20, 0.35, 'new_place 10'),
    ('g_oldcoin', 'Find a Coin Older Than You', 'Get change until one coin was minted before you were born.', 1, gen(A, 0), 10, 0.25, 'wait 0'),
    ('g_melody', 'Hum the Departure Melody', 'Learn this station\'s departure melody well enough that your partner recognises your humming.', 1, gen(U, 0, min_u=5), 15, 0.5, 'wait 5'),
    ('g_greencar', 'Spot a Green Car', 'Photograph the four-leaf Green Car (first class) mark on a passing train.', 1, gen(U, 0, min_u=10), 20, 0.4, 'wait 0'),
    ('g_skfront', 'Photograph a Shinkansen Nose to Nose', 'Photograph two Shinkansen trains side by side at the platform.', 2, gen(S, 0), 20, 0.3, 'wait 0'),
    ('g_skbento', 'Buy a Bento Box Shaped Like a Shinkansen', 'Find a children\'s bento sold in a box shaped like a train.', 2, gen(S, 10), 15, 0.3, 'new_place 10'),
    ('g_eki_soba', 'Eat at the Station Above the Tracks', 'Eat anything with a view of the platforms from above.', 1, gen(U, 5, min_u=15), 30, 0.7, 'wait 0'),
    ('g_benches', 'Sit on Ten Different Benches', 'Sit on ten different public benches within sight of each other in turn, timed under ten minutes.', 1, gen(A, 5), 10, 0.4, 'wait 0'),
    ('g_vendingcount', 'Count 20 Vending Machines', 'Walk away from the station until you have passed 20 vending machines, then come back.', 1, gen(A, 0), 25, 0.9, 'wait 0'),
    ('g_cliffwalk', 'Walk Along a Sea Cliff', 'Find a path along the top of a sea cliff and walk ten minutes of it.', 3, gen(C, 40), 30, 0.7, 'wait 0'),
]
assert len(G) == 69, len(G)
for x in G:
    ch(*x[:8], **({'water': x[8]} if len(x) > 8 else {}))
assert len(EX) == 90, len(EX)

# ---------------------------------------------------------------- 3. Anywhere challenges (16 in all)
ANY = []


def an(cid, name, text, attempt, p):
    ANY.append({'attempt': attempt, 'id': cid, 'name': name, 'p': p, 'retry': 'wait 0', 'reward': 0, 'slot': 'any', 'text': text,
                'where': {'access': 10, 'kind': 'any'}, 'source': MADE})


an('a_sent', 'Go Where a Local Sends You', 'Ask a local where a visitor should go nearby, go there and photograph it. If it is shut or too far, ask someone else.', 40, 0.25)
an('a_kanji3', 'Find the Station\'s Kanji Three Times', 'Find three signs away from the station that use a kanji from the station\'s name.', 48, 0.3)
an('a_trade', 'Trade Up Three Times', 'Start with a 10-yen coin and swap it with strangers three times, each time for something better.', 48, 0.3)
an('a_taxi', 'Get a Story from a Taxi Driver', 'Take a short taxi ride and get the driver to tell you something about the town you did not know.', 40, 0.25)
an('a_konbini3', 'Visit the Big Three Konbini on One Walk', 'Walk to a 7-Eleven, a Lawson and a FamilyMart and back, without riding anything.', 64, 0.4)
an('a_oldest', 'Find the Oldest Building You Can Walk To', 'Find a building at least a hundred years old within walking distance and learn when it was built.', 80, 0.5)
an('a_phone', 'Make a Call from a Green Payphone', 'Find a working green public phone and call your partner from it.', 56, 0.35)
an('a_dogclothes', 'Photograph a Dog Wearing Clothes', 'Ask first.', 24, 0.15)
assert len(ANY) == 8

# ---------------------------------------------------------------- checks
def exp_mins(c, o, s):
    site_, access, att, p, _ = o
    r = c['retry']
    if r in ('sunset', 'game'):
        return None
    wait = int(r.split()[1]) if r.startswith(('wait', 'new_place')) else 0
    if r in ('once', 'new_station', 'once_here'):
        return 2 * access + att
    return 2 * access + att + (1 / max(p, 0.01) - 1) * (att + wait)


def median_exp(c):
    D.chals['__t'] = c
    D._site_idx.pop('__t', None)
    vals, sts = [], set()
    for s in range(len(D.st)):
        for o in options_at(D, '__t', s):
            e = exp_mins(c, o, s)
            if e is not None:
                vals.append(e)
                sts.add(s)
    del D.chals['__t']
    D._site_idx.pop('__t', None)
    return (statistics.median(vals) if vals else None), len(sts)


report = []
for cid, c in EX.items():
    m, n = median_exp(c)
    assert m is not None and n > 0, cid
    assert m <= CAP, (cid, m)
    report.append((cid, round(m), n, c['reward']))
for c in ANY:
    m = 20 + c['attempt'] / c['p']
    assert 150 <= m - 20 <= 170 or abs(c['attempt'] / c['p'] - 160) < 1e-6, (c['id'], m)

if __name__ == '__main__':
    out = {'version': 1, 'types': TYPES, 'cards': CARDS, 'extra': EX, 'any': {'challenges': ANY}}
    raw = json.dumps(out, ensure_ascii=False, sort_keys=True, indent=1).encode()
    open(os.path.join(ROOT, 'data', 'deck3.json'), 'wb').write(raw)
    print('deck3.json', len(raw), 'bytes, sha', hashlib.sha256(raw).hexdigest()[:12])
    print('cards', len(CARDS), 'new kinds', len([k for k in TYPES if k not in D.ctypes]), 'challenges', len(EX), 'anywhere', len(ANY))
    for r in sorted(report, key=lambda x: -x[1]):
        print('%-14s median %3d min  stations %4d  cards %d' % r)
