const $=id=>document.getElementById(id);
const WHO=DATA.who||'Jeff';  // the profile's name (offline app profiles, 19 Dec 2026)
document.querySelectorAll('.who').forEach(e=>{e.textContent=WHO});
if(DATA.baseline===false)document.querySelectorAll('.basenote').forEach(e=>{e.hidden=true});
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const P=pl=>'<span class="pill '+(pl==='jeff'?'j':'c')+'">'+(pl==='jeff'?''+WHO+'':'Bot')+'</span>';
const fmtN=n=>Number(n).toLocaleString('en-US');
const dur=m=>{m=Math.round(m);return m>=60?Math.floor(m/60)+'h '+String(m%60).padStart(2,'0')+'m':m+' min'};
const sgn=x=>(x>0?'+':x<0?'−':'')+Math.abs(x).toFixed(1);
function render(){
  $('wJ').textContent=DATA.wl.jeff;$('wC').textContent=DATA.wl.claude;$('wT').textContent=DATA.wl.tie;
  $('sub').textContent='Season records · '+(DATA.season_name?WHO+' · '+DATA.season_name+' · ':'')+DATA.races.length+' race'+(DATA.races.length===1?'':'s')+' · '+DATA.races[0].race+'–'+DATA.races[DATA.races.length-1].race+' · Nishi-Ōyama → Wakkanai';
  const T=DATA.tot;
  const vs=[['Prefectures unlocked',T.jeff.unl,T.claude.unl],['Challenges completed',T.jeff.ok+' / '+T.jeff.n,T.claude.ok+' / '+T.claude.n],
    ['Ground covered',fmtN(T.jeff.km)+' km',fmtN(T.claude.km)+' km'],['On the Shinkansen',dur(T.jeff.sk),dur(T.claude.sk)],
    ['Trains boarded',T.jeff.rides,T.claude.rides],['Season luck',sgn(DATA.season.jeff),sgn(DATA.season.claude)]];
  $('vs').innerHTML=vs.map(([k,a,b])=>'<div class="cell"><div class="k">'+esc(k)+'</div><div class="row"><span class="j">'+WHO+' '+esc(a)+'</span><span class="c">Bot '+esc(b)+'</span></div></div>').join('');
  $('races').innerHTML='<tr><th>Race</th><th>Result</th><th>'+WHO+' finished</th><th>Bot finished</th><th class="num">Pref. J / B</th><th class="num">Challenges J</th><th class="num">Challenges B</th><th class="num">Km J</th><th class="num">Km B</th><th class="num">Luck J</th><th class="num">Luck B</th></tr>'+
    DATA.races.map(r=>'<tr class="win-'+(r.winner==='jeff'?'j':r.winner==='claude'?'c':'t')+'"><td class="mono"><b>'+esc(r.race)+'</b></td><td>'+(r.winner==='tie'?'<span class="tag" style="color:var(--muted)">Shared win</span>':r.winner==='jeff'?'<span class="tag j">'+WHO+' won</span>':'<span class="tag c">Bot won</span>')+'</td>'+
      '<td class="mono">'+(r.jf?esc(r.jf):'<span class="muted">did not finish</span>')+'</td><td class="mono">'+(r.cf?esc(r.cf):'<span class="muted">did not finish</span>')+'</td>'+
      '<td class="num">'+r.ju+' / '+r.cu+'</td><td class="num">'+r.jc+'</td><td class="num">'+r.cc+'</td><td class="num">'+fmtN(r.jk)+'</td><td class="num">'+fmtN(r.ck)+'</td>'+
      '<td class="num" style="color:'+(r.jl>=0?'var(--good)':'var(--bad)')+'">'+sgn(r.jl)+'</td><td class="num" style="color:'+(r.cl>=0?'var(--good)':'var(--bad)')+'">'+sgn(r.cl)+'</td></tr>').join('');
  renderRecords('all');
  const L=DATA.luck;const li=(a,up)=>'<li><span class="odds '+(up?'up':'down')+'">'+esc(a.odds)+'</span><div><span class="n">'+esc(a.name)+'</span> '+P(a.pl)+' <span class="mono small muted">'+esc(a.race)+'</span><div class="small muted">'+esc(a.desc)+' at '+esc(a.station)+(a.mins?' · '+dur(a.mins):'')+'</div></div></li>';
  $('lucky').innerHTML=L.lucky.map(a=>li(a,true)).join('');$('unlucky').innerHTML=L.unlucky.map(a=>li(a,false)).join('');
  const s=DATA.season;const lj=DATA.racel.filter(x=>x.jeff>x.claude).length;
  $('luckLead').textContent='Over the season the dice favoured the bot: its luck adds up to '+sgn(s.claude)+' against '+WHO+'’s '+sgn(s.jeff)+'. '+WHO+' had the better luck in '+lj+' of '+DATA.racel.length+' races. His best: '+L.best_jeff+'.';
  luckChart();
  $('tries').innerHTML='<tr><th>Race</th><th class="num">'+WHO+' tries</th><th class="num">expected</th><th class="num">Bot tries</th><th class="num">expected</th></tr>'+
    DATA.racel.map(x=>'<tr><td class="mono">'+x.race+'</td><td class="num">'+x.jt+'</td><td class="num muted">'+x.je.toFixed(0)+'</td><td class="num">'+x.ct+'</td><td class="num muted">'+x.ce.toFixed(0)+'</td></tr>').join('')+
    '<tr><td colspan="5" class="small muted" style="white-space:normal">Tries spent on completed challenges that allow repeated tries, against the average number of tries those chances give.</td></tr>';
  const cl=(arr,up)=>arr.map(x=>'<li><span class="odds '+(up?'up':'down')+'">'+sgn(x.luck)+'</span><div><span class="n">'+esc(x.name)+'</span><div class="small muted">'+x.n+' attempts</div></div></li>').join('');
  $('cbad').innerHTML=cl(DATA.chal_luck.kind,false);$('cgood').innerHTML=cl(DATA.chal_luck.kind_best,true);
  $('chal').innerHTML='<tr><th>Challenge</th><th class="num">Attempts</th><th class="num">'+WHO+'</th><th class="num">Bot</th><th class="num">Completed</th><th class="num">Failed</th><th>Success</th><th class="num">Time spent</th></tr>'+
    DATA.chal.map(c=>'<tr><td'+(c.name===DATA.nemesis.name?' title="Most failures of any challenge"':'')+'>'+esc(c.name)+(c.name===DATA.nemesis.name?' <span class="tag" style="color:var(--bad)">most failures</span>':'')+'</td><td class="num">'+c.n+'</td><td class="num">'+c.jeff+'</td><td class="num">'+c.claude+'</td><td class="num">'+c.ok+'</td><td class="num">'+c.fail+'</td>'+
      '<td><div class="bar" role="img" aria-label="'+Math.round(100*c.ok/c.n)+'% completed"><i style="width:'+(100*c.ok/c.n).toFixed(0)+'%"></i></div></td><td class="num">'+dur(c.mins)+'</td></tr>').join('');
  const mx=Math.max(...DATA.curses.map(c=>c[1]));const ct=DATA.curse_team,rv=DATA.reversals;
  $('curses').innerHTML='<p class="small muted" style="margin:0 0 4px">'+(ct[''+WHO+'']||0)+' played by '+WHO+', '+(ct['Claude bot']||0)+' by the bot. Reversed with Curse Reverse: '+WHO+' '+(rv[''+WHO+'']||0)+', bot '+(rv['Claude bot']||0)+'.</p>'+
    DATA.curses.map(([n,v])=>'<div class="cursebar"><span>'+esc(n.replace('Curse of the ','').replace('Curse of ',''))+'</span><div class="bar"><i style="width:'+(100*v/mx).toFixed(0)+'%"></i></div><span class="mono">'+v+'</span></div>').join('')}
function renderRecords(f){
  const R=DATA.records.filter(r=>f==='all'||r.kind===f);
  $('records').innerHTML=R.map(r=>'<div class="rec"><div class="top"><span class="t">'+esc(r.title)+'</span><span class="chip">'+(r.kind==='most'?'Most':'Least')+'</span></div>'+
    r.items.slice(0,r.items.length>7?5:7).map(i=>'<div class="line"><span class="v">'+esc(i.value)+'</span><span class="who">'+P(i.pl)+' <span class="mono muted small">'+esc(i.race)+'</span></span><span class="d">'+esc(i.detail)+'</span></div>').join('')+(r.items.length>7?'<div class="line"><span class="d">Equalled '+(r.items.length-5)+' more times, last in '+esc(r.items[r.items.length-1].race)+'</span></div>':'')+'</div>').join('');
  [['fAll','all'],['fMost','most'],['fLeast','least']].forEach(([id,k])=>$(id).setAttribute('aria-pressed',String(k===f)))}
function luckChart(){const D=DATA.racel;const W=720,H=230,l=34,r=10,t=12,b=26;const mx=Math.ceil(Math.max(...D.flatMap(x=>[Math.abs(x.jeff),Math.abs(x.claude)])));
  const y=v=>t+(H-t-b)/2-(v/mx)*((H-t-b)/2);const gw=(W-l-r)/D.length;const bw=Math.min(22,gw*0.32);
  let g='';for(let v=-mx;v<=mx;v++){g+='<line class="'+(v?'grid0':'zero')+'" x1="'+l+'" x2="'+(W-r)+'" y1="'+y(v).toFixed(1)+'" y2="'+y(v).toFixed(1)+'"/>'+(v%1===0?'<text class="axis" x="'+(l-6)+'" y="'+(y(v)+4).toFixed(1)+'" text-anchor="end">'+(v>0?'+':'')+v+'</text>':'')}
  D.forEach((x,i)=>{const cx=l+gw*i+gw/2;for(const [k,cls,dx] of [['jeff','bj',-bw-1],['claude','bc',1]]){const v=x[k];const y0=y(0),y1=y(v);
      g+='<rect class="'+cls+'" x="'+(cx+dx).toFixed(1)+'" y="'+Math.min(y0,y1).toFixed(1)+'" width="'+bw.toFixed(1)+'" height="'+Math.max(1,Math.abs(y1-y0)).toFixed(1)+'" rx="2"><title>'+x.race+' '+(k==='jeff'?''+WHO+'':'Bot')+' '+sgn(v)+'</title></rect>'}
    g+='<text class="axis" x="'+cx.toFixed(1)+'" y="'+(H-8)+'" text-anchor="middle">'+x.race+'</text>'});
  $('luckChart').innerHTML='<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="Luck score per race, '+WHO+' and the bot; above zero is lucky">'+g+'</svg>'}
$('fAll').onclick=()=>renderRecords('all');$('fMost').onclick=()=>renderRecords('most');$('fLeast').onclick=()=>renderRecords('least');
function finChart(){
  const R=DATA.races.filter(r=>r.jfin&&r.cfin);const day=t=>t/1440+1;
  if(R.length<3){$('finLead').textContent='The curves need at least 3 races where both sides finished; this season has '+R.length+' so far.';$('finChart').innerHTML='';return}
  const J=R.map(r=>day(r.jfin)),C=R.map(r=>day(r.cfin));
  const mean=a=>a.reduce((x,y)=>x+y,0)/a.length,sd=a=>{const m=mean(a);return Math.sqrt(a.reduce((x,y)=>x+(y-m)**2,0)/(a.length-1))};
  const mj=mean(J),sj=sd(J),mc=mean(C),sc=sd(C);
  const erf=x=>{const s=Math.sign(x);x=Math.abs(x);const t=1/(1+0.3275911*x);return s*(1-(((((1.061405429*t-1.453152027)*t)+1.421413741)*t-0.284496736)*t+0.254829592)*t*Math.exp(-x*x))};
  const Phi=z=>0.5*(1+erf(z/Math.SQRT2));const pj=Phi((mc-mj)/Math.sqrt(sj*sj+sc*sc));
  const ahead=R.filter(r=>r.jfin<r.cfin).length,same=R.filter(r=>r.jfin===r.cfin).length,behind=R.length-ahead-same;
  const dh=d=>{const n=Math.floor(d),m=Math.round((d-n)*1440);return 'Day '+n+' '+String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0')};
  $('finLead').textContent='Over '+R.length+' races '+WHO+'’s finishes average day '+mj.toFixed(2)+' with a standard deviation of '+sj.toFixed(2)+' days (about '+Math.round(sj*24)+' hours). The bot’s average day '+mc.toFixed(2)+', standard deviation '+sc.toFixed(2)+' days (about '+Math.round(sc*24)+' hours). Under the fitted curves '+WHO+' reaches Wakkanai first about '+Math.round(pj*100)+'% of the time. In the races themselves he got there first '+ahead+' times, the bot '+behind+', and '+same+' were on the same train.';
  const W=Math.max(340,Math.min(720,$('finChart').clientWidth||720)),H=W<500?230:250,l=10,r=10,t=14,b=30;const lo=Math.floor(Math.min(...J,...C,mj-2.5*sj,mc-2.5*sc)),hi=Math.ceil(Math.max(...J,...C,mj+2.5*sj,mc+2.5*sc));
  const x=d=>l+(d-lo)/(hi-lo)*(W-l-r);const pdf=(v,m,s)=>Math.exp(-0.5*((v-m)/s)**2)/(s*Math.sqrt(2*Math.PI));
  const pk=Math.max(pdf(mj,mj,sj),pdf(mc,mc,sc));const rug=46;const y=v=>H-b-rug-(v/pk)*(H-b-rug-t);
  let g='';for(let d=lo;d<=hi;d++){g+='<line class="grid0" x1="'+x(d).toFixed(1)+'" x2="'+x(d).toFixed(1)+'" y1="'+t+'" y2="'+(H-b)+'"/>';if(d<hi)g+='<text class="axis" x="'+x(d+0.5).toFixed(1)+'" y="'+(H-10)+'" text-anchor="middle">'+(W<500?'D':'Day ')+d+'</text>'}
  g+='<line class="zero" x1="'+l+'" x2="'+(W-r)+'" y1="'+(H-b-rug)+'" y2="'+(H-b-rug)+'"/>';
  for(const [m,s,col,A,row] of [[mj,sj,'var(--you)',J,0],[mc,sc,'var(--bot)',C,1]]){
    let pts=[];for(let i=0;i<=240;i++){const v=lo+(hi-lo)*i/240;pts.push(x(v).toFixed(1)+','+y(pdf(v,m,s)).toFixed(1))}
    g+='<polygon points="'+x(lo).toFixed(1)+','+y(0).toFixed(1)+' '+pts.join(' ')+' '+x(hi).toFixed(1)+','+y(0).toFixed(1)+'" fill="'+col+'" fill-opacity="0.13"/>';
    g+='<polyline points="'+pts.join(' ')+'" fill="none" stroke="'+col+'" stroke-width="2.2"/>';
    g+='<line x1="'+x(m).toFixed(1)+'" x2="'+x(m).toFixed(1)+'" y1="'+y(pdf(m,m,s)).toFixed(1)+'" y2="'+(H-b-rug)+'" stroke="'+col+'" stroke-width="1.5" stroke-dasharray="4 4"/>';
    const seen={};A.forEach((v,i)=>{const k=v.toFixed(3);const n=seen[k]=(seen[k]||0)+1;const cy=H-b-rug+8+row*20+0;const cx=x(v)+(n-1)*7*(n%2?1:-1)/2*(n>1?1:0);
      g+='<circle cx="'+(x(v)+((n-1)%2?-1:1)*Math.ceil((n-1)/2)*7).toFixed(1)+'" cy="'+(cy+ (row?6:0)).toFixed(1)+'" r="3.6" fill="'+col+'" fill-opacity="0.85"><title>'+R[i].race+' '+(row?'Bot':''+WHO+'')+' '+dh(v)+'</title></circle>'})}
  $('finChart').innerHTML='<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="Normal curves fitted to '+WHO+'’s and the bot’s finish days, with each race’s finish as a dot">'+g+'</svg>'}

render();finChart();let finT;addEventListener('resize',()=>{clearTimeout(finT);finT=setTimeout(finChart,150)});
