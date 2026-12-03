/* Only direct pickup and merchant delivery ordering links are eligible. */
const $ = selector => document.querySelector(selector);
const search = $('#search');
const list = $('#store-list');
const detail = $('#store-detail');
const showStoreNames = $('#show-store-names');
try { showStoreNames.checked = localStorage.getItem('food-map-show-store-names') === 'true'; } catch {}
const categoryDefinitions = [['全部','grid'],['早餐','breakfast'],['便當','box'],['麵食','noodles'],['漢堡','burger'],['飲料','drink']];
let data, map, markers;
let selectedId = null, activeCategory = '全部', activeView = 'map';
let availableStores = [], currentResults = [], mapFailed = false;
const initialQuery=new URLSearchParams(location.search);
search.value=(initialQuery.get('q')??'').slice(0,200);
let viewportBounds = null, sheetState = 'collapsed';
let programmaticMapMove=0, autoSearchTimer=null, keepMapView=false;
function normalize(value) { return String(value ?? '').normalize('NFKC').toLocaleLowerCase('zh-TW').replace(/\s+/g,''); }
function element(tag, className, text) { const node=document.createElement(tag); if(className) node.className=className; if(text!==undefined) node.textContent=text; return node; }
function icon(name) { const svg=document.createElementNS('http://www.w3.org/2000/svg','svg'); svg.classList.add('icon'); svg.setAttribute('aria-hidden','true'); const use=document.createElementNS('http://www.w3.org/2000/svg','use'); use.setAttribute('href',`#i-${name}`); svg.append(use); return svg; }
function validUrl(value) { try { const url=new URL(value); return ['http:','https:'].includes(url.protocol)?url:null; } catch {return null;} }
function allowedMethod(method) {
  if(method.active === false) return false;
  if(method.validUntil !== undefined) {
    const expiry=method.validUntil;
    if(typeof expiry!=='string' || !/^\d{4}-\d{2}-\d{2}$/.test(expiry)) return false;
    const parsed=new Date(expiry+'T00:00:00Z');
    if(!Number.isFinite(parsed.getTime()) || parsed.toISOString().slice(0,10)!==expiry) return false;
    const today=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Taipei',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
    if(expiry<today) return false;
  }
  const url=validUrl(method.url);
  if(!url)return false;
  const officialLineAnnouncement=method.verification?.merchantOrderingAnnouncement===true&&method.verification?.method==='browser'&&method.verification?.checkedAt&&method.verification?.evidence;
  const verifiedLineContact=method.type==='line'&&method.services?.includes('contact')&&(method.verification?.ownerReplyProvidedId===true||officialLineAnnouncement||method.verification?.accountExists===true&&method.verification?.identityMatched===true)&&url.protocol==='https:'&&!url.username&&!url.password&&['line.me','page.line.me','lin.ee'].includes(url.hostname);
  if(!verifiedLineContact&&!method.services?.some(service=>['pickup','store-delivery'].includes(service))) return false;
  const host=url.hostname.toLowerCase();
  const permittedGoogleForm=u=>u.protocol==='https:' && u.hostname==='docs.google.com' && !u.username && !u.password && /^\/forms\/d\/(?:e\/)?[A-Za-z0-9_-]+\/viewform$/.test(u.pathname);
  const excludedGoogle=u=>['google.com','google.com.tw','goo.gl'].some(domain=>u.hostname===domain || u.hostname.endsWith('.'+domain)) && !permittedGoogleForm(u);
  if(excludedGoogle(url)) return false;
  if(['foodpanda.com','foodpanda.com.tw','ubereats.com','uber.com'].some(domain=>host===domain || host.endsWith('.'+domain))) return false;
  if(/foodpanda|ubereats|uber\s*eats|熊貓/i.test(method.label??'')) return false;
  const resolved=method.resolvedUrl ? validUrl(method.resolvedUrl) : null;
  if(method.resolvedUrl && !resolved) return false;
  if(resolved && excludedGoogle(resolved)) return false;
  if(resolved && ['foodpanda.com','foodpanda.com.tw','ubereats.com','uber.com'].some(domain=>resolved.hostname===domain || resolved.hostname.endsWith('.'+domain))) return false;
  return true;
}
function methodsFor(store) { if(store.auditPending)return []; const service=$('#service').value; return (store.ordering??[]).filter(allowedMethod).filter(method=>service==='all'||method.services.includes(service)); }
function hasCoordinates(store) { return Array.isArray(store.coordinates)&&store.coordinates.length===2&&store.coordinates.every(Number.isFinite)&&Math.abs(store.coordinates[0])<=90&&Math.abs(store.coordinates[1])<=180; }
function categoryIcon(store) { return ({'早餐':'breakfast','便當':'box','麵食':'noodles','漢堡':'burger','飲料':'drink'})[store.categories?.[0] ?? store.category] || 'box'; }
function brandVisual(store, extraClass='') {
  const visual=element('span',`brand-visual ${extraClass}`.trim());visual.setAttribute('aria-hidden','true');
  if(/^#[0-9a-f]{6}$/i.test(store.logo?.background??''))visual.style.setProperty('--logo-background',store.logo.background);
  const fallback=icon(categoryIcon(store));fallback.classList.add('brand-fallback');visual.append(fallback);
  const logo=store.logo?.url;
  if(typeof logo==='string' && /^assets\/logos\/[a-z0-9-]+\.(png|jpe?g|webp|svg|avif)$/.test(logo)) {
    const img=element('img','brand-logo-img');img.alt='';img.decoding='async';
    img.addEventListener('load',()=>visual.classList.add('logo-loaded'),{once:true});
    img.addEventListener('error',()=>{visual.classList.remove('logo-loaded');img.remove();},{once:true});
    img.src=logo;visual.append(img);
  }
  return visual;
}
function serviceBadges(store) {
  if(store.auditPending){const badge=element('div','pending-badge','◇ 不符合');return badge;}
  const services=new Set(methodsFor(store).flatMap(method=>method.services));
  const group=element('div','service-options');group.setAttribute('role','group');group.setAttribute('aria-label','提供的訂餐服務');
  for(const [service,label,glyph] of [['pickup','自取','pickup'],['store-delivery','外送','delivery']]) {
    if(!services.has(service)) continue;
    const badge=element('span',`service-option ${service}`,label);badge.prepend(icon(glyph));group.append(badge);
  }
  group.hidden=!group.children.length;
  return group;
}
function orderingLinks(store,container) {
  if(store.auditPending){pendingClues(store,container);return;}
  for(const [index,method] of methodsFor(store).entries()){
    const link=element('a',`order-link ${index===0?'primary':''} ${method.type==='line'?'line':''}`);
    link.href=method.url;link.target='_blank';link.rel='noopener noreferrer';
    link.setAttribute('aria-label',`${store.name} ${store.branch??''}：${method.label}（另開分頁）`);
    const copy=element('span','order-copy');copy.append(element('span','order-label',method.label));
    link.append(icon(method.type==='line'?'chat':'web'),copy);container.append(link);
  }
}
function pendingClues(store,container) {
  const publicStatus=store.qualification_reason||'目前未取得店家直接受理自取／外送的訂餐入口或店家回覆提供的LINE ID；依目前證據判定不符合。';
  container.append(element('p','pending-reason',publicStatus));
  if(!hasCoordinates(store))container.append(element('p','pending-reason','定位待核：缺少獨立座標，保留在清單，不標地圖位置。'));
  if(store.line_id)container.append(element('p','pending-line-id',`LINE ID線索：${store.line_id}（尚未符合收錄標準）`));
  if(store.line_id_clue)container.append(element('p','pending-line-id',`LINE ID 線索：${store.line_id_clue}（待核身分）`));
  for(const value of [...new Set(store.line_links??[])]){const u=validUrl(value);if(!u||u.username||u.password||!['line.me','page.line.me','lin.ee','liff.line.me'].includes(u.hostname))continue;const a=element('a','candidate-line-link','LINE 線索（尚未符合收錄標準）');a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';container.append(a);}
  if(store.possibleDuplicateIds?.length)container.append(element('p','pending-reason','可能與其他盤點紀錄同店，身分待核；目前保留各自紀錄。'));
  const source=element('a','candidate-audit-link','查看完整盤點來源');source.href='audit.html?q='+encodeURIComponent(store.id);container.append(source);
}
function emptyState(container,title,message) { const box=element('div','empty-state');box.append(element('strong','',title),element('span','',message));container.replaceChildren(box); }
let referenceLocation=null, referenceMarker=null, pickingAddress=false, addressData=null;
function distanceBetween(a,b) { const rad=x=>x*Math.PI/180; const h=Math.sin(rad(b[0]-a[0])/2)**2+Math.cos(rad(a[0]))*Math.cos(rad(b[0]))*Math.sin(rad(b[1]-a[1])/2)**2;return 6371008.8*2*Math.atan2(Math.sqrt(h),Math.sqrt(Math.max(0,1-h))); }
function distanceText(meters) { return meters<1000?`${Math.round(meters/10)*10} 公尺`:`${(meters/1000).toFixed(1)} 公里`; }
function renderSheetSummary(store) {
  $('#sheet-summary').textContent=store?`${store.name} ${store.branch??''}`:'店家資訊';
}

function setSheet(state) {
  sheetState=state;$('#map-sheet').dataset.state=state;$('#map-sheet').hidden=state==='collapsed';
  $('#sheet-handle').setAttribute('aria-expanded',String(state!=='collapsed'));
  $('#sheet-detail-body').hidden=state!=='detail';
  for(const button of document.querySelectorAll('[data-sheet]'))button.setAttribute('aria-pressed',String(button.dataset.sheet===state));
  renderSheetSummary(currentResults.find(s=>s.id===selectedId));
  scheduleMapFit();
}
function renderDetail(store) {
  renderSheetSummary(store);
  if(!store){emptyState(detail,'沒有符合的店家','試試其他分類或店名。');return;}
  detail.replaceChildren(); const top=element('div','detail-top');
  const tile=element('div',`food-tile ${categoryIcon(store)==='drink'?'drinks':categoryIcon(store)==='breakfast'?'breakfast':''}`);tile.append(brandVisual(store));
  const title=element('div','detail-title');title.append(element('h3','',store.name),element('p','detail-branch',store.branch));const category=element('div','detail-category',(store.categories??[store.category]).join('・'));title.append(category);top.append(tile,title,serviceBadges(store));
  const address=element('p','address-line');address.append(icon('pin'),element('span','',store.address||'地址整理中'));
  const section=element('div','ordering-section');const heading=element('h2','',store.auditPending?'不符合':'訂餐方式');heading.prepend(icon('cart'));const actions=element('div','order-actions');orderingLinks(store,actions);section.append(heading,actions,element('p','order-caption',store.lineEntryConfirmed?'訂單、取餐方式與費用，請向店家確認。':'取餐時間、外送範圍與可訂品項，請以店家點餐頁為準。'));
  const copy=element('div','detail-copy');copy.append(top,address);
  if(referenceLocation&&hasCoordinates(store)){const distance=element('p','reference-distance');distance.append(icon('target'),element('span','',`距選定地址 ${distanceText(distanceBetween(referenceLocation.coordinates,store.coordinates))}（直線）`));copy.append(distance);}
  detail.append(copy);
  const footer=element('div','detail-footer');footer.append(section);detail.append(footer);
  if(store.deliveryNotes && methodsFor(store).some(method=>method.services.includes('store-delivery'))) detail.append(element('p','delivery-note',store.deliveryNotes));
}
function selectStore(store,move=true) { keepMapView=!move;selectedId=store.id;setSheet('detail');renderDetail(store);renderMarkers(false); if(move&&map&&hasCoordinates(store))fitVisiblePoints([store.coordinates],16); }
function createCard(store) { const card=element('article',`store-card ${store.auditPending?'pending-card':''}`);card.classList.toggle('is-selected',store.id===selectedId);const head=element('div','card-heading');const titles=element('div');titles.append(element('h3','',store.name),element('span','',store.branch));head.append(brandVisual(store,'card-logo'),titles,serviceBadges(store));const actions=element('div','order-actions');orderingLinks(store,actions);const locate=element('button','card-locate',hasCoordinates(store)?'在地圖查看':'查看盤點紀錄（定位待核）');locate.type='button';locate.prepend(icon('pin'));locate.addEventListener('click',()=>{selectedId=store.id;setView('map');selectStore(store);window.scrollTo({top:0,behavior:'smooth'});});card.append(head,element('p','',store.address));if(referenceLocation&&hasCoordinates(store))card.append(element('p','reference-distance',`距選定地址 ${distanceText(distanceBetween(referenceLocation.coordinates,store.coordinates))}（直線）`));card.append(actions,locate);return card; }
function fitVisiblePoints(points,maxZoom=16) {
  if(!map||!points.length)return;
  const canvas=$('#map').getBoundingClientRect(),sheet=$('#map-sheet').getBoundingClientRect();
  const height=map.getSize().y;
  const overlap=activeView==='map'&&!$('#map-sheet').hidden?Math.max(0,Math.min(height,canvas.bottom-sheet.top)):0;
  // Keep the complete pin and label below the map toolbar and above the sheet.
  const bottom=Math.max(50,overlap+25);
  clearTimeout(autoSearchTimer);
  programmaticMapMove++;
  try {map.fitBounds(L.latLngBounds(points),{paddingTopLeft:[50,190],paddingBottomRight:[50,bottom],maxZoom,animate:false});}
  finally {programmaticMapMove--;}
}
function refreshMapSize() {
  if(!map)return;
  programmaticMapMove++;
  try {map.invalidateSize({pan:false});} finally {programmaticMapMove--;}
}
let mapFitFrame=null;
function scheduleMapFit() {
  if(!map||activeView!=='map')return;
  if(mapFitFrame!==null)cancelAnimationFrame(mapFitFrame);
  mapFitFrame=requestAnimationFrame(()=>{
    mapFitFrame=null;
    if(viewportBounds||keepMapView)return;
    refreshMapSize();
    const selected=currentResults.find(store=>store.id===selectedId);
    if(selected&&hasCoordinates(selected))fitVisiblePoints([selected.coordinates],map.getZoom());
    else fitResults();
  });
}
$('#map-sheet').addEventListener('transitionend',event=>{
  if(event.target===$('#map-sheet')&&['height','max-height'].includes(event.propertyName))scheduleMapFit();
});
function fitResults() { if(viewportBounds)return;fitVisiblePoints(currentResults.filter(hasCoordinates).map(store=>store.coordinates)); }
function renderMarkers(fit=true) {
  if(!map||!markers)return; markers.clearLayers();
  const groups=new Map();
  // Keep individual shops visible at neighbourhood and city viewing scales.
  // Only cluster at a wider overview, using a smaller cell to avoid early merging.
  for(const store of currentResults.filter(hasCoordinates)){const point=map.project(store.coordinates,map.getZoom());const key=showStoreNames.checked||map.getZoom()>=14||store.id===selectedId?store.id:`${Math.floor(point.x/40)}:${Math.floor(point.y/40)}`;if(!groups.has(key))groups.set(key,[]);groups.get(key).push(store);}
  for(const group of groups.values()){
    if(group.length>1){const position=group.reduce((a,s)=>[a[0]+s.coordinates[0]/group.length,a[1]+s.coordinates[1]/group.length],[0,0]);const count=element('span','cluster-count',String(group.length));const marker=L.marker(position,{icon:L.divIcon({className:'store-cluster',html:count,iconSize:[46,46],iconAnchor:[23,23]}),title:`${group.length} 家店，點選放大`,alt:`${group.length} 家店，點選放大`}).addTo(markers);marker.on('click',()=>map.fitBounds(L.latLngBounds(group.map(s=>s.coordinates)),{padding:[65,65],maxZoom:17}));continue;}
    const store=group[0];const pin=element('span','pin-shape');pin.append(brandVisual(store));const markerIcon=L.divIcon({className:`store-pin ${store.auditPending?'pending-pin':''} ${store.id===selectedId?'is-selected':''}`,html:pin,iconSize:[46,54],iconAnchor:[23,54]});const marker=L.marker(store.coordinates,{icon:markerIcon,title:`${store.name} ${store.branch??''}${store.auditPending?' · 不符合':''}`,alt:`${store.name} ${store.branch??''}${store.auditPending?' · 不符合':''}`}).addTo(markers);const label=element('span','',`${store.name} ${store.branch??''}${store.auditPending?' · 不符合':''}`);marker.bindTooltip(label,{className:`store-label ${store.id===selectedId?'selected-label':''}`,direction:'top',offset:[0,-55],permanent:showStoreNames.checked || store.id===selectedId});marker.on('click',()=>selectStore(store,false));}
  if(fit)fitResults();
}
function render(fit=true) {
  if(!data)return; const query=normalize(search.value);
  currentResults=availableStores.filter(store=>normalize(MapRecords.searchable(store)).includes(query)&&(activeCategory==='全部'||store.categories?.includes(activeCategory))&&MapRecords.matchesService(store,$('#service').value,allowedMethod)&&(!viewportBounds||hasCoordinates(store)&&viewportBounds.contains(store.coordinates)));
  $('#clear-search').hidden=!search.value;$('#result-summary').textContent=`${viewportBounds?'地圖範圍內':'目前顯示'} ${currentResults.length} 家符合店家`;
  if(selectedId!==null&&!currentResults.some(store=>store.id===selectedId)){selectedId=null;setSheet('collapsed');}
  list.replaceChildren();if(currentResults.length)currentResults.slice(0,100).forEach(store=>list.append(createCard(store)));else emptyState(list,'沒有符合的店家','試試其他店名或訂餐服務。');
  if(currentResults.length>100)list.append(element('p','candidate-hint',`先顯示前100家，共${currentResults.length}家。請輸入店名或地址縮小範圍；地圖仍顯示全部符合的獨立定位。`));
  if(!viewportBounds)$('#search-map-area').textContent='移動地圖自動搜尋';
  renderDetail(currentResults.find(store=>store.id===selectedId));sizeMapView();renderMarkers(fit);
  $('#map-message').hidden=Boolean(map&&!mapFailed);$('#map-message').textContent='地圖暫時無法載入。你仍可透過「店家清單」搜尋、查看LINE線索及已確認入口。';
  for(const button of $('#categories').children)button.setAttribute('aria-pressed',String(button.dataset.category===activeCategory));
  sizeMapView();
}
function setView(view) { activeView=view;$('#map-view').hidden=view!=='map';$('#list-view').hidden=view!=='list';$('#about-view').hidden=view!=='about';$('#list-title').textContent='店家清單';for(const button of document.querySelectorAll('[data-view]')){if(button.dataset.view===view)button.setAttribute('aria-current','page');else button.removeAttribute('aria-current');}render();if(view==='map'&&map)requestAnimationFrame(()=>{refreshMapSize();fitResults();}); }
for(const [name,glyph] of categoryDefinitions){const button=element('button','category-button',name);button.type='button';button.dataset.category=name;button.setAttribute('aria-pressed',String(name==='全部'));button.prepend(icon(glyph));button.addEventListener('click',()=>{activeCategory=name;render();});$('#categories').append(button);}
showStoreNames.addEventListener('change',()=>{
  try { localStorage.setItem('food-map-show-store-names',String(showStoreNames.checked)); } catch {}
  renderMarkers(false);
});
function searchMapArea(){
  if(!map||activeView!=='map')return;
  clearTimeout(autoSearchTimer);
  viewportBounds=map.getBounds();
  selectedId=null;keepMapView=true;setSheet('collapsed');
  search.value='';activeCategory='全部';$('#service').value='all';

  render(false);
  $('#search-map-area').textContent=pickingAddress?'請點地圖選擇距離起點':'已顯示此範圍符合店家';
}
$('#search-map-area').addEventListener('click',searchMapArea);

for(const button of document.querySelectorAll('[data-sheet]'))button.addEventListener('click',()=>setSheet(button.dataset.sheet));
const sheetStates=['collapsed','detail'];
const handle=$('#sheet-handle');let dragStart=null,suppressHandleClick=false;
handle.addEventListener('click',()=>{if(suppressHandleClick){suppressHandleClick=false;return;}setSheet(sheetStates[(sheetStates.indexOf(sheetState)+1)%sheetStates.length]);});
handle.addEventListener('keydown',event=>{if(!['ArrowUp','ArrowDown','Home','End'].includes(event.key))return;event.preventDefault();const step=event.key==='ArrowUp'?1:-1;setSheet(event.key==='Home'?'collapsed':event.key==='End'?'detail':sheetStates[Math.max(0,Math.min(sheetStates.length-1,sheetStates.indexOf(sheetState)+step))]);});
handle.addEventListener('pointerdown',event=>{dragStart=event.clientY;handle.setPointerCapture(event.pointerId);});
handle.addEventListener('pointerup',event=>{if(dragStart===null)return;const delta=dragStart-event.clientY;dragStart=null;if(Math.abs(delta)<35)return;suppressHandleClick=true;setSheet(sheetStates[Math.max(0,Math.min(sheetStates.length-1,sheetStates.indexOf(sheetState)+(delta>0?1:-1)))]);});
handle.addEventListener('pointercancel',()=>{dragStart=null;});
function sizeMapView(){if(activeView!=='map')return;const top=$('#map-view').getBoundingClientRect().top;const nav=document.querySelector('.bottom-nav').getBoundingClientRect();const height=`${Math.max(360,nav.top-top-12)}px`;const changed=$('#map-view').style.getPropertyValue('--map-view-height')!==height;$('#map-view').style.setProperty('--map-view-height',height);if(changed){refreshMapSize();scheduleMapFit();}}
search.addEventListener('input',()=>{if(search.value){viewportBounds=null;}render();});$('#clear-search').addEventListener('click',()=>{search.value='';selectedId=null;setSheet('collapsed');render();search.focus();});$('#search-form').addEventListener('submit',event=>event.preventDefault());$('#filter-toggle').addEventListener('click',()=>{const open=$('#service-filters').hidden;$('#service-filters').hidden=!open;$('#filter-toggle').setAttribute('aria-expanded',String(open));sizeMapView();});$('#service').addEventListener('change',()=>{render();});$('#reset-map').addEventListener('click',()=>{viewportBounds=null;selectedId=null;setSheet('collapsed');render();});for(const button of document.querySelectorAll('[data-view]'))button.addEventListener('click',()=>{setView(button.dataset.view);sizeMapView();});
function updateReference(){
  $('#address-label').textContent=referenceLocation?referenceLocation.label.replace(/^新北市新店區/,''):'選擇地址';
  $('#address-picker').setAttribute('title',referenceLocation?.label??'選擇距離起點地址');
  referenceMarker?.remove();referenceMarker=null;
  if(referenceLocation&&map&&L.circleMarker)referenceMarker=L.circleMarker(referenceLocation.coordinates,{radius:8,color:'#ffffff',weight:3,fillColor:'#2866b1',fillOpacity:1,interactive:false}).addTo(map);
}
function selectReference(label,coordinates){
  referenceLocation={label,coordinates};pickingAddress=false;keepMapView=true;
  $('#address-dialog').close();updateReference();
  if(map){
    if(activeView!=='map')setView('map');
    programmaticMapMove++;
    try{map.setView(coordinates,16,{animate:false});}finally{programmaticMapMove--;}
    searchMapArea();
  }else render(false);
}
$('#address-picker').addEventListener('click',()=>{
  $('#address-dialog').showModal();$('#address-query').focus();
});
$('#close-address').addEventListener('click',()=>$('#address-dialog').close());
$('#address-form').addEventListener('submit',async event=>{
  event.preventDefault();const query=$('#address-query').value.trim();
  if(AddressSearch.normalize(query).length<2){$('#address-status').textContent='請輸入至少兩個字的路名或地址。';return;}
  const submit=$('#address-submit');submit.disabled=true;$('#address-results').replaceChildren();
  $('#address-status').textContent='正在搜尋地址…';
  try{
    if(!addressData){
      const response=await fetch('./address-index.json',{cache:'force-cache'});
      if(!response.ok)throw Error('Address data unavailable');
      const payload=await response.json();if(!Array.isArray(payload.records))throw Error('Invalid address data');
      addressData=payload.records;
    }
    const results=AddressSearch.search(addressData,query);
    $('#address-status').textContent=results.length?`請選擇地址${results.length===25?'（先顯示25筆，請補上門牌縮小範圍）':''}`:'找不到門牌，請補完整路段與號碼，或改用地圖選位置。';
    for(const [label,lat,lng] of results){
      const button=element('button','address-result',label);button.type='button';
      button.addEventListener('click',()=>selectReference(label,[lat,lng]));$('#address-results').append(button);
    }
  }catch{$('#address-status').textContent='地址資料載入失敗，請再試一次，或在地圖選位置。';}
  finally{submit.disabled=false;}
});
$('#clear-address').addEventListener('click',()=>{
  referenceLocation=null;pickingAddress=false;updateReference();$('#address-dialog').close();render(false);
});
$('#pick-map-address').addEventListener('click',()=>{
  $('#address-dialog').close();if(activeView!=='map')setView('map');
  pickingAddress=true;selectedId=null;keepMapView=true;setSheet('collapsed');
  $('#search-map-area').textContent='請點地圖選擇距離起點';
});
async function start() {
  try {const response=await fetch('./stores.json',{cache:'no-store'});if(!response.ok)throw new Error(`HTTP ${response.status}`);data=await response.json();if(!Array.isArray(data.stores))throw new Error('Invalid store data');availableStores=data.stores.filter(store=>(store.ordering??[]).some(allowedMethod));}
  catch(error){$('#result-summary').textContent='無法讀取店家資料，請重新整理。';emptyState(detail,'店家資料載入失敗','請透過本機 HTTP 伺服器開啟網站。');search.disabled=true;console.error(error);return;}
  let candidates=[];
  try{const response=await fetch('./map-candidates.json',{cache:'no-store'});if(!response.ok)throw Error(`HTTP ${response.status}`);const payload=await response.json();if(!Array.isArray(payload.records))throw Error('Invalid map candidates');candidates=payload.records;}catch(error){$('#result-summary').textContent='店家判定資料載入失敗，請重新整理。';search.disabled=true;console.error(error);return;}
  availableStores=MapRecords.merge(data.stores,candidates,allowedMethod).filter(store=>!store.auditPending);

  if(search.value){viewportBounds=null;$('#service').value='all';}
  $('#data-date').textContent=`店家資料查核日期：${data.coverage?.checkedAt??'尚未提供'}。資訊持續整理中。`;
  selectedId=null;
  if(search.value)selectedId=availableStores.find(s=>s.id===initialQuery.get('id'))?.id??availableStores.find(s=>normalize(MapRecords.searchable(s)).includes(normalize(search.value)))?.id??null;
  if(window.L){try{map=L.map('map',{zoomControl:false,scrollWheelZoom:true,trackResize:false}).setView(data.mapCenter,data.mapZoom);L.control.zoom({position:'topright'}).addTo(map);const tiles=L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'}).addTo(map);let failed=0;tiles.on('tileerror',()=>{if(++failed>=3){mapFailed=true;$('#map-message').hidden=false;}});tiles.on('tileload',()=>{failed=0;mapFailed=false;$('#map-message').hidden=true;});markers=L.layerGroup().addTo(map);}catch(error){mapFailed=true;console.error(error);}}else mapFailed=true;
  map?.on('zoomend',()=>renderMarkers(false));
  map?.on('click',event=>{
    if(pickingAddress){selectReference('地圖選定位置',[event.latlng.lat,event.latlng.lng]);return;}
    selectedId=null;
    setSheet('collapsed');
    searchMapArea();
  });
  map?.on('movestart',()=>{
    clearTimeout(autoSearchTimer);
    if(programmaticMapMove||activeView!=='map')return;
    keepMapView=true;selectedId=null;setSheet('collapsed');
  });
  map?.on('moveend',()=>{
    renderSheetSummary(currentResults.find(s=>s.id===selectedId));
    if(programmaticMapMove||activeView!=='map')return;
    $('#search-map-area').textContent='正在更新此範圍…';
    clearTimeout(autoSearchTimer);
    autoSearchTimer=setTimeout(searchMapArea,250);
  });
  $('#reset-map').disabled=!map;$('#search-map-area').disabled=!map;
  sizeMapView();render();setSheet(search.value&&currentResults.some(store=>store.id===selectedId)?'detail':'collapsed');
  let resizeTimer;window.addEventListener('resize',()=>{clearTimeout(resizeTimer);resizeTimer=setTimeout(sizeMapView,150);});
}
start();
