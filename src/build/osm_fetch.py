#!/usr/bin/env python3
"""Real places in Japan from OpenStreetMap (ODbL), one tag per file -> data/raw/places/<name>.json (rules 25, 29 Dec 2026).

  python3 build/osm_fetch.py [name ...]

One request at a time, to whichever public Overpass server answers, with a pause between requests."""
import json, os, subprocess, sys, time
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'raw', 'places')
UA = 'JapanoramaRaceBot/1.0 (personal game; https://github.com/JeffreyPauletto/JL)'
HOSTS = ['https://maps.mail.ru/osm/tools/overpass', 'https://overpass.kumi.systems', 'https://overpass.private.coffee']
Q = {
    'lighthouse': '["man_made"="lighthouse"]["name"]',
    'waterfall': '["waterway"="waterfall"]["name"]',
    'cape': '["natural"="cape"]["name"]',
    'bath': '["amenity"="public_bath"]["name"]',
    'brewery': '["craft"="sake"]["name"]|["industrial"="brewery"]["name"]|["craft"="brewery"]["name"]|["craft"="sake_brewery"]["name"]|["microbrewery"="yes"]["name"]',
    'castle': '["historic"="castle"]["name"]',
    'museum': '["tourism"="museum"]["name"]',
    'viewpoint': '["tourism"="viewpoint"]["name"]',
    'peak': '["natural"="peak"]["name"]',
    'bowling': '["leisure"="bowling_alley"]["name"]',
    'arcade': '["leisure"="amusement_arcade"]["name"]',
    'karaoke': '["amenity"="karaoke_box"]["name"]',
    'post': '["amenity"="post_office"]["name"]',
    'ferris': '["attraction"="big_wheel"]["name"]',
    'garden': '["leisure"="garden"]["name"]["tourism"]|["leisure"="garden"]["name"]["wikidata"]',
    'park': '["leisure"="park"]["name"]["wikidata"]|["leisure"="park"]["name:en"]',
    'beach': '["natural"="beach"]["name"]',
    'temple': '["amenity"="place_of_worship"]["religion"="buddhist"]["name"]',
    'shrine': '["amenity"="place_of_worship"]["religion"="shinto"]["name"]',
}
AREA = 'area["ISO3166-1"="JP"][admin_level=2]->.jp;'


def ask(q, t=300):
    for rnd in range(3):
        for h in HOSTS:
            p = os.path.join(OUT, '_tmp.json')
            r = subprocess.run(['curl', '-s', '-m', str(t + 30), '-A', UA, '-o', p, '-w', '%{http_code}', '--data-urlencode', 'data=' + q,
                                h + '/api/interpreter'], capture_output=True, text=True)
            ok = r.stdout == '200'
            if ok:
                try:
                    d = json.load(open(p))
                    if not d.get('remark') and 'elements' in d:
                        return d, h
                    print('   ', h, 'remark', str(d.get('remark'))[:100], flush=True)
                except ValueError:
                    print('   ', h, 'unreadable', flush=True)
            else:
                print('   ', h, r.stdout, flush=True)
            time.sleep(6)
        time.sleep(30)
    return None, None


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    for n in sys.argv[1:] or Q:
        f = os.path.join(OUT, n + '.json')
        if os.path.exists(f):
            continue
        body = ''.join('nwr%s(area.jp);' % x for x in Q[n].split('|'))
        t0 = time.time()
        d, h = ask('[out:json][timeout:300][maxsize:1073741824];%s(%s);out center tags;' % (AREA, body))
        if d is None:
            print(n, 'FAILED', flush=True)
            continue
        json.dump(d['elements'], open(f, 'w'), ensure_ascii=False)
        e = d['elements']
        print('%-11s %6d  en %5d  %.1f MB  %.0f s  %s' % (n, len(e), sum(1 for x in e if x.get('tags', {}).get('name:en')), os.path.getsize(f) / 1e6,
                                                          time.time() - t0, h), flush=True)
        time.sleep(8)
