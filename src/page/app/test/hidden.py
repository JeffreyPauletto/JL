"""Hidden attempts on the page (rules 26, 29 Dec 2026): goes through every screen at every decision of recorded races and reports
any sign of what the bot is attempting. tests/t_live_ref.py records the races (/tmp/lab/states_<race>.json) and notes what the
bot was at. Races recorded before rules 26 (their documents still say it) go in the way the app takes them in: scrubPub.

    python3 page/app/test/hidden.py <race> [race ...]        PORT=8772"""
import asyncio, collections, gzip, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lab import Lab
from live import SET
TXT = """()=>{const out=[];const add=(w,e)=>{if(!e)return;const c=e.cloneNode(true);c.querySelectorAll('svg text').forEach(x=>x.append(' '));
  out.push([w,[...e.querySelectorAll('li,dd,dt,p,h2,h3,button,span,b,summary,td,div.note,text')].filter(x=>!x.querySelector('li,p,div')).map(x=>x.textContent.trim()).filter(Boolean)
   .concat([...e.querySelectorAll('[title],[aria-label]')].map(x=>(x.getAttribute('title')||'')+' '+(x.getAttribute('aria-label')||''))).join('\\n')])};
 add('header',document.querySelector('.top')||document.querySelector('header'));add('decision',$('decide'));add('map',$('mapSvg'));
 const t0=S.sideTab;for(const [k] of SIDES){S.sideTab=k;renderSide();add('tab '+k,$('sidePanel'))}S.sideTab=t0;renderSide();
 if(planOn())for(const t of ['travel','chal','cards','wait','route']){openTool(t,false);add('tool '+t,$('planPanel'));}
 return out}"""


async def main(races):
    bad, C = [], collections.Counter()
    async with Lab(int(os.environ.get('PORT', 8772)), 412, 860, 'light', 1, True) as L:
        names = await L.pg.evaluate("Object.fromEntries(Object.entries(CH).map(([k,v])=>[k,v.name]))")
        for r in races:
            f = '/tmp/lab/states_%s.json' % r
            sts = json.load(open(f)) if os.path.exists(f) else json.load(gzip.open(r))
            for i, s in enumerate(sts):
                if not s.get('V') or (s['pub'].get('phase') != 'running'):
                    continue
                old = not s['pub'].get('hide_att')
                bot = s.get('bot')
                if old:
                    w = s['pub']['teams']['claude']['where']
                    bot = w['c'] if w['mode'] == 'chal' else None
                    s = dict(s, pub=await L.pg.evaluate("p=>scrubPub(p)", s['pub']))
                    s['V'] = dict(s['V'], news=None, effects=None)
                await L.pg.evaluate(SET, [s, None, False])
                C['decisions'] += 1
                C['bot attempting'] += bool(bot)
                for where, txt in await L.pg.evaluate(TXT):
                    if where != 'tab rules' and re.search(r'attempting|same challenge', txt, re.I):
                        bad.append((r, i, where, re.search(r'.*(?:attempting|same challenge).*', txt, re.I).group(0)[:140]))
                    if re.search(r'undefined|NaN|\bnull\b|\[object', txt):
                        bad.append((r, i, where, re.search(r'.*(?:undefined|NaN|\bnull\b|\[object).*', txt).group(0)[:140]))
                    if re.search(r'^(?:Only you)?(?:The bot|Claude bot|Bot) (?:starts|gave up|failed|lost ["“])', txt, re.M):
                        bad.append((r, i, where, 'bot attempt in the news'))
                    if bot and where in ('header', 'map', 'tab rival', 'tab stops', 'tab prefs', 'tool wait') and names[bot] in txt:
                        me = (s['V'].get('mine') or {}).get('where') or s['pub']['teams']['jeff']['where']
                        if not (where == 'header' and me.get('c') == bot):
                            bad.append((r, i, where, 'names what the bot is at: ' + names[bot]))
                if L.errs:
                    bad.append((r, i, 'script', L.errs[:2])); L.errs.clear()
    print(dict(C)); print('PASS' if not bad else 'FAIL %d' % len(bad))
    for b in bad[:15]:
        print(b)

if __name__ == '__main__':
    asyncio.run(main(sys.argv[1:]))
