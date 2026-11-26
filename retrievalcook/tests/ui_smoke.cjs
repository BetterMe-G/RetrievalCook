// Minimal DOM harness: functional smoke check, not a layout/browser test.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const root = process.argv[2] || require('node:path').resolve(__dirname, '..');
const html = fs.readFileSync(root + '/web/index.html', 'utf8');
class Element {
  constructor(tag='div') { this.tagName=tag; this.children=[]; this.attrs={}; this.dataset={}; this.value=''; this.checked=false; this.hidden=false; this.textContent=''; this.events={}; this.style={}; this.classList={toggle(){}}; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children=[...nodes]; }
  setAttribute(k,v) { this.attrs[k]=v; }
  removeAttribute(k) { delete this.attrs[k]; }
  addEventListener(k,v) { this.events[k]=v; }
  focus() {}
  scrollIntoView() {}
  showModal() { this.open=true; }
  close() { this.open=false; }
  get options() { return this.children; }
}
const elements = {};
for (const m of html.matchAll(/<(\w+)[^>]*\bid="([^"]+)"[^>]*>/g)) {
  const n = elements[m[2]] = new Element(m[1]); n.hidden=/\shidden(?:\s|>)/.test(m[0]);
}
// Populate the declarative background structure used by the HTML, not app.js.
const backgroundImages=[];
for(const match of html.matchAll(/<div class="food-lane">/g)) elements['food-background'].append(new Element());
for(const match of html.matchAll(/<img src="(\/assets\/dishes\/[^"]+)"/g)) {
  const image=new Element('img');image.src=match[1];image.complete=true;image.naturalWidth=2048;backgroundImages.push(image);
}
for(const [id,value] of [['minutes','30'],['missing','2']]) {
  elements[id].value=value;
  for (const val of ['', '0','2','15','20','30','60']) { const option=new Element('option');option.value=val;elements[id].append(option); }
}
elements.pantry.checked=true;
const nav=['home','kitchen','menu'].map(view=>{const e=new Element('a');e.dataset.nav=view;return e;});
const events={};const requests=[];
const needs={available:['egg','tomato'],excluded:[],max_minutes:20,max_missing:2,vegetarian:false,pantry:['salt','water','oil'],query:'tomato egg'};
let failNext=false;
let recoveryNext=false;
const storage=new Map();
const localStorage={getItem:key=>storage.get(key)||null,setItem:(key,value)=>storage.set(key,value)};
const sample={recipe:{recipe_id:'156102',title:'Tomato eggs',rating_mean:4.7,rating_count:32,minutes:15,tags:[],ingredients:['egg','tomato'],steps:['Cook the eggs.'],source:'food_com',reviews:[{date:'2018-01-01',rating:4,review:'The texture was good and I added fresh herbs for dinner.'},{date:'2018-01-02',rating:3,review:'I found it a little salty and would use less seasoning next time.'}]},matched:['egg','tomato'],missing:[],explanation:'Uses your tomatoes and eggs, and takes just 15 minutes.'};
const context={
  console,AbortController,setTimeout,clearTimeout,
  location:{hash:''},
  window:{localStorage,addEventListener(k,v){events[k]=v;},scrollTo(){},matchMedia(){return {matches:false,addEventListener(){}};}},
  document:{hidden:false,getElementById(id){if(!elements[id])throw Error('Unknown ID: '+id);return elements[id];},createElement(tag){return new Element(tag);},createTextNode(text){return {textContent:text};},querySelectorAll(selector){return selector==='[data-nav]'?nav:selector==='#food-background img'?backgroundImages:[];},addEventListener(){}},
  fetch:async(path,options)=>{
    if(path==='/api/health')return {ok:true,json:async()=>({status:'ok',api_version:2,recipes:50000,data_source:'food_com',parser:'RuleParser',retrieval:'bm25+dense',generation:'template'})};
    if(path.startsWith('/api/ingredients'))return {ok:true,json:async()=>({total:9844,categories:[{id:'meat',label:'Meat'},{id:'vegetables',label:'Vegetables'}],items:[{id:'carrot',label:'carrot',frequency:100,category:'vegetables'}]})};
    if(path.startsWith('/api/recipes/')) return {ok:true,json:async()=>sample.recipe};
    requests.push(JSON.parse(options.body));
    if(failNext){failNext=false;throw Error('Connection lost');}
    if(recoveryNext){recoveryNext=false;return {ok:true,json:async()=>({needs:{...needs,max_minutes:20,max_missing:1},results:[],planning:null,diagnostics:{eligible:0},message:'The cooking-time limit is the main bottleneck.',recovery:{reason:'structured_infeasible',summary:'The cooking-time limit is the main bottleneck.',conflicts:[],unknown_time_candidates:0,actions:[{kind:'within_budget',label:'Keep the shopping limit',recipe:{...sample.recipe,minutes:25},changes:{max_minutes:{from:20,to:25,delta:5}},shopping:[],matched:['egg','tomato'],verification:{verified:true,time_known:true,excluded:true,vegetarian:true}}]}})}};
    return {ok:true,json:async()=>({needs:{...needs,max_minutes:requests.length===1?20:null},results:[sample],diagnostics:{parser:'RuleParser'},message:'One recipe found.'})};
  }
};
vm.createContext(context);
vm.runInContext(fs.readFileSync(root+'/web/app.js','utf8'),context);
(async()=>{
 await new Promise(r=>setTimeout(r,0));
 assert.equal(elements['service-state'].textContent,'50,000 recipes · Connected');
 assert.equal(elements['suggestions'].children.length,1);
 assert.equal(elements['ingredient-categories'].children.length,3);
 elements['ingredient-categories'].children[1].onclick();
 await new Promise(r=>setTimeout(r,0));
 assert.equal(elements['ingredient-categories'].children[1].attrs['aria-pressed'],'true');
 elements['suggestions'].children[0].onclick();
 assert.ok(elements['basket-summary'].textContent.includes('carrot'));
 assert.equal(elements['suggestions'].children[0].attrs['aria-pressed'],'true');
 elements['suggestions'].children[0].onclick();
 assert.equal(elements['suggestions'].children[0].attrs['aria-pressed'],'false');
 context.sampleRecipe={recipe:{title:'Real recipe example',recipe_id:'156102',minutes:43,ingredients:['egg'],steps:Array.from({length:9},(_,i)=>'Step '+(i+1)),source:'food_com'},explanation:''};
 vm.runInContext('detail(sampleRecipe)',context);
 assert.equal(elements['detail-content'].children.find(child=>child.tagName==='ol').children.length,9);
 assert.equal(elements['home-view'].hidden,false);assert.equal(elements['kitchen-view'].hidden,true);
 assert.equal(elements['food-background'].children.length,3);
 assert.equal(backgroundImages.length,24);
 assert.equal(elements['art-status'].hidden,true);
 backgroundImages.forEach(image=>{image.naturalWidth=0;});
 backgroundImages[0].events.error();
 assert.equal(elements['art-status'].hidden,false);
 backgroundImages[0].naturalWidth=2048;backgroundImages[0].events.load();
 assert.equal(elements['art-status'].hidden,true);
 context.location.hash='#kitchen';events.hashchange();
 assert.equal(elements['home-view'].hidden,true);assert.equal(elements['kitchen-view'].hidden,false);
 elements['recipes-tab'].onclick();assert.equal(elements['pantry-panel'].hidden,true);assert.equal(elements['chat-panel'].hidden,false);
 elements['pantry-tab'].onclick();assert.equal(elements['chat-panel'].hidden,false);
 elements.query.value='Under 20 minutes';await elements['recommend-form'].onsubmit({preventDefault(){}});await new Promise(r=>setTimeout(r,0));
 assert.equal(requests[0].previous,null);assert.equal(elements.minutes.value,'20');assert.equal(context.location.hash,'#kitchen');
 assert.equal(elements['recipes-panel'].hidden,false);
 assert.equal(elements['kitchen-results'].children.length,1);
 const rating=elements['kitchen-results'].children[0].children[0].children.find(c=>c.className==='recipe-rating');
 assert.deepEqual(rating.children.map(c=>c.textContent),['★','4.7/5','32 ratings']);
 assert.equal(vm.runInContext('ratingBadge({rating_mean:null,rating_count:0})',context),null);
 assert.ok(JSON.stringify(elements['chat-history'].children).includes(sample.explanation));
 assert.equal(requests[0].history.length,1);
 // Real browsers normalize a hash assignment to '#menu'; normalize in the stub.
 context.location.hash='#menu';events.hashchange();assert.equal(elements['menu-view'].hidden,false);
 elements['refine-menu'].onclick();context.location.hash='#kitchen';events.hashchange();
 elements.query.value='No time limit';elements['recommend-form'].onsubmit({preventDefault(){}});await new Promise(r=>setTimeout(r,0));
 assert.equal(requests[1].previous.max_minutes,20);assert.equal(elements.minutes.value,'');
 assert.ok(requests[1].history.some(m=>m.role==='assistant'&&m.content.includes(sample.explanation)));
 assert.ok(!requests[1].history.some(m=>m.content==='No time limit'));
 elements.query.value='Make the second one vegetarian';elements.query.events.input();
 const saved=JSON.parse(storage.get('retrievalcook.conversation.v1'));
 assert.equal(saved.conversation.length,5);
 const reloaded={...context}; vm.createContext(reloaded);vm.runInContext(fs.readFileSync(root+'/web/app.js','utf8'),reloaded);
 await new Promise(r=>setTimeout(r,0));
 assert.equal(elements.query.value,'Make the second one vegetarian');
 assert.equal(elements.minutes.value,'');
 assert.equal(elements['recipes-panel'].hidden,false);
 assert.equal(elements['chat-history'].children.length,5);
 assert.ok(JSON.stringify(elements['chat-history'].children).includes(sample.explanation));
 const assistant=elements['chat-history'].children[2];
 await assistant.children.find(c=>c.className==='message-bubble').children.find(c=>c.tagName==='article').children.find(c=>c.tagName==='button').onclick();
 assert.equal(elements.detail.open,true);
 assert.equal(elements['detail-content'].children.filter(c=>c.className==='reader-review').length,2);
 assert.ok(elements['detail-content'].children.find(c=>c.className==='reader-review').children[0].textContent.startsWith('“'));
 elements['close-detail'].onclick();
 failNext=true;elements['recommend-form'].onsubmit({preventDefault(){}});await new Promise(r=>setTimeout(r,0));
 assert.equal(elements['kitchen-status'].textContent,'Connection lost');assert.equal(elements.submit.disabled,false);
 assert.ok(JSON.stringify(elements['chat-history'].children).includes('Connection lost'));
 assert.equal(JSON.parse(storage.get('retrievalcook.conversation.v1')).conversation.at(-1).status,'failed');
 recoveryNext=true;elements.query.value='Strict request';await elements['recommend-form'].onsubmit({preventDefault(){}});await new Promise(r=>setTimeout(r,0));
 assert.equal(elements['kitchen-recovery'].children.length,2);
 assert.ok(JSON.stringify(elements['kitchen-recovery'].children).includes('Allow 25 minutes (+5)'));
 const recoveryCard=elements['kitchen-recovery'].children[1];
 recoveryCard.children.find(c=>c.className==='recovery-buttons').children[1].onclick();await new Promise(r=>setTimeout(r,0));
 assert.equal(requests.at(-1).overrides.max_minutes,25);
 elements['reset-session'].onclick();assert.equal(elements.minutes.value,'30');assert.equal(elements['menu-nav'].hidden,true);
 assert.equal(JSON.parse(storage.get('retrievalcook.conversation.v1')).conversation.length,1);
 assert.equal(elements['kitchen-results'].children.length,0);
 storage.set('retrievalcook.conversation.v1','broken json');
 const corruptReload={...context};vm.createContext(corruptReload);vm.runInContext(fs.readFileSync(root+'/web/app.js','utf8'),corruptReload);
 await new Promise(r=>setTimeout(r,0));
 assert.equal(elements['chat-history'].children.length,1);
 console.log('UI smoke: home/kitchen/menu, tabs, background lanes, side chat, explanations, persisted history, context, recipe reopening, corrupt storage, error recovery and reset passed (DOM stub; no visual verification).');
})().catch(error=>{console.error(error);process.exitCode=1;});
