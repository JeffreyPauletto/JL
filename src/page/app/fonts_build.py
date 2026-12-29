"""Subset the app's text fonts (28 Dec 2026): python3 page/app/fonts_build.py <dir with the google/fonts TTFs>
Bundled so the app looks right with no network (before, they came from Google Fonts and were kept only after an online visit).
Zen Kaku Gothic New 700/900 also carries every station name's Japanese characters. All SIL OFL 1.1 (fonts/OFL-*.txt)."""
import json, os, re, subprocess, sys, shutil
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE)); SRC = sys.argv[1]; OUT = os.path.join(HERE, 'fonts')
race = open(os.path.join(HERE, 'data.js'), encoding='utf-8').read()
line = lambda n: json.loads(re.search(r'^const %s=(.*?);?$' % n, race, re.M).group(1))
ja = set(''.join(s[1] for s in line('ST'))) | set(''.join(v[1] for v in line('PF').values())) | set('駅号次は発着時分日月火水木金土祝走難速地挑札季')   # the last seven: achievement medals
latin = 'U+0020-007E,U+00A0-017F,U+0304,U+2010-2015,U+2018-201F,U+2022,U+2026,U+2030,U+2032,U+2033,U+2190-2193,U+2212,U+00D7,U+2248,U+2260,U+2713,U+2715'
def sub(src, dst, extra=''):
    args = [sys.executable, '-m', 'fontTools.subset', src, '--unicodes=' + latin, '--layout-features=*', '--flavor=woff2', '--output-file=' + os.path.join(OUT, dst)]
    if extra: args.append('--text=' + extra)
    subprocess.run(args, check=True); print(dst, os.path.getsize(os.path.join(OUT, dst)))
def macrons(src, dst):
    """Zen Kaku Gothic New has a macron but no letters with one, and station names need them (Nishi-Ōyama, Ōmiya, Kōfu):
    each long vowel is its own letter plus the font's macron, centred above it."""
    from fontTools.ttLib import TTFont
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    f = TTFont(src); cm = f.getBestCmap(); gs = f.getGlyphSet(); glyf = f['glyf']; order = f.getGlyphOrder()[:]
    mtx = [f[t] for t in ('hmtx', 'vmtx') if t in f]; [t.metrics for t in mtx]; [glyf[n] for n in order]   # load before the order changes
    mac = cm[0xAF]; bp = BoundsPen(gs); gs[mac].draw(bp); m0 = bp.bounds
    for ch, base in zip('āēīōūĀĒĪŌŪ', ['a', 'e', 0x131, 'o', 'u', 'A', 'E', 'I', 'O', 'U']):
        if ord(ch) in cm: continue
        b = cm[base if isinstance(base, int) else ord(base)]; bp = BoundsPen(gs); gs[b].draw(bp); q = bp.bounds; up = ch.isupper()
        k = min(1.3, max(0.85, (q[2] - q[0]) * 0.56 / (m0[2] - m0[0]))) if ch not in 'īĪ' else 0.9
        dx = (q[0] + q[2]) / 2 - k * (m0[0] + m0[2]) / 2; dy = 185 if up else -20
        pen = TTGlyphPen(gs); pen.addComponent(b, (1, 0, 0, 1, 0, 0)); pen.addComponent(mac, (k, 0, 0, 1, round(dx), dy))
        n = 'uni%04X' % ord(ch); order.append(n); f.setGlyphOrder(order); glyf[n] = pen.glyph(); 
        for t in mtx: t.metrics[n] = t.metrics[b]
        for t in f['cmap'].tables:
            if t.isUnicode(): t.cmap[ord(ch)] = n
    f['maxp'].numGlyphs = len(order); f.save(dst); return dst
os.makedirs(OUT, exist_ok=True)
J = ''.join(sorted(ja))
sub(macrons(os.path.join(SRC, 'ZenKakuGothicNew-Black.ttf'), '/tmp/zen-900.ttf'), 'zen-900.woff2', J)
sub(macrons(os.path.join(SRC, 'ZenKakuGothicNew-Bold.ttf'), '/tmp/zen-700.ttf'), 'zen-700.woff2', J)
subprocess.run([sys.executable, '-m', 'fontTools', 'varLib.instancer', os.path.join(SRC, 'InstrumentSans.ttf'), 'wdth=100', '-o', '/tmp/instr-wght.ttf'], check=True, capture_output=True)
sub('/tmp/instr-wght.ttf', 'instrument-var.woff2')
for w in (400, 500, 600): sub(os.path.join(SRC, 'PlexMono-%d.ttf' % w), 'plexmono-%d.woff2' % w)
for f in os.listdir(SRC):
    if f.startswith('OFL-'): shutil.copy(os.path.join(SRC, f), os.path.join(OUT, f))
print(len(ja), 'Japanese characters')
