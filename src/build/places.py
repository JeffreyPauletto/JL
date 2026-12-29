#!/usr/bin/env python3
"""Real places near stations for the challenges that send a team to one (rules 25, 29 Dec 2026) -> data/places.json.

From OpenStreetMap (data/raw/places/*.json, fetched by build/osm_fetch.py; ODbL, so data/places.json is under the ODbL too)
with English names from Wikidata (CC0) where the map has none. A name is shown as the map gives it: English, else the
romanised or kana reading, else the Japanese name. Readings are never guessed.

  python3 build/places.py labels      fetch the missing English names from Wikidata (cached in data/raw/places/_labels.json)
  python3 build/places.py             write data/places.json
"""
import json, math, os, re, subprocess, sys, time, unicodedata, urllib.parse, collections
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
RAW = os.path.join(ROOT, 'data', 'raw', 'places')
sys.path.insert(0, os.path.join(ROOT, 'engine'))
import game as G  # noqa: E402

UA = 'JapanoramaRaceBot/1.0 (personal game; https://github.com/JeffreyPauletto/JL)'
# type: (raw files, furthest minutes from a station, at most this many per station)
TYPES = {
    'temple': (['temple'], 30, 3), 'temple+': (['temple'], 40, 3), 'shrine': (['shrine'], 30, 4), 'shrine+': (['shrine'], 40, 3),
    'beach': (['beach'], 40, 3), 'cape': (['cape'], 45, 3), 'lighthouse': (['lighthouse'], 45, 3), 'waterfall': (['waterfall'], 45, 3),
    'bath': (['bath'], 35, 3), 'brewery': (['brewery'], 40, 3), 'viewpoint': (['viewpoint'], 40, 3), 'peak': (['peak'], 40, 3),
    'inari': (['shrine'], 40, 4), 'garden': (['garden', 'park'], 35, 3), 'post': (['post'], 25, 3), 'bowling': (['bowling'], 35, 2), 'arcade': (['arcade'], 30, 3),
    'karaoke': (['karaoke'], 30, 3), 'ferris': (['ferris'], 40, 2),
}
KANA = {}
for row, cons in (('あいうえお', ''), ('かきくけこ', 'k'), ('さしすせそ', 's'), ('たちつてと', 't'), ('なにぬねの', 'n'), ('はひふへほ', 'h'),
                  ('まみむめも', 'm'), ('らりるれろ', 'r'), ('がぎぐげご', 'g'), ('ざじずぜぞ', 'z'), ('だぢづでど', 'd'), ('ばびぶべぼ', 'b'), ('ぱぴぷぺぽ', 'p')):
    for ch, v in zip(row, 'aiueo'):
        KANA[ch] = cons + v
KANA.update({'し': 'shi', 'ち': 'chi', 'つ': 'tsu', 'ふ': 'fu', 'じ': 'ji', 'ぢ': 'ji', 'づ': 'zu', 'や': 'ya', 'ゆ': 'yu', 'よ': 'yo', 'わ': 'wa', 'を': 'o',
             'ん': 'n', 'ゔ': 'vu', 'ー': '-', ' ': ' ', '・': ' ', '　': ' '})
SMALL = {'ゃ': 'ya', 'ゅ': 'yu', 'ょ': 'yo'}
SMALLV = {'ぁ': 'a', 'ぃ': 'i', 'ぅ': 'u', 'ぇ': 'e', 'ぉ': 'o'}
KRUN = re.compile(r'([ぁ-ゖァ-ヺー・]+)')


def hepburn(k):
    """A kana reading in Hepburn letters with long vowels marked; None if anything in it is not kana."""
    k = ''.join(chr(ord(c) - 96) if 'ァ' <= c <= 'ヶ' else c for c in unicodedata.normalize('NFKC', k).strip())
    out, i, dbl = '', 0, False
    while i < len(k):
        c = k[i]
        if c == 'っ':
            dbl = True
            i += 1
            continue
        if c not in KANA:
            return None
        r = KANA[c]
        if i + 1 < len(k) and k[i + 1] in SMALL:
            v = SMALL[k[i + 1]]
            r = r[:-1] + (v[1:] if r[:-1] in ('sh', 'ch', 'j') else v)
            i += 1
        elif i + 1 < len(k) and k[i + 1] in SMALLV:            # foreign words: fa, ti, she, wi
            r = {'': 'w', 'k': 'kw', 'g': 'gw'}.get(r[:-1], r[:-1]) + SMALLV[k[i + 1]]
            i += 1
        if dbl:
            r = ('t' if r.startswith('ch') else r[0]) + r
            dbl = False
        out += r
        i += 1
    for a, b in (('ou', 'ō'), ('oo', 'ō'), ('uu', 'ū'), ('a-', 'ā'), ('i-', 'ī'), ('u-', 'ū'), ('e-', 'ē'), ('o-', 'ō')):
        out = out.replace(a, b)
    return ' '.join(w[:1].upper() + w[1:] for w in out.split())


# what belongs to a type: a place must match KEEP (name in any language, or a tag) and not DROP
KEEP = {'brewery': r'酒造|酒蔵|造酒|蔵元|[Ss]ake|craft=sake', 'post': r'郵便|[Pp]ost|[Yy][uū]bin',
        'garden': r'庭園|[Gg]arden|公園|[Pp]ark|園$', 'inari': r'稲荷|稻荷|[Ii]nari', 'lighthouse': r'灯台|燈台|灯標|導灯|ライトハウス|[Ll]ight|[Tt][ōo]u?dai',
        'viewpoint': r'展望|見晴|眺|望|高台|台$|丘|山$|山頂|峠|城|塔|タワー|スカイ|パノラマ|ビュー|テラス|デッキ|天守|[Oo]bserv|[Ll]ookout|[Vv]iew|[Tt]ower|[Hh]ill|[Mm]t\b|[Mm]ount|[Cc]astle|[Dd]eck|[Pp]anorama|[Oo]verlook|[Tt]errace|[Ss]ky|[Ss]ummit|[Pp]ass\b'}
DROP = {'lighthouse': r'飛行場|航空|空港|[Aa]irport', 'arcade': r'囲碁|将棋|麻雀|雀荘', 'garden': r'運動|総合|スポーツ|[Ss]port|[Gg]round|墓|霊園|[Gg]olf|ゴルフ|球場|競技|[Ss]tadium|児童|[Aa]thletic|ドッグ|緩衝',
        'bath': r'足湯|[Ff]oot|老人|福祉|憩い|家族湯|家族風呂', 'temple': r'墓|霊園', 'shrine': r'墓', 'viewpoint': r'撮影|[Pp]hoto|売場|売り場|跡地|乗降|閉鎖'}
# names that say the same all over Japan: shrines of the same deity, plain descriptions, chains. Only ones with one reading.
FIXED = {}
for en, ja in (
        ('Hachiman Shrine', '八幡神社 八幡宮 八幡社 八幡'), ('Kumano Shrine', '熊野神社 熊野社'), ('Suwa Shrine', '諏訪神社 諏訪社'), ('Yasaka Shrine', '八坂神社'),
        ('Inari Shrine', '稲荷神社 稲荷社 稲荷宮 稲荷 稲荷大明神 稲荷大神 正一位稲荷大明神 正一位稲荷神社 正一位稲荷大神 稲荷堂 稲荷さん お稲荷さん'),
        ('Fushimi Inari Shrine', '伏見稲荷神社 伏見稲荷'), ('Toyokawa Inari Shrine', '豊川稲荷 豊川稲荷神社'), ('Kasama Inari Shrine', '笠間稲荷神社 笠間稲荷'),
        ('Takekoma Inari Shrine', '竹駒稲荷神社'), ('Atago Shrine', '愛宕神社 愛宕社'), ('Kasuga Shrine', '春日神社 春日社'), ('Sumiyoshi Shrine', '住吉神社 住吉社'),
        ('Shinmei Shrine', '神明社 神明神社 神明宮'), ('Tenmangū', '天満宮'), ('Tenman Shrine', '天満神社'), ('Tenjin Shrine', '天神社 天神宮 天神'),
        ('Itsukushima Shrine', '厳島神社 嚴島神社'), ('Yakumo Shrine', '八雲神社'), ('Wakamiya Hachiman Shrine', '若宮八幡宮 若宮八幡神社 若宮八幡社'), ('Wakamiya Shrine', '若宮神社'),
        ('Kotohira Shrine', '金刀比羅神社 琴平神社 金刀比羅宮'), ('Konpira Shrine', '金比羅神社 金毘羅神社 金比羅宮 金毘羅宮 金毘羅堂'), ('Hie Shrine', '日枝神社'),
        ('Suga Shrine', '須賀神社'), ('Haguro Shrine', '羽黒神社'), ('Kashima Shrine', '鹿島神社 鹿嶋神社'), ('Mishima Shrine', '三島神社 三嶋神社'), ('Katori Shrine', '香取神社'),
        ('Hikawa Shrine', '氷川神社'), ('Sugawara Shrine', '菅原神社'), ('Kamo Shrine', '加茂神社 賀茂神社'), ('Izumo Shrine', '出雲神社'), ('Ōyamazumi Shrine', '大山祇神社'),
        ('Kannon Hall', '観音堂'), ('Yakushi Hall', '薬師堂'), ('Jizō Hall', '地蔵堂'), ('Amida Hall', '阿弥陀堂'), ('Daishi Hall', '大師堂'), ('Fudō Hall', '不動堂'),
        ('Amida-ji', '阿弥陀寺'), ('Gokuraku-ji', '極楽寺'), ('Kokubun-ji', '国分寺'), ('Zenkō-ji', '善光寺'), ('Hokke-ji', '法華寺'),
        ('Fudō Falls', '不動滝 不動の滝 不動ノ滝'), ('Shiraito Falls', '白糸の滝 白糸ノ滝 白糸滝'),
        ('Mt. Atago', '愛宕山'), ('Mt. Tenjin', '天神山'), ('Maruyama', '丸山'), ('Mt. Gongen', '権現山'), ('Mt. Chausu', '茶臼山'), ('Mt. Tengu', '天狗山'), ('Mt. Kannon', '観音山'),
        ('Mt. Daikoku', '大黒山'), ('Mt. Haguro', '羽黒山'), ('Mt. Ryūō', '龍王山 竜王山'), ('Mt. Takao', '高尾山'), ('Mt. Inari', '稲荷山'), ('Mt. Benten', '弁天山'),
        ('Ferris wheel', '観覧車'), ('Large Ferris wheel', '大観覧車'), ('Observation deck', '展望台'), ('Viewing square', '展望広場 展望台広場'), ('Viewing deck', '展望デッキ'),
        ('Lookout', '見晴台 見晴らし台 見晴し台 展望所'), ('Lookout Hill', '見晴らしの丘 展望の丘 見晴らし丘'), ('Panorama deck', 'パノラマ展望台'), ('Observation tower', '展望塔'),
        ('Viewing terrace', '展望テラス'), ('Viewpoint', '展望'), ('Rooftop observation deck', '屋上展望台'), ('West observation deck', '西展望台'), ('East observation deck', '東展望台'),
        ('Mt. Fuji view', '富士山ビュー'), ('Natural hot spring', '天然温泉'), ('Super sentō', 'スーパー銭湯'), ('Onsen centre', '温泉センター'), ('Communal bath', '共同浴場 公衆浴場'),
        ('Karaoke-kan', 'カラオケ館'), ('Uta Hiroba', '歌広場 カラオケ歌広場 カラオケ 歌広場'), ('Karaoke Utaya', 'カラオケ歌屋'), ('Korokke Club', 'コロッケ倶楽部'), ('Jankara', 'ジャンボカラオケ広場'),
        ('Karaoke no Tetsujin', 'カラオケの鉄人'), ('Rakuichi Rakuza', '楽市楽座')):
    for w in ja.split(' ') if 'カラオケ 歌広場' not in ja else ['歌広場', 'カラオケ歌広場', 'カラオケ 歌広場']:
        FIXED[w] = en
LATIN = re.compile(r"^[\x20-\x7eÀ-ɏḀ-ỿ’'‘–—]+$")
SUF = (('とうだい', ' Lighthouse'), ('のたき', ' Falls'), ('たき', ' Falls'), ('じんじゃ', ' Shrine'), ('みさき', ' Cape'), ('ざき', None))


def clean(s):
    s = unicodedata.normalize('NFKC', str(s)).split(';')[0].strip()
    s = re.sub(r'\s+', ' ', re.sub(r'\s*[(（\[].*?[)）\]]\s*', ' ', s)).strip(' ,;')
    return s


def name_of(t, labels):
    """(name to show, can Jeff read it?)"""
    for k in ('name:en', 'official_name:en', 'int_name'):
        v = clean(t.get(k, '')).split(';')[0]
        if v and LATIN.match(v):
            return v[:1].upper() + v[1:], True
    v = labels.get(t.get('wikidata', ''))
    if v and LATIN.match(v):
        return clean(v), True
    for k in ('name:ja-Latn', 'name:ja_rm', 'name:ja_Latn', 'name:ja-Latn-hepburn'):
        v = clean(t.get(k, ''))
        if v and LATIN.match(v):
            return v[:1].upper() + v[1:], True
    n = clean(t.get('name', ''))
    if n and LATIN.match(n):
        return n[:1].upper() + n[1:], True
    for k in ('name:ja-Hira', 'name:ja_kana', 'name:ja-Kana', 'name:ja-Hrkt'):
        v = clean(t.get(k, '')).replace(' ', '')
        r = hepburn(v) if v else None
        if r:
            return r, True
    n2 = re.sub(r'^(村社|郷社|県社|鎮守) ?', '', n)
    if n2 in FIXED:
        return FIXED[n2], True
    q = re.fullmatch(r'第([0-9一二三四五])展望(台|所|広場)', n)
    if q:
        return 'Observation deck %s' % {'一': 1, '二': 2, '三': 3, '四': 4, '五': 5}.get(q.group(1), q.group(1)), True
    # a name written in kana has only one reading
    if n and KRUN.search(n) and LATIN.match(KRUN.sub('', n) or ' '):
        w = [hepburn(x) if KRUN.fullmatch(x) else x.strip() for x in KRUN.split(n)]
        if None not in w:
            v = re.sub(r'\s+', ' ', ' '.join(x for x in w if x)).strip()
            return v[:1].upper() + v[1:], True
    return n, False


def load(f):
    p = os.path.join(RAW, f + '.json')
    return json.load(open(p)) if os.path.exists(p) else []


def pos(e):
    c = e.get('center') or e
    return (c['lat'], c['lon']) if 'lat' in c else None


def labels_fetch():
    p = os.path.join(RAW, '_labels.json')
    L = json.load(open(p)) if os.path.exists(p) else {}
    want = sorted({e['tags']['wikidata'] for fs, _, _ in TYPES.values() for f in fs for e in load(f)
                   if re.match(r'^Q\d+$', e.get('tags', {}).get('wikidata', '')) and not name_of(e['tags'], {})[1]} - set(L))
    print(len(want), 'names to look up')
    for i in range(0, len(want), 300):
        b = want[i:i + 300]
        q = 'SELECT ?i ?l WHERE { VALUES ?i { %s } ?i rdfs:label ?l. FILTER(LANG(?l)="en") }' % ' '.join('wd:' + x for x in b)
        r = subprocess.run(['curl', '-s', '-m', '90', '-A', UA, '-H', 'Accept: application/sparql-results+json', '--data-urlencode', 'query=' + q,
                            'https://query.wikidata.org/sparql'], capture_output=True, text=True)
        try:
            got = {x['i']['value'].rsplit('/', 1)[1]: x['l']['value'] for x in json.loads(r.stdout)['results']['bindings']}
        except ValueError:
            print('  batch', i, 'failed:', r.stdout[:80])
            time.sleep(10)
            continue
        for x in b:
            L[x] = got.get(x, '')
        json.dump(L, open(p, 'w'), ensure_ascii=False)
        print(' ', i + len(b), 'done,', sum(1 for x in L.values() if x), 'names', flush=True)
        time.sleep(2)


def through(D):
    """Shinkansen running through a Shinkansen station without stopping: station -> [[route, minutes after its first departure]]."""
    W = D.W
    adj = collections.defaultdict(list)
    for e in W['edges']:
        a, b, ln = e[0], e[1], e[2]
        if W['lines'][ln]['kind'] == 'sk':
            km = e[3] if len(e) > 3 and e[3] else 1.0
            adj[a].append((b, km)); adj[b].append((a, km))
    import heapq
    cache = {}

    def path(a, b):
        if (a, b) in cache:
            return cache[a, b]
        best, pq = {a: (0, None)}, [(0, a)]
        while pq:
            d, x = heapq.heappop(pq)
            if x == b:
                break
            if d > best[x][0]:
                continue
            for y, km in adj[x]:
                if y not in best or d + km < best[y][0]:
                    best[y] = (d + km, x)
                    heapq.heappush(pq, (d + km, y))
        if b not in best:
            cache[a, b] = []
            return []
        out, x = [], b
        while x is not None:
            out.append((x, best[x][0])); x = best[x][1]
        cache[a, b] = out[::-1]
        return cache[a, b]
    out = collections.defaultdict(list)
    for r in D.routes:
        if r['kind'] != 'sk':
            continue
        for i in range(len(r['stops']) - 1):
            pth = path(r['stops'][i], r['stops'][i + 1])
            if len(pth) < 3:
                continue
            t0, t1, L = r['dep'][i], r['arr'][i + 1], pth[-1][1]
            for s, km in pth[1:-1]:
                out[s].append([r['id'], int(t0 + (t1 - t0) * km / L + .5)])
    return {str(s): sorted(v) for s, v in sorted(out.items())}


def main():
    D = G.Data(ROOT)
    p = os.path.join(RAW, '_labels.json')
    labels = json.load(open(p)) if os.path.exists(p) else {}
    xy = [G.st_xy(D, i) for i in range(len(D.st))]
    grid = collections.defaultdict(list)            # stations by 0.1 degree cell
    for i, (la, lo) in enumerate(xy):
        grid[la // 10000, lo // 10000].append(i)
    res = {'version': 1, 'source': 'Places: © OpenStreetMap contributors, ODbL 1.0; some names from Wikidata, CC0', 'types': {}, 'at': {}}
    for ty, (files, far, most) in TYPES.items():
        rows, seen = [], set()
        for f in files:
            for e in load(f):
                t, c = e.get('tags', {}), pos(e)
                if not c or not t.get('name'):
                    continue
                allnm = ' '.join(v for k, v in t.items() if k.startswith('name')) + ' craft=%s' % t.get('craft', '')
                if ty in KEEP and not re.search(KEEP[ty], allnm) or ty.rstrip('+') in DROP and re.search(DROP[ty.rstrip('+')], allnm):
                    continue
                known = bool(t.get('wikidata') or t.get('wikipedia') or t.get('tourism') in ('attraction', 'museum'))
                if (ty.endswith('+') or ty == 'garden' and f == 'park') and not known:
                    continue
                nm, ok = name_of(t, labels)
                if not nm or len(nm) > 46 or ty == 'garden' and re.search(r'Station$|Residence|駅', nm):
                    continue
                q = (int(round(c[0] * 100000)), int(round(c[1] * 100000)))
                k = (nm, q[0] // 300, q[1] // 300)
                if k in seen:
                    continue
                seen.add(k)
                rows.append((nm, q[0], q[1], int(known), ok))
        near = collections.defaultdict(list)
        for j, r in enumerate(rows):
            a, b = r[1] // 10000, r[2] // 10000
            span = 2 if far > 35 else 1
            for da in range(-span, span + 1):
                for db in range(-span, span + 1):
                    for s in grid.get((a + da, b + db), ()):
                        m = G.way_mins(xy[s], r[1:3])
                        if m <= far:
                            near[s].append((m + (0 if r[4] else 5), m, j))
        used, at = {}, {}
        for s in sorted(near):
            v = sorted(near[s])
            pick, names = [], set()
            for _, m, j in v:
                if rows[j][0] in names:
                    continue
                names.add(rows[j][0]); pick.append(j)
                if len(pick) == most:
                    break
            kn = next((j for _, m, j in v if rows[j][3] and rows[j][0] not in names), None)
            if kn is not None and not any(rows[j][3] for j in pick) and len(pick) >= 2:
                pick[-1] = kn                       # one well-known place within reach is always on the list
            at[str(s)] = [used.setdefault(j, len(used)) for j in pick]
        res['types'][ty] = [list(rows[j][:4]) for j in used]
        res['at'][ty] = at
        import statistics
        first = [G.way_mins(xy[int(s)], rows[list(used)[v[0]]][1:3]) for s, v in list(at.items())[:4000]] if at else [0]
        print('%-10s %6d places, %5d used, %4d stations, nearest: median %d min, readable %d%%, known %d%%' % (
            ty, len(rows), len(used), len(at), statistics.median(first), 100 * sum(1 for j in used if rows[j][4]) / max(1, len(used)),
            100 * sum(1 for j in used if rows[j][3]) / max(1, len(used))))
    res['through'] = through(D)
    print('Shinkansen running through:', len(res['through']), 'stations')
    f = os.path.join(ROOT, 'data', 'places.json')
    json.dump(res, open(f, 'w'), ensure_ascii=False, separators=(',', ':'))
    print(os.path.getsize(f), 'bytes')


if __name__ == '__main__':
    labels_fetch() if sys.argv[1:] == ['labels'] else main()
