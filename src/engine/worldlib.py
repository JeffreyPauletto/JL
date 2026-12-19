"""Shared world helpers: load the static world, look stations up by name, great-circle distance."""
import json, math, os, unicodedata, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def fold(s):
    return ''.join(c for c in unicodedata.normalize('NFKD', s) if not unicodedata.combining(c)).lower().replace(' ', '-')


def hav(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


class World:
    def __init__(self, path=None):
        self.W = json.load(open(path or os.path.join(ROOT, 'data', 'world_static.json')))
        self.st = self.W['stations']
        self.lines = self.W['lines']
        self.by_en = collections.defaultdict(list)
        for i, s in enumerate(self.st):
            base = s['en'].split(' (')[0] if s['en'].endswith(')') else s['en']
            self.by_en[s['en']].append(i)
            if base != s['en']:
                self.by_en[base].append(i)
        self.by_fold = collections.defaultdict(list)
        for k, v in self.by_en.items():
            self.by_fold[fold(k)].extend(v)
        self.line_by_en = {l['en']: l['id'] for l in self.lines}

    def find(self, spec):
        """'Name' or 'Name@prefId' -> station index (exact name first, then accent-folded)."""
        if spec.startswith('ja:'):
            c = [i for i, s in enumerate(self.st) if s['ja'] == spec[3:]]
            if len(c) != 1:
                raise KeyError('%s: %d candidates' % (spec, len(c)))
            return c[0]
        nm, _, pf = spec.partition('@')
        c = list(dict.fromkeys(self.by_en.get(nm) or self.by_fold.get(fold(nm)) or []))
        if pf:
            c = [i for i in c if self.st[i]['pref'] == int(pf)]
        if len(c) != 1:
            raise KeyError('%s: %d candidates %s' % (spec, len(c), [(self.st[i]['en'], self.st[i]['pref']) for i in c]))
        return c[0]

    def suggest(self, nm, n=5):
        import difflib
        return difflib.get_close_matches(nm, list(self.by_en), n=n, cutoff=0.6)

    def coord(self, i):
        return self.st[i]['lat'], self.st[i]['lon']
