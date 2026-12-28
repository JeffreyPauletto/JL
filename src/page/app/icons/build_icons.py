"""Build the app's icon font (28 Dec 2026): python3 page/app/icons/build_icons.py [noto-emoji files dir]

fonts/jn-icons.woff2 holds one glyph per pictogram in assign.py at private-use code points (so no phone swaps in its colour
emoji), and icons.json maps challenge ids, card types and button names to them. Drawings: Noto Emoji (one-colour, weight 600,
Copyright Google LLC, SIL Open Font License 1.1, npm @fontsource/noto-emoji 5.x) and custom.py (drawn for this game).
Needs: fonttools, brotli, picosvg, skia-pathops."""
import glob, json, os, sys
import pathops
from fontTools.fontBuilder import FontBuilder
from fontTools.misc.transform import Transform
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.recordingPen import DecomposingRecordingPen, RecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.svgLib.path import parse_path
from fontTools.ttLib import TTFont
from picosvg.svg import SVG
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from assign import CARD, CHAL, UI
from custom import CUSTOM
SRC = sys.argv[1] if len(sys.argv) > 1 else '/tmp/ui/fonts/pk/node_modules/@fontsource/noto-emoji/files'
UPM, BOX, CY = 2048, 1960, 819            # drawings fill 1960 of 2048 units, centred on the line box

noto = {}
for f in sorted(glob.glob(os.path.join(SRC, 'noto-emoji-*-600-normal.woff2'))):
    if '-emoji-600' in f:
        continue
    t = TTFont(f); gs = t.getGlyphSet()
    for cp, n in t.getBestCmap().items():
        noto.setdefault(cp, (gs, n))


def drawing(name):
    """A RecordingPen with the pictogram, y up."""
    if name in CUSTOM:
        out = pathops.Path()
        for sh in SVG.fromstring(CUSTOM[name]).topicosvg().shapes():
            p = pathops.Path(); parse_path(sh.as_path().d, p.getPen())
            white = str(sh.fill).lower() in ('#fff', '#ffffff', 'white')
            out = pathops.op(out, p, pathops.PathOp.DIFFERENCE if white else pathops.PathOp.UNION)
        rec = RecordingPen(); out.draw(TransformPen(rec, (1, 0, 0, -1, 0, 48)))
        return rec
    cp = [ord(c) for c in name if c != '\ufe0f']
    assert len(cp) == 1 and cp[0] in noto, name
    gs, n = noto[cp[0]]
    rec = DecomposingRecordingPen(gs); gs[n].draw(rec)
    return rec


names = sorted(set(CHAL.values()) | set(CARD.values()) | set(UI.values()))
code = {n: 0xE100 + i for i, n in enumerate(names)}
fb = FontBuilder(UPM, isTTF=True)
order = ['.notdef'] + ['i%d' % i for i in range(len(names))]
fb.setupGlyphOrder(order)
fb.setupCharacterMap({code[n]: 'i%d' % i for i, n in enumerate(names)})
glyphs = {'.notdef': TTGlyphPen(None).glyph()}
for i, n in enumerate(names):
    rec = drawing(n)
    bp = BoundsPen(None); rec.replay(bp); x0, y0, x1, y1 = bp.bounds
    k = BOX / max(x1 - x0, y1 - y0)
    tr = Transform(k, 0, 0, k, UPM / 2 - k * (x0 + x1) / 2, CY - k * (y0 + y1) / 2)
    tt = TTGlyphPen(None); rec.replay(TransformPen(Cu2QuPen(tt, 1.0, reverse_direction=n in CUSTOM), tr))
    glyphs['i%d' % i] = tt.glyph()
fb.setupGlyf(glyphs)
# the left side bearing must be the drawing's own left edge, or browsers push every narrow drawing to the left
fb.setupHorizontalMetrics({g: (UPM, getattr(fb.font['glyf'][g], 'xMin', 0) or 0) for g in order})
fb.setupHorizontalHeader(ascent=1843, descent=-205)
fb.setupOS2(sTypoAscender=1843, sTypoDescender=-205, sTypoLineGap=0, usWinAscent=1843, usWinDescent=205)
fb.setupNameTable({'familyName': 'JN Icons', 'styleName': 'Regular',
                   'copyright': 'Pictograms from Noto Emoji, Copyright 2013 Google LLC; others drawn for Japanorama',
                   'licenseDescription': 'SIL Open Font License, Version 1.1', 'licenseInfoURL': 'https://openfontlicense.org'})
fb.setupPost()
out = os.path.join(HERE, '..', 'fonts', 'jn-icons.woff2'); os.makedirs(os.path.dirname(out), exist_ok=True)
fb.font.flavor = 'woff2'; fb.save(out)
ch = lambda n: chr(code[n])
json.dump({'chal': {k: ch(v) for k, v in CHAL.items()}, 'card': {k: ch(v) for k, v in CARD.items()}, 'ui': {k: ch(v) for k, v in UI.items()}},
          open(os.path.join(HERE, 'icons.json'), 'w'), ensure_ascii=True, separators=(',', ':'))
print('%d pictograms, %d bytes' % (len(names), os.path.getsize(out)))
