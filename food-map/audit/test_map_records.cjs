const test=require('node:test'),assert=require('node:assert/strict');
const model=require('../map-records.js');
const allowed=m=>m.active!==false&&m.url?.startsWith('https://')&&m.services?.includes('pickup');
const candidate=(id,extra={})=>({id,name:'客家滷味',status:'pending',coordinates:[24.967,121.541],coordinateSource:'https://www.openstreetmap.org/node/1',coordinateSourceKind:'openstreetmap',...extra});
const qualifiedCandidate=(id,extra={})=>candidate(id,{line_entry_confirmed:true,line_account_review:lineReview,...extra});
const lineReview={status:'confirmed',review_method:'browser_review',account_exists:true,identity_matched:true,public_profile_visible:true,line_id:'@hotel',url:'https://page.line.me/hotel',checked_at:'2026-11-30'};
test('pending LINE record appears by itself without forged ordering service',()=>{
  const r=model.merge([], [candidate('hakka',{line_id:'@025idbdc',line_links:['https://line.me/R/ti/p/@025idbdc']})],allowed)[0];
  assert.equal(r.auditPending,true);assert.deepEqual(r.ordering,[]);assert.deepEqual(r.coordinates,[24.967,121.541]);
  assert.equal(model.matchesService(r,'all',allowed),true);
  assert.equal(model.matchesService(r,'pickup',allowed),false);
  assert.equal(model.matchesService(r,'store-delivery',allowed),false);
  assert.match(model.searchable(r),/@025idbdc/);
});
test('same ID deduplicates in favor of valid existing service but distinct possible duplicates stay',()=>{
  const service={id:'hakka',name:'原門市',ordering:[{url:'https://official.example/order',services:['pickup']}],coordinates:[24.96,121.54]};
  const result=model.merge([service],[candidate('hakka'),candidate('osm-other',{name:'客家小舖',possibleDuplicateIds:['hakka']})],allowed);
  assert.equal(result.length,2);assert.equal(result.find(r=>r.id==='hakka').auditPending,false);
  assert.equal(result.find(r=>r.id==='osm-other').auditPending,true);
});

test('master pending or confirmed-negative decisions override stale positive store and LINE data',()=>{
  const store={id:'shop',name:'店家',ordering:[{url:'https://official.example/order',services:['pickup']}]};
  for(const state of ['pending','confirmed_unqualified']){
    const result=model.merge([store],[candidate('shop',{qualification_status:state,line_entry_confirmed:true,line_account_review:lineReview})],allowed);
    assert.equal(result[0].auditPending,true);
    assert.equal(result[0].qualification_status,state);
    assert.deepEqual(result[0].ordering,[]);
  }
});
test('unsafe Google coordinates disappear; unlocated candidate remains searchable',()=>{
  const r=model.merge([], [candidate('google-only',{coordinateSource:'https://maps.google.com/pin',coordinateSourceKind:'openstreetmap'})],allowed)[0];
  assert.equal(r.coordinates,null);assert.equal(model.matchesService(r,'all',allowed),true);
  assert.equal(model.validCoordinates(r.coordinates),false);
});
test('inactive existing endpoint cannot override safe pending projection',()=>{
  const result=model.merge([{id:'hakka',ordering:[{active:false,url:'https://official.example/order',services:['pickup']}],coordinates:[1,2]}],[candidate('hakka',{coordinates:null,coordinateSource:null})],allowed);
  assert.equal(result[0].auditPending,true);assert.equal(result[0].coordinates,null);assert.deepEqual(result[0].ordering,[]);
});

test('verified official LINE becomes a contact entrance while QR-only or mismatched accounts remain pending',()=>{
  const r=model.independentCandidate(candidate('hotel',{line_entry_confirmed:true,line_account_review:lineReview}));
  assert.equal(r.auditPending,false);assert.equal(r.lineEntryConfirmed,true);
  assert.deepEqual(r.ordering[0].services,['contact']);
  assert.equal(r.ordering[0].verification.autonomousOrdering,false);
  assert.equal(model.matchesService(r,'pickup',()=>true),false);
  assert.equal(model.matchesService(r,'store-delivery',()=>true),false);
  for(const change of [{account_exists:null},{identity_matched:false},{public_profile_visible:false},{url:'https://foreign.example/line'}]){
    const pending=model.independentCandidate(candidate('hotel',{line_entry_confirmed:true,line_account_review:{...lineReview,...change}}));
    assert.equal(pending.auditPending,true);assert.deepEqual(pending.ordering,[]);
  }
});

test('owner reply ID confirms the entrance without requiring a public profile or fabricating account validity',()=>{
  const review={...lineReview,account_exists:null,identity_matched:null,public_profile_visible:false,owner_reply_provided_id:true,owner_reply_source:'https://www.google.com/search?q=review'};
  const r=model.independentCandidate(candidate('hakka',{line_entry_confirmed:true,line_account_review:review}));
  assert.equal(r.auditPending,false);
  assert.equal(r.ordering[0].verification.ownerReplyProvidedId,true);
  assert.equal(r.ordering[0].verification.accountExists,null);
  assert.deepEqual(r.ordering[0].services,['contact']);
  const missing=model.independentCandidate(candidate('hakka',{line_entry_confirmed:true,line_account_review:{...review,owner_reply_source:''}}));
  assert.equal(missing.auditPending,true);
});

async function startMain(candidates,query='客家滷味') {
  const fs=require('node:fs'),vm=require('node:vm');
  class Element {
    constructor(){this.children=[];this.value='';this.dataset={};this.events={};this.classList={add(){},toggle(){}};const values={};this.style={setProperty(k,v){values[k]=v;},getPropertyValue:k=>values[k]};}
    append(...v){this.children.push(...v);} prepend(...v){this.children.unshift(...v);}
    replaceChildren(...v){this.children=v;}setAttribute(){}removeAttribute(){}focus(){}
    addEventListener(t,f){this.events[t]=f;}getBoundingClientRect(){return {top:200};}
  }
  const nodes=new Map(),get=id=>{if(!nodes.has(id))nodes.set(id,new Element());return nodes.get(id);};
  get('#area-scope').value=query?'viewport':'nearby';get('#service').value=query?'pickup':'all';get('.bottom-nav').getBoundingClientRect=()=>({top:900});
  let markers=[],fits=[];const mapEvents={};
  get('#map').getBoundingClientRect=()=>({top:332.3,bottom:976.8,height:644.5});
  get('#map-sheet').getBoundingClientRect=()=>({top:562.3,bottom:964.8,height:402.5});
  const map={setView(){return this;},on(name,f){mapEvents[name]=f;},invalidateSize(){mapEvents.moveend?.();},getCenter:()=>({lat:24.98,lng:121.54}),getZoom:()=>12,getSize:()=>({y:644.5}),project:c=>({x:c[1]*1e5,y:c[0]*1e5}),fitBounds(points,options){mapEvents.movestart?.();fits.push({points,options});mapEvents.moveend?.();},getBounds:()=>({contains:()=>false})};
  const layer={addTo(){return this;},clearLayers(){markers=[];}};
  const L={map:()=>map,control:{zoom:()=>({addTo(){}})},tileLayer:()=>({addTo(){return this;},on(){}}),layerGroup:()=>layer,latLngBounds:x=>x,divIcon:x=>x,
    marker:(coords,options)=>({addTo(){markers.push({coords,options});return this;},on(){return this;},bindTooltip(){return this;}})};
  const context={document:{querySelector:get,querySelectorAll:()=>[],createElement:()=>new Element(),createElementNS:()=>new Element()},
    localStorage:{getItem:()=>null,setItem(){}},location:{search:'?q='+encodeURIComponent(query)},URL,URLSearchParams,console,L,MapRecords:model,
    window:{L,addEventListener(){},scrollTo(){}},requestAnimationFrame:f=>setImmediate(f),cancelAnimationFrame:clearImmediate,setTimeout,clearTimeout,
    fetch:async path=>({ok:true,json:async()=>path.includes('stores')?{stores:[],mapCenter:[24.98,121.54],mapZoom:12}:{records:candidates}})};
  vm.runInNewContext(fs.readFileSync(require.resolve('../app.js'),'utf8'),context);
  await new Promise(resolve=>setImmediate(resolve));
  return {get,map,mapEvents,markers:()=>markers,fits:()=>fits};
}
const contents=n=>[n.textContent??'',...n.children.map(contents)].flat().join(' ');

test('main shows verified LINE contact without pending pin or self-pickup claims',async()=>{
  const app=await startMain([candidate('hotel',{line_entry_confirmed:true,line_account_review:lineReview})]);
  assert.equal(app.markers().length,1);
  assert.doesNotMatch(app.markers()[0].options.icon.className,/pending-pin/);
  assert.doesNotMatch(contents(app.get('#store-detail')),/LINE入口已確認/);
  assert.match(contents(app.get('#store-detail')),/LINE 聯繫點餐/);
  app.get('#service').value='pickup';app.get('#service').events.change();
  assert.equal(app.markers().length,0);
});

test('main accepts owner reply ID as confirmed entrance and discloses its basis',async()=>{
  const review={...lineReview,account_exists:null,identity_matched:null,public_profile_visible:false,owner_reply_provided_id:true,owner_reply_source:'https://www.google.com/search?q=review'};
  const app=await startMain([candidate('hakka',{line_entry_confirmed:true,line_entry_basis:'owner_reply',line_account_review:review})]);
  assert.doesNotMatch(app.markers()[0].options.icon.className,/pending-pin/);
  assert.doesNotMatch(contents(app.get('#store-detail')),/店家回覆已提供此LINE ID/);
  assert.match(contents(app.get('#store-detail')),/LINE 聯繫點餐/);
  assert.doesNotMatch(contents(app.get('#store-detail')),/官方LINE帳號與店家身分已核實/);
});
test('unqualified records never appear in the customer map or list',async()=>{
  const app=await startMain([candidate('hakka',{line_id:'@025idbdc'})]);
  assert.equal(app.markers().length,0);
  assert.doesNotMatch(contents(app.get('#store-list')),/客家滷味/);
  assert.equal(app.get('#area-scope').value,'all');
});

test('qualified but unlocated LINE entrance stays in the list without a fabricated map marker',async()=>{
  const app=await startMain([qualifiedCandidate('hakka',{coordinates:null,coordinateSource:null})]);
  app.get('#area-scope').value='all';app.get('#area-scope').events.change();
  assert.equal(app.markers().length,0);
  assert.match(contents(app.get('#store-list')),/客家滷味/);
});

test('deep single-result pin fits above the measured detail sheet instead of map center',async()=>{
  const app=await startMain([qualifiedCandidate('hakka',{line_id:'@025idbdc'})]);
  const fit=app.fits().at(-1),height=644.5;
  assert.ok(fit.options.paddingBottomRight[1]>430);
  const projectedAnchorY=332.3+(fit.options.paddingTopLeft[1]+height-fit.options.paddingBottomRight[1])/2;
  assert.ok(projectedAnchorY<562.3-20,'pin anchor stays above sheet top with margin');
  assert.equal(fit.options.animate,false);
  const before=app.fits().length;
  app.get('#store-list').children[0].children.at(-1).events.click();
  assert.ok(app.fits().length>before,'selectStore also fits with measured padding');
  assert.ok(app.fits().at(-1).options.paddingBottomRight[1]>430);
});

test('collapsing the sheet and completing expansion refit against the final panel position',async()=>{
  const app=await startMain([qualifiedCandidate('hakka')]);
  await new Promise(resolve=>setImmediate(resolve));
  const sheet=app.get('#map-sheet'),handle=app.get('#sheet-handle');
  sheet.getBoundingClientRect=()=>({top:906.8,bottom:964.8,height:58});
  handle.events.keydown({key:'Home',preventDefault(){}});
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(sheet.dataset.state,'collapsed');
  assert.ok(app.fits().at(-1).options.paddingBottomRight[1]<100,'collapsed sheet no longer retains expanded padding');
  sheet.getBoundingClientRect=()=>({top:562.3,bottom:964.8,height:402.5});
  handle.events.keydown({key:'End',preventDefault(){}});
  sheet.events.transitionend({target:sheet,propertyName:'height'});
  await new Promise(resolve=>setImmediate(resolve));
  const fit=app.fits().at(-1);
  assert.equal(sheet.dataset.state,'detail');
  assert.ok(fit.options.paddingBottomRight[1]>430,'expanded sheet uses final measured overlap');
  const anchor=(fit.options.paddingTopLeft[1]+644.5-fit.options.paddingBottomRight[1])/2;
  assert.ok(anchor-54>100,'complete pin clears top controls');
  assert.ok(anchor<230,'pin clears the expanded sheet');
});

test('user map movement automatically searches the final bounds without fitting or opening the sheet',async()=>{
  const app=await startMain([qualifiedCandidate('hakka'),qualifiedCandidate('other',{name:'其他店',coordinates:[24.97,121.56]})],'');
  await new Promise(resolve=>setImmediate(resolve));
  const before=app.fits().length;
  app.map.getBounds=()=>({contains:c=>c[1]>121.55});app.mapEvents.moveend();
  app.map.getBounds=()=>({contains:c=>c[1]<121.55});app.mapEvents.movestart();app.mapEvents.moveend();
  await new Promise(resolve=>setTimeout(resolve,300));
  assert.equal(app.get('#area-scope').value,'all');
  assert.equal(app.markers().length,1);
  assert.match(app.get('#result-summary').textContent,/地圖範圍內 1 家/);
  assert.equal(app.fits().length,before,'automatic search must not move the map again');
  assert.equal(app.get('#map-sheet').dataset.state,'collapsed');
  assert.match(app.get('#search-map-area').textContent,/已顯示此範圍符合店家/);
});

test('only user movement clears filters while unqualified stores remain hidden',async()=>{
  const app=await startMain([qualifiedCandidate('hakka'),qualifiedCandidate('other',{name:'其他店'}),qualifiedCandidate('outside',{name:'範圍外店',coordinates:[24.97,121.56]}),qualifiedCandidate('unlocated',{name:'未定位店',coordinates:null}),candidate('not-qualified',{name:'不符合店'})]);
  await new Promise(resolve=>setTimeout(resolve,300));
  assert.equal(app.get('#area-scope').value,'all','initial fit and resize do not restrict results');
  assert.equal(app.get('#search').value,'客家滷味','programmatic fitting preserves the query');
  app.get('#categories').children[1].events.click();
  app.get('#service').value='pickup';app.get('#service').events.change();
  assert.equal(app.markers().length,0);
  app.map.getBounds=()=>({contains:c=>c[1]<121.55});app.mapEvents.moveend();
  await new Promise(resolve=>setTimeout(resolve,300));
  assert.equal(app.get('#search').value,'');
  assert.equal(app.get('#service').value,'all');
  assert.equal(app.get('#clear-search').hidden,true);
  const visibleCount=app.markers().reduce((count,m)=>count+(m.options.icon.className==='store-cluster'?Number(m.options.icon.html.textContent):1),0);
  assert.equal(visibleCount,2,'both qualified stores remain, without an automatic selection splitting their cluster');
  assert.match(app.get('#result-summary').textContent,/地圖範圍內 2 家符合店家/);
});

test('plain homepage starts at all stores with no selected marker or open detail panel',async()=>{
  const app=await startMain([qualifiedCandidate('first'),qualifiedCandidate('far',{name:'遠處店家',coordinates:[24.93,121.54]})],'');
  assert.equal(app.get('#area-scope').value,'all');
  assert.equal(app.get('#map-sheet').hidden,true);
  assert.ok(app.markers().every(m=>!m.options.icon.className.includes('is-selected')));
  assert.match(app.get('#result-summary').textContent,/2 家符合店家/);
});
