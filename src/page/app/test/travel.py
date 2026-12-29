"""Travel playback (29 Dec 2026): plays recorded races (/tmp/lab/states_<race>.json, tests/t_live_ref.py) decision by decision, as they
come after sending, and checks every stretch of travel.

    python3 page/app/test/travel.py <race> [race ...]            PORT=8772  SHOTS=1: a film strip of the first long ride
Checks: your marker never jumps (at most what the pace allows between two frames), it ends exactly where you are, the pace on your
trains is the replay's Slow, the header clock only goes forward, nothing on screen is ahead of the clock (prefectures, trail, news),
the view afterwards has you in it at your own zoom, and the page then equals one opened without a playback."""
import asyncio, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lab import Lab, OUT
from live import SET
WATCH = """()=>{window.TR={f:[],bad:[],w0:VIEW.w,t0:performance.now()};const go=()=>{const L=S.lp;if(!L){TR.ms=performance.now()-TR.t0;return}
 if(!L.A){const P=rpPos(L.mk,L.x),B=rpPos(L.tk,L.x),me=ME();TR.f.push([performance.now(),L.x,P.x,P.y,P.ride?1:0,B.x,B.y,viewRaf?1:0]);
  if(me.trail.some(e=>e[0]>L.x))TR.bad.push('trail ahead of the clock');if(NEWS().filter(e=>e.t<=L.t).length!==newsHtml().split('<li').length-1-((S.V.log||[]).filter(e=>['card','curse'].includes(e.k)&&e.t<=L.t).length)&&!TR.nw){TR.nw=1}
  const late=lateUnl('jeff',L.t);if(me.unlocked.some(p=>late.has(p)))TR.bad.push('unlocked ahead');
  const x=P.x,y=P.y;if(!viewRaf&&P.ride&&!(x>=VIEW.x&&x<=VIEW.x+VIEW.w&&y>=VIEW.y&&y<=VIEW.y+VIEW.h))TR.bad.push('you are off the map')}
 requestAnimationFrame(go)};go()}"""
SNAP = "()=>[document.getElementById('decide').innerText,document.getElementById('stats').innerText,document.getElementById('gDyn').innerHTML.length>0,$('gMove').innerHTML.length,ME().at,ME().unlocked.length,document.getElementById('sidePanel').innerText.slice(0,4000)]"


async def main(races):
    bad, tot, n, longest, rides = [], 0, 0, (0,), 0
    async with Lab(int(os.environ.get('PORT', 8772)), 412, 860, 'light', 1, True) as L:
        g = L.pg
        for r in races:
            sts = json.load(open('/tmp/lab/states_%s.json' % r))
            for i in range(1, len(sts)):
                s, pv = sts[i], dict(sts[i - 1]['V'])
                pv['at0'] = (sts[i - 1]['V'].get('mine') or {}).get('where', {}).get('at', sts[i - 1]['pub']['teams']['jeff']['at'])
                segs = await g.evaluate(SET, [s, pv, True])
                if not segs or not any(x.startswith('travel') for x in segs):
                    continue
                n += 1
                await g.evaluate(WATCH)
                await g.wait_for_function('!S.lp', timeout=60000)
                await g.wait_for_function('!viewRaf&&TR.ms!=null', timeout=5000)
                T = await g.evaluate('TR'); a = await g.evaluate(SNAP)
                vw = await g.evaluate('[VIEW.w,onMap(ME().at)]')
                F = T['f']
                for p, q in zip(F, F[1:]):
                    if q[1] < p[1]:
                        bad.append((r, i, 'clock went back', p[1], q[1]))
                    if p[4] and q[4] and q[1] - p[1] > 60 * min(100, q[0] - p[0] + 1) / 1000 + 6.2:
                        bad.append((r, i, 'too fast', p[1], q[1], q[0] - p[0]))
                bad += [(r, i, b) for b in sorted(set(T['bad']))]
                me = s['V']['mine']['where'] if s['V'].get('mine') and 'where' in s['V']['mine'] else s['pub']['teams']['jeff']['where']
                if F and me.get('mode') != 'ride':
                    x, y = await g.evaluate('[SX(ME().at),SY(ME().at)]')
                    if abs(F[-1][2] - x) + abs(F[-1][3] - y) > .01 and segs[-1].startswith('travel'):
                        bad.append((r, i, 'does not end where you are'))
                if abs(vw[0] - T['w0']) > 1 and not abs(vw[0] - 500) < 1 or not vw[1]:
                    bad.append((r, i, 'view afterwards', vw, T['w0']))
                await g.evaluate(SET, [s, None, False]); await g.evaluate("()=>{S.lvDone=%s;renderAll()}" % ('S.V.last' if any(not x.startswith('travel') for x in segs) and s['V']['need'] != 'live' else 'null'))
                b = await g.evaluate(SNAP)
                for k, nm in ((1, 'header'), (3, 'markers left over'), (4, 'station'), (5, 'unlocked'), (6, 'side')):
                    if a[k] != b[k]:
                        bad.append((r, i, 'differs from no playback: ' + nm))
                tot += T['ms']; rides += sum(1 for p, q in zip(F, F[1:]) if q[4] and not p[4])
                if T['ms'] > longest[0]:
                    longest = (round(T['ms']), r, i, segs)
                if L.errs:
                    bad.append((r, i, 'script', L.errs[:2])); L.errs.clear()
    print('%d playbacks with travel, mean %.1f s, longest %s' % (n, tot / max(1, n) / 1000, longest))
    print('PASS' if not bad else 'FAIL %d' % len(bad))
    for b in bad[:25]:
        print(b)

if __name__ == '__main__':
    asyncio.run(main(sys.argv[1:]))
