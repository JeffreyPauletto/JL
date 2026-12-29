// Has every challenge the lines its kind needs? (page/app/js/46-tale.js against data/live.json)   node page/app/test/tale.js
const fs=require('fs'),path=require('path'),R=path.resolve(__dirname,'../../..');
const TALE=new Function(fs.readFileSync(path.join(R,'page/app/js/46-tale.js'),'utf8')+';return TALE')();
const L=JSON.parse(fs.readFileSync(path.join(R,'data/live.json'),'utf8')).ch;
const NEED={prac:['g','v','w','m'],spots:['g','v','w','m','y','n','x'],step:['g','v','w','m','s'],streak:['g','v','w','s','d'],visit:['v','w','h'],trains:['g','v','w','m']};
let bad=0;const say=(...a)=>{bad++;console.log(...a)};
for(const c in L){const t=TALE[c],p=L[c];if(!t){say('no lines:',c);continue}for(const k of NEED[p.k])if(!t[k])say(c,p.k,'lacks',k);
  if(p.k==='step'&&Array.isArray(t.s)&&t.s.length!==p.K)say(c,'has',t.s.length,'stages of',p.K);if(p.k==='step'&&p.b>0&&!t.d)say(c,'can slip back but has no line for it');
  if(p.k==='visit'&&p.mv&&!p.pl&&!t.x)say(c,'has nowhere to go on to')}
for(const c in TALE)if(!L[c]&&!(TALE[c].g&&TALE[c].w&&TALE[c].m))say(c,'(done in one go) lacks a line');
console.log(Object.keys(TALE).length,'challenges;',bad?bad+' problems':'all lines there');
