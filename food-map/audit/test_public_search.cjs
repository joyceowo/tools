const test=require('node:test');
const assert=require('node:assert/strict');
const {selectPage,safeUrl,sourceLabel}=require('../audit-search.js');

test('Fun Food alias finds the original 豐舞 ID without creating a duplicate',()=>{
  const rows=[{id:'original-fengwu',name:'豐舞',aliases:['Fun Food','豐舞早午餐'],status:'pending'}];
  const result=selectPage(rows,'Fun Food');
  assert.equal(result.total,1);
  assert.equal(result.records[0].id,'original-fengwu');
  assert.equal(result.records[0].name,'豐舞');
  assert.equal(rows.length,1);
});

test('Chinese name and protected LINE ID can find pending records',()=>{
  const rows=[{id:'hakka',name:'客家滷味',address:'北新路一段297巷8號',line_id:'@025idbdc',status:'pending'}];
  assert.equal(selectPage(rows,'客家').records[0].status,'pending');
  assert.equal(selectPage(rows,'＠０２５ＩＤＢＤＣ').total,1);
  assert.equal(selectPage(rows,'客家','confirmed').total,0);
  assert.equal(selectPage(rows,'297巷8號').total,1);
});

test('three business statuses filter independently from old status and geographic exclusion',()=>{
  const rows=[{id:'a',name:'符合店',status:'pending',qualification_status:'qualified'},
    {id:'b',name:'待確認店',status:'pending',qualification_status:'pending'},
    {id:'c',name:'已否定店',status:'pending',qualification_status:'confirmed_unqualified'}];
  for(const state of ['qualified','pending','confirmed_unqualified']){
    assert.equal(selectPage(rows,'',state).total,1);
    assert.equal(selectPage(rows,'',state).records[0].qualification_status,state);
  }
});
test('pagination bounds DOM work to 25 records and clamps stale pages',()=>{
  const rows=Array.from({length:53},(_,i)=>({id:String(i),name:'店',status:i===0?'excluded':'pending'}));
  const p=selectPage(rows,'','all',2);assert.equal(p.records.length,25);assert.equal(p.records[0].id,'25');
  assert.equal(selectPage(rows,'','all',999).records.length,3);
  assert.equal(selectPage(rows,'不存在','all',999).page,1);
  assert.equal(selectPage(rows,'','excluded').total,1);
});
test('LINE always has clue label and candidate never gets confirmed ordering label',()=>{
  assert.match(sourceLabel({status:'confirmed'},'https://line.me/R/ti/p/@id',true),/待確認/);
  assert.equal(sourceLabel({status:'pending'},'https://official.example',true),'查核來源');
  for(const u of ['javascript:alert(1)','data:text/html,hi','https://user:pass@example.com'])assert.equal(safeUrl(u),null);
});

test('public page binds query URL to pending LINE record without an ordering button',async()=>{
  const fs=require('node:fs'),vm=require('node:vm');
  class Element {
    constructor(){this.children=[];this.value='';this.events={};}
    append(...items){this.children.push(...items);}
    replaceChildren(...items){this.children=items;}
    addEventListener(type,handler){this.events[type]=handler;}
    scrollIntoView(){}
  }
  const ids=new Map(),get=id=>{if(!ids.has(id))ids.set(id,new Element());return ids.get(id);};
  get('#audit-status').value='all';
  const record={id:'hakka',name:'客家滷味',status:'pending',address:'北新路一段297巷8號',line_id:'@025idbdc',line_id_clue:'@candidate',line_links:['https://line.me/R/ti/p/@025idbdc'],sources:[],official_sources:[],reason:'商品及時段未驗',status_detail:'待查',checked_at:'2026-11-30',scope:'範圍內'};
  const context={document:{querySelector:get,createElement:()=>new Element()},location:{pathname:'/audit.html',search:'?q=%E5%AE%A2%E5%AE%B6'},history:{replaceState(){}},URLSearchParams,console,
    AuditSearch:require('../audit-search.js'),fetch:async()=>({ok:true,json:async()=>({count:1,records:[record],status_counts:{pending:1}})})};
  vm.runInNewContext(fs.readFileSync(require.resolve('../audit-page.js'),'utf8'),context);
  await new Promise(resolve=>setImmediate(resolve));
  const walk=n=>[n,...n.children.flatMap(walk)];
  const nodes=walk(get('#audit-results')),texts=nodes.map(n=>n.textContent??'').join('\n');
  assert.match(texts,/客家滷味/);assert.match(texts,/@025idbdc/);assert.match(texts,/待核身分/);
  assert.equal(nodes.filter(n=>n.href?.startsWith('https://line.me')).length,1);
  assert.equal(nodes.filter(n=>n.href?.startsWith('index.html')).length,0);
  assert.match(texts,/不顯示於主地圖/);
  assert.doesNotMatch(texts,/已確認點餐|立即點餐/);
  assert.equal(get('#audit-prev').disabled,true);assert.equal(get('#audit-next').disabled,true);
});
