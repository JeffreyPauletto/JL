# saves on GitHub, two devices against a stand-in for its API (its answers as GitHub documents them; reading is also tested against GitHub itself, ghread.py)
import asyncio, base64, hashlib, json, os, re, sys, threading, time
from playwright.async_api import async_playwright
PORT=int(os.environ.get('PORT',8772)); OUT=os.environ.get('OUT','/tmp/ui')
TOK='github_pat_'+'A'*40; ok=True
def check(w,c,x=''):
    global ok; ok&=bool(c); print('PASS' if c else 'FAIL',w,x if not c else '')
class Hub:
    def __init__(s): s.files={'README.md':b'x','profiles.json':b'{"app":"japanorama-saves","v":1,"profiles":[]}'}; s.log=[]; s.good={TOK:'write'}; s.down=False; s.move=0; s.commits=[]
    sha=staticmethod(lambda b:hashlib.sha1(b'blob %d\0'%len(b)+b).hexdigest())
    async def on(s,route):
        q=route.request; H={'access-control-allow-origin':'*','content-type':'application/json'}
        if q.method=='OPTIONS': return await route.fulfill(status=204,headers=H|{'access-control-allow-headers':'authorization,content-type,accept','access-control-allow-methods':'GET,PUT,POST'})
        if s.down: return await route.abort()
        p=q.url.split('/repos/JeffreyPauletto/JL')[1]; s.log.append((q.method,p.split('?')[0])); a=(await q.all_headers()).get('authorization','')
        say=lambda c,d:route.fulfill(status=c,headers=H,body=d if isinstance(d,(str,bytes)) else json.dumps(d))
        may=s.good.get(a.replace('Bearer ',''))
        if not may: return await say(401,{'message':'Bad credentials'})
        if q.method=='GET' and p.startswith('/git/trees/saves'): return await say(200,{'tree':[{'path':'races','type':'tree','sha':'0'}]+[{'path':k,'type':'blob','sha':s.sha(v)} for k,v in s.files.items()]})
        if q.method=='GET' and p.startswith('/git/blobs/'): return await say(200,next(v for v in s.files.values() if s.sha(v)==p.split('/')[-1]))
        if may!='write': return await say(403,{'message':'Resource not accessible by personal access token'})
        if q.method=='POST' and p=='/git/blobs': return await say(201,{'sha':'1'})
        d=json.loads(q.post_data); f=p.replace('/contents/',''); assert d['branch']=='saves'
        if s.move>0: s.move-=1; return await say(409,{'message':'is at 111 but expected 222'})
        if f in s.files and 'sha' not in d: return await say(422,{'message':'Invalid request.\n\n"sha" wasn\'t supplied.'})
        if f in s.files and d['sha']!=s.sha(s.files[f]): return await say(409,{'message':f+' does not match '+d['sha']})
        s.files[f]=base64.b64decode(d['content']); s.commits.append(d['message']); return await say(201 ,{'content':{'sha':s.sha(s.files[f])}})
async def dev(b,hub,w=412,h=860,android=False,dark=False):
    ctx=await b.new_context(viewport={'width':w,'height':h},is_mobile=w<800,has_touch=True,service_workers='block',color_scheme='dark' if dark else 'light',**({'user_agent':'Mozilla/5.0 (Linux; Android 15) Chrome/140 Mobile'} if android else {}))
    g=await ctx.new_page(); g.errs=[]; g.on('pageerror',lambda e:g.errs.append(str(e))); await ctx.route('**/photos/**',lambda r:r.abort()); await ctx.route('https://api.github.com/**',hub.on)
    await g.goto('http://localhost:%d/'%PORT); await ready(g); return ctx,g
async def ready(g): await g.wait_for_function("APP.ready&&!APP.busy&&APP.prof",timeout=120000); await g.wait_for_timeout(300); await g.wait_for_function("!APP.busy",timeout=120000)
async def settled(g): await g.wait_for_function("!APP.sync.run&&!APP.busy&&!/Syncing/.test(($('apSync')||{}).textContent||'')",timeout=60000); await g.wait_for_timeout(250)
async def connect(g,tok=TOK):
    if await g.evaluate("$('appDrawer').hidden"): await g.tap('#appMenuBtn')
    if await g.locator('#apSyncOn').count(): await g.tap('#apSyncOn')
    await g.fill('#apTok',tok); await g.tap('#apTokGo'); await settled(g)
async def quick(g,level='easy'):
    # a whole race with the referee playing both seats, finished as a turn of the page would
    await g.evaluate("closeDrawer()"); await g.evaluate("newRace()"); await ready(g); await g.tap('[data-join=%s]'%level); await g.wait_for_function("S.pub&&S.V&&!APP.busy",timeout=120000)
    return await g.evaluate("""async()=>{const race=APP.race;for(;;){const doc=await wcall('bot_orders',{race,key_b64:S.keyB64});const r=await wcall('orders',{race,doc});APP.docs=r.docs;if(r.docs.public.phase==='finished')break}
      await closeOut(race);await refreshRaces();ldbFireRace();renderAll();return race}""")
txt=lambda g:g.evaluate("($('apSync')||{}).innerText||''")
page=lambda g:g.evaluate("(async()=>{const h=await wcall('season_cached');return JSON.parse(h.split('const DATA=')[1].split(';\\n')[0])})()")
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(); hub=Hub(); c1,ph=await dev(b,hub,android=True); c2,pc=await dev(b,hub,1280,860,dark=True)
        check('nothing is sent before a device is connected',not hub.log); await ph.tap('#appMenuBtn'); await ph.screenshot(path=OUT+'/s_off.png'); await ph.tap('#apSyncOn'); await ph.evaluate("$('apSync').scrollIntoView({block:'center'})"); await ph.screenshot(path=OUT+'/s_form.png')
        F=await ph.evaluate("Object.fromEntries(new URL(document.querySelector('#apSync a').href).searchParams)"); check('the token form asks for what GitHub grants: at most 365 days, contents only',0<int(F['expires_in'])<365 and F['contents']=='write' and F['target_name']=='JeffreyPauletto' and set(F)=={'name','description','target_name','expires_in','contents'},F)
        for t,w in (('ghp_'+'a'*36,'all your repositories'),('hello','does not look like'),('github_pat_'+'B'*40,'does not know this token')): await connect(ph,t); check('refused: '+w,w in await txt(ph),await txt(ph))
        hub.good['github_pat_'+'R'*40]='read'; await connect(ph,'github_pat_'+'R'*40); check('a token that may only read is caught at once','cannot save to JL' in await txt(ph)); await ph.screenshot(path=OUT+'/s_bad.png')
        await connect(ph); check('phone connected','Up to date: 0 races' in await txt(ph),await txt(ph)); check('its token is not in the state it keeps',TOK not in await ph.evaluate("lsGet('jljn-gh-state')")); await connect(pc)
        a1=await quick(ph); await settled(ph); check('finished on the phone: saved by itself',a1=='a1' and 'races/a1.json' in hub.files,list(hub.files)); open(OUT+'/save_a1.json','wb').write(hub.files['races/a1.json']); s=json.loads(hub.files['races/a1.json']); check('what is saved',set(s)=={'app','v','race','profile','pname','season','sname','result','att','before','dev','saved'} and len(s['before'])==23,list(s)); print('   save of %d KB'%(len(hub.files['races/a1.json'])//1024),hub.commits)
        await pc.evaluate("APP.sync.at=0;document.dispatchEvent(new Event('visibilitychange'))"); await pc.wait_for_timeout(300); await settled(pc)
        check('looking at the desktop again brings it in',await pc.evaluate("APP.results.some(r=>r.race==='a1')")); x,y=await page(ph),await page(pc); check('same Season records on both',x==y); check('same Achievements on both',await ph.evaluate("wcall('ach_cached')")==await pc.evaluate("wcall('ach_cached')"))
        check('same finish summary on both',await ph.evaluate("wcall('fin_race',{race:'a1'})")==await pc.evaluate("wcall('fin_race',{race:'a1'})")); n=len(hub.commits)
        # offline on the plane: two races, and a new season on the desktop meanwhile
        hub.down=True; await c1.set_offline(True); await quick(ph,'medium'); await settled(ph); await ph.evaluate("openDrawer()"); check('without a network it waits','1 race still to save' in await txt(ph),await txt(ph)); await ph.evaluate("$('apSync').scrollIntoView({block:'center'})"); await ph.screenshot(path=OUT+'/s_wait.png'); hub.down=False
        d1=await quick(pc,'hard'); await settled(pc); check('desktop race saved',d1=='d1' and 'races/d1.json' in hub.files); await pc.evaluate("profAdd('season','Season 2')"); await pc.wait_for_timeout(500); await settled(pc); check('a new season is saved',b'Season 2' in hub.files['profiles.json'])
        hub.move=2; await c1.set_offline(False); await ph.evaluate("window.dispatchEvent(new Event('online'))"); await ph.wait_for_timeout(2000); await settled(ph); check('back online: it goes up, after two refusals because the branch moved','races/a2.json' in hub.files and await ph.evaluate("APP.results.some(r=>r.race==='d1')"),(list(hub.files),await txt(ph)))
        check('and the season arrives',await ph.evaluate("APP.prof.profiles[0].seasons.map(s=>s.name).join()")=='Season 1,Season 2'); await ph.evaluate("openDrawer()"); await ph.evaluate("$('apSync').scrollIntoView({block:'center'})"); await ph.screenshot(path=OUT+'/s_ok.png')
        # the desktop plays in Season 2, a third profile appears, everything ends the same
        s2=await quick(pc,'easy'); await settled(pc); await pc.evaluate("profAdd('player','Zoë')"); await pc.wait_for_timeout(500); await settled(pc); await pc.evaluate("profSet('jeff','main')"); await ready(pc); await ph.evaluate("ghSync()"); await settled(ph); await pc.evaluate("ghSync()"); await settled(pc)
        check('all saved: 4 races',sorted(k for k in hub.files if 'races/' in k)==['races/a1.json','races/a2.json','races/d1.json','races/%s.json'%s2]); x,y=await page(ph),await page(pc); check('Season 1 is the same on both, without the Season 2 race',x==y and s2 not in json.dumps(x) and 'd1' in json.dumps(x) and 'a2' in json.dumps(x)); check('both players on both',await ph.evaluate("APP.prof.profiles.map(p=>p.name).join()")=='Jeff,Zoë')
        await ph.evaluate("profSet('jeff','season-2')"); await ready(ph); check('Season 2 has it',await ph.evaluate("APP.results.map(r=>r.race).join()")==s2,await ph.evaluate("APP.results.map(r=>r.race).join()")); await ph.evaluate("profSet('jeff','main')"); await ready(ph)
        n=len(hub.commits); hub.log.clear(); await ph.evaluate("ghSync()"); await settled(ph); await pc.evaluate("ghSync()"); await settled(pc); check('nothing new: one question each, nothing written',hub.log==[('GET','/git/trees/saves')]*2 and len(hub.commits)==n,hub.log)
        # a third device that also calls itself a, with an a1 of its own from before
        c3,t3=await dev(b,hub,android=True); await quick(t3); await connect(t3); T=await txt(t3); check('its own a1 is left alone and said so','a1: another device saved a different race' in T,T); check('it takes a free letter',await t3.evaluate("APP.tag")=='b',await t3.evaluate("APP.tag")); check('and still has everything else',await t3.evaluate("['a2','d1'].every(r=>APP.results.some(x=>x.race===r))")); check('the saved a1 is still the phone’s',json.loads(hub.files['races/a1.json'])['result']==s['result']); hub.log.clear(); await t3.evaluate("ghSync()"); await settled(t3); check('without asking again each time',hub.log==[('GET','/git/trees/saves')],hub.log); await t3.screenshot(path=OUT+'/s_clash.png')
        # a phone whose storage was cleared
        c4,t4=await dev(b,hub); await connect(t4); check('a cleared or new device gets it all back',await page(t4)==await page(pc))
        await t4.evaluate("closeDrawer();openDrawer()"); await t4.tap('[data-det=far] summary'); await t4.wait_for_timeout(200); await t4.screenshot(path=OUT+'/s_far.png'); check('its other races are listed',await t4.locator('[data-far]').count()==3); await t4.tap('[data-far=a1]'); await t4.wait_for_timeout(1500); check('and their replay runs with no race open',await t4.evaluate("S.replay&&S.replay.doc.race==='a1'&&S.replay.T>S.replay.start")); await t4.screenshot(path=OUT+'/s_far2.png'); await t4.evaluate("stopReplay()")
        # the token expires
        del hub.good[TOK]; await ph.evaluate("ghSync()"); await settled(ph); await ph.evaluate("openDrawer()"); check('expired token: says so, nothing lost','expired or was removed' in await txt(ph) and await ph.evaluate("$('appMenuBtn').classList.contains('dot')"),await txt(ph)); await ph.evaluate("$('apSync').scrollIntoView({block:'center'})"); await ph.screenshot(path=OUT+'/s_exp.png'); N='github_pat_'+'N'*40; hub.good[N]='write'; await connect(ph,N); check('a new one goes on','Up to date: 4 races' in await txt(ph),await txt(ph))
        await ph.reload(); await ready(ph); await ph.wait_for_timeout(1200); await settled(ph); await ph.evaluate("openDrawer()"); check('still connected after a restart','Up to date: 4 races' in await txt(ph),(await txt(ph),await ph.evaluate("[APP.sync.run,APP.sync.err,APP.sync.why,APP.sync.at,APP.sync.wait,APP.sync.n,!!APP.sync.tok,navigator.onLine]"),hub.log[-6:])); await ph.tap('#apSyncOff'); check('disconnected: token gone',await ph.evaluate("lsGet('jljn-gh-token')") is None and 'Connect this device' in await txt(ph))
        await pc.evaluate("openDrawer()"); await pc.evaluate("$('apSync').scrollIntoView({block:'center'})"); await pc.screenshot(path=OUT+'/s_pc.png'); print('errors',ph.errs,pc.errs,t3.errs,t4.errs); check('no script errors',not (ph.errs+pc.errs+t3.errs+t4.errs)); print('PASS' if ok else 'FAIL')
asyncio.run(main())
