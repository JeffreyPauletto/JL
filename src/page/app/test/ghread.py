# reading saves from GitHub itself: python ghread.py <branch> (the browser's calls are passed on by this script, without a token; writing cannot be tested from here)
import asyncio, os, sys, urllib.request, urllib.error
from playwright.async_api import async_playwright
PORT=int(os.environ.get('PORT',8772)); BR=sys.argv[1]
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(); ctx=await b.new_context(viewport={'width':412,'height':860},is_mobile=True,has_touch=True,service_workers='block'); g=await ctx.new_page(); errs=[]; g.on('pageerror',lambda e:errs.append(str(e)))
        await ctx.route('**/photos/**',lambda r:r.abort()); log=[]
        async def on(route):
            q=route.request; h=await q.all_headers()
            if q.method!='GET': log.append((q.method,q.url[-40:],'not sent')); return await route.fulfill(status=403,headers={'access-control-allow-origin':'*'},body='{"message":"Resource not accessible by personal access token"}')
            def go():
                try: r=urllib.request.urlopen(urllib.request.Request(q.url,headers={'Accept':h['accept'],'User-Agent':'japanorama-test','Origin':'https://jeffreypauletto.github.io'}),timeout=60)
                except urllib.error.HTTPError as e: r=e
                return r.status,dict(r.headers),r.read()
            st,H,body=await asyncio.to_thread(go); log.append((st,q.url.split('/JL')[1],h['accept'],H.get('Access-Control-Allow-Origin'),H.get('Content-Type'),len(body)))
            await route.fulfill(status=st,headers={k:v for k,v in H.items() if k.lower() in ('content-type','access-control-allow-origin')},body=body)
        await ctx.route('https://api.github.com/**',on); await g.goto('http://localhost:%d/'%PORT); await g.wait_for_function("APP.ready&&!APP.busy&&APP.prof",timeout=120000)
        await g.evaluate("async b=>{GH.branch=b;APP.sync.tok='x';await ghSync()}",BR); print(*log,sep='\n'); print(await g.evaluate("[APP.sync.err,APP.sync.why,APP.sync.n,APP.sync.got,APP.results.length,Object.keys(APP.sync.known)]"),errs)
asyncio.run(main())
