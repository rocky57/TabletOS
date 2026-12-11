'use strict';
// Actual generated application, no network and no dependencies. DOM smoke is separate.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const file=process.argv[2]||path.join(__dirname,'index.html');const html=fs.readFileSync(file,'utf8');const match=html.match(/<script>([\s\S]*?)<\/script>/);assert(match);assert(html.includes("connect-src 'none'"));
const storage=new Map([['kids-v1-0',JSON.stringify({age:1,seen:[0,2],saved:[2],solved:[0]})]]);
const elements=new Map();const getNode=s=>{if(!elements.has(s))elements.set(s,{innerHTML:'',textContent:'',selectedIndex:0,addEventListener(){},style:{}});return elements.get(s)};
const ctx=vm.createContext({console,localStorage:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v)},document:{querySelector:getNode,body:{}},window:{scrollTo(){}},setTimeout,Date,JSON,Math});
vm.runInContext(match[1],ctx,{filename:'kids-app.js',timeout:5000});
const ev=s=>vm.runInContext(s,ctx,{timeout:5000});
assert.equal(ev('DATA.facts.length'),50);assert.equal(ev('DATA.categories.length'),10);assert.equal(ev('JSON.stringify(state.seen)'), '["0","2"]');assert.equal(ev('JSON.stringify(state.saved)'), '["2"]');assert.equal(ev('JSON.stringify(state.solved)'), '["0"]');assert.equal(ev('state.age'),1);assert.equal(ev('load(1).seen.length'),0);
const layouts=['Kraina','Mapa wypraw','Wirtualny','Tematy badawcze'];
for(let i=0;i<4;i++){const h=ev(`state.age=${i};home()`);assert(h.includes(i===0?'youngChoices':i===1?'trail':i===2?'labGrid':'teenGrid'));assert(h.includes(i===0?'Znajdź pary':i===1?'Mapa wypraw':i===2?'Symulacja obwodu':'Logika i algorytmy'));}
assert(ev(`(()=>{for(let age=0;age<4;age++)for(const f of facts()){const q=makeQuiz(f,age);if(q.options.length!==3||q.correct<0||q.correct>2||new Set(q.options).size!==3)return false;}return true})()`));
assert(ev(`(()=>{let n=42;const rng=()=>{n=(Math.imul(n,1664525)+1013904223)>>>0;return n/4294967296};const signatures=new Set();for(let i=0;i<15000;i++){const age=i%4,q=mathQuestion(age,120,rng);if(q.options.length!==3||new Set(q.options).size!==3||q.correct<0||q.correct>2)return false;const ans=q.options[q.correct],nums=(q.question.match(/\\d+/g)||[]).map(Number);if(age===0&&ans!==[...q.visual].length)return false;if(age===1&&ans!==(q.question.includes('−')?nums[0]-nums[1]:nums[0]+nums[1]))return false;if(age===2&&ans!==nums[0]*nums[1]+nums[2])return false;if(age===3&&nums[0]*ans+nums[1]!==nums[2])return false;signatures.add(q.signature)}console.log('Distinct procedural math tasks:',signatures.size);return signatures.size>=1000})()`));
const pack={schema:'tabletos-kids-pack-1',facts:[{category:0,title:'<img src=x onerror=alert(1)>',levels:['A','B','C','D'],question:'Pytanie?',answers:['jeden','dwa','trzy'],correct:1,source:'Do sprawdzenia'}]};
ctx.testPack=pack;assert.equal(ev('validatePack(testPack).length'),1);assert.equal(ev('validatePack(testPack)[0].correct'),1);assert(ev('tile(validatePack(testPack)[0]).includes("&lt;img")'));assert(!ev('tile(validatePack(testPack)[0]).includes("<img src=x")'));
assert.equal(ev('validatePack(testPack)[0].id'),ev('validatePack(JSON.stringify(testPack))[0].id'));
for(const bad of [{...pack,schema:'wrong'},{...pack,facts:[{...pack.facts[0],correct:5}]},{...pack,facts:[{...pack.facts[0],answers:['a','a','b']}]},{...pack,facts:[{...pack.facts[0],levels:['one']}]},{...pack,facts:[pack.facts[0],pack.facts[0]]}]){ctx.bad=bad;assert.throws(()=>ev('validatePack(bad)'));}
assert(ev(`(()=>{const f=find('0');state.age=1;activeQuiz=makeQuiz(f,1);const before=state.xp;quizAnswer(f,(activeQuiz.correct+1)%3);if(!state.review.includes(key(f)))return false;quizAnswer(f,activeQuiz.correct);quizAnswer(f,activeQuiz.correct);return state.xp===before+10&&!state.review.includes(key(f));})()`));
assert(ev(`(()=>{const before=state.xp;gameAward('test-game');gameAward('test-game');return state.xp===before+5})()`));
assert(ev(`put(STORAGE+'packs',validatePack(testPack).map(packRaw));readPacks().length===1`));
assert(storage.has('kids-v1-0'));assert(storage.has('kids-v2-0'));assert.equal(JSON.parse(storage.get('kids-v1-0')).age,1);
console.log('PASS: four layouts, v1 migration, per-age quiz, review queue, >=1000 math tasks, safe pack import and isolated profile storage');
