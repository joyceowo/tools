/* Only direct pickup and merchant delivery ordering links are eligible. */
const $ = selector => document.querySelector(selector);
const search = $('#search');
const list = $('#store-list');
const detail = $('#store-detail');
const categoryDefinitions = [['全部','grid'],['早餐','breakfast'],['便當','box'],['麵食','noodles'],['漢堡','burger'],['飲料','drink']];
let data, map, markers;
let selectedId = null, activeCategory = '全部', activeView = 'map';
let availableStores = [], currentResults = [], mapFailed = false;
let favorites = new Set();
try { const saved = JSON.parse(localStorage.getItem('food-map-favorites') || '[]'); if(Array.isArray(saved)) favorites = new Set(saved.filter(id=>typeof id==='string')); } catch {}
function normalize(value) { return String(value ?? '').normalize('NFKC').toLocaleLowerCase('zh-TW').replace(/\s+/g,''); }
function element(tag, className, text) { const node=document.createElement(tag); if(className) node.className=className; if(text!==undefined) node.textContent=text; return node; }
function icon(name) { const svg=document.createElementNS('http://www.w3.org/2000/svg','svg'); svg.classList.add('icon'); svg.setAttribute('aria-hidden','true'); const use=document.createElementNS('http://www.w3.org/2000/svg','use'); use.setAttribute('href',`#i-${name}`); svg.append(use); return svg; }
function validUrl(value) { try { const url=new URL(value); return ['http:','https:'].includes(url.protocol)?url:null; } catch {return null;} }
function allowedMethod(method) {
  const url=validUrl(method.url);
  if(!url || !method.services?.some(service=>['pickup','store-delivery'].includes(service))) return false;
  const host=url.hostname.toLowerCase();
  if(['foodpanda.com','foodpanda.com.tw','ubereats.com','uber.com'].some(domain=>host===domain || host.endsWith('.'+domain))) return false;
  if(/foodpanda|ubereats|uber\s*eats|熊貓/i.test(method.label??'')) return false;
  const resolved=method.resolvedUrl ? validUrl(method.resolvedUrl) : null;
  if(method.resolvedUrl && !resolved) return false;
  if(resolved && ['foodpanda.com','foodpanda.com.tw','ubereats.com','uber.com'].some(domain=>resolved.hostname===domain || resolved.hostname.endsWith('.'+domain))) return false;
  return true;
}
function methodsFor(store) { const service=$('#service').value; return (store.ordering??[]).filter(allowedMethod).filter(method=>service==='all'||method.services.includes(service)); }
function hasCoordinates(store) { return Array.isArray(store.coordinates)&&store.coordinates.length===2&&store.coordinates.every(Number.isFinite)&&Math.abs(store.coordinates[0])<=90&&Math.abs(store.coordinates[1])<=180; }
function categoryIcon(store) { return ({'早餐':'breakfast','便當':'box','麵食':'noodles','漢堡':'burger','飲料':'drink'})[store.categories?.[0] ?? store.category] || 'box'; }
function brandVisual(store, extraClass='') {
  const visual=element('span',`brand-visual ${extraClass}`.trim());visual.setAttribute('aria-hidden','true');
  const fallback=icon(categoryIcon(store));fallback.classList.add('brand-fallback');visual.append(fallback);
  const logo=store.logo?.url;
  if(typeof logo==='string' && /^assets\/logos\/[a-z0-9-]+\.(png|jpe?g|webp|svg)$/.test(logo)) {
    const img=element('img','brand-logo-img');img.alt='';img.decoding='async';
    img.addEventListener('load',()=>visual.classList.add('logo-loaded'),{once:true});
    img.addEventListener('error',()=>{visual.classList.remove('logo-loaded');img.remove();},{once:true});
    img.src=logo;visual.append(img);
  }
  return visual;
}
function serviceBadges(store) {
  const services=new Set(methodsFor(store).flatMap(method=>method.services));
  const group=element('div','service-options');group.setAttribute('role','group');group.setAttribute('aria-label','提供的訂餐服務');
  for(const [service,label,glyph] of [['pickup','線上自取','pickup'],['store-delivery','店家外送','delivery']]) {
    if(!services.has(service)) continue;
    const badge=element('span',`service-option ${service}`,label);badge.prepend(icon(glyph));group.append(badge);
  }
  return group;
}
function favoriteButton(store) { const button=element('button','icon-button favorite-button'); button.type='button'; button.append(icon('heart')); button.setAttribute('aria-label',`${favorites.has(store.id)?'取消收藏':'收藏'} ${store.name} ${store.branch??''}`); button.setAttribute('aria-pressed',String(favorites.has(store.id))); button.addEventListener('click',()=>{if(favorites.has(store.id))favorites.delete(store.id);else favorites.add(store.id);try{localStorage.setItem('food-map-favorites',JSON.stringify([...favorites]));}catch{$('#result-summary').textContent='目前瀏覽器無法儲存收藏；本次仍可使用。';}render(false);}); return button; }
function orderingLinks(store,container) { for(const method of methodsFor(store)){const link=element('a',`order-link ${method.url.includes('nidin.shop')?'nidin':method.type==='line'?'line':''}`,method.label);link.href=method.url;link.target='_blank';link.rel='noopener noreferrer';link.setAttribute('aria-label',`${store.name} ${store.branch??''}：${method.label}（另開分頁）`);link.prepend(icon('external'));container.append(link);} }
function emptyState(container,title,message) { const box=element('div','empty-state');box.append(element('strong','',title),element('span','',message));container.replaceChildren(box); }
function renderDetail(store) {
  if(!store){emptyState(detail,activeView==='favorites'?'還沒有符合的收藏':'沒有符合的店家','試試其他分類或店名。');return;}
  detail.replaceChildren(); const top=element('div','detail-top');
  const tile=element('div',`food-tile ${categoryIcon(store)==='drink'?'drinks':categoryIcon(store)==='breakfast'?'breakfast':''}`);tile.setAttribute('aria-hidden','true');tile.append(brandVisual(store));
  const title=element('div','detail-title');title.append(element('h3','',store.name),element('p','detail-branch',store.branch));const category=element('div','detail-category',(store.categories??[store.category]).join('・'));title.append(category);top.append(tile,title,favoriteButton(store));
  const address=element('p','address-line');address.append(icon('pin'),element('span','',store.address||'地址整理中'));
  const section=element('div','ordering-section');const heading=element('h2','','訂餐方式');heading.prepend(icon('cart'));const actions=element('div','order-actions');orderingLinks(store,actions);section.append(heading,actions,element('p','order-caption','取餐時間、外送範圍與可訂品項，請以店家點餐頁為準。'));
  detail.append(top,address,serviceBadges(store));
  if(store.deliveryNotes && methodsFor(store).some(method=>method.services.includes('store-delivery'))) detail.append(element('p','delivery-note',store.deliveryNotes));
  detail.append(section);
}
function selectStore(store,move=true) { selectedId=store.id;renderDetail(store);renderMarkers(false); if(map&&move&&hasCoordinates(store))map.setView(store.coordinates,16); }
function createCard(store) { const card=element('article','store-card');card.classList.toggle('is-selected',store.id===selectedId);const head=element('div','card-heading');const titles=element('div');titles.append(element('h3','',store.name),element('span','',store.branch));head.append(brandVisual(store,'card-logo'),titles,favoriteButton(store));const actions=element('div','order-actions');orderingLinks(store,actions);const locate=element('button','card-locate','在地圖查看');locate.type='button';locate.prepend(icon('pin'));locate.addEventListener('click',()=>{selectedId=store.id;setView('map');selectStore(store);window.scrollTo({top:0,behavior:'smooth'});});card.append(head,element('p','',store.address),serviceBadges(store),actions,locate);return card; }
function fitResults() { const points=currentResults.filter(hasCoordinates).map(store=>store.coordinates);if(map&&points.length){const desktop=window.matchMedia('(min-width: 651px)').matches;map.fitBounds(L.latLngBounds(points),{paddingTopLeft:desktop?[440,60]:[45,45],paddingBottomRight:[55,55],maxZoom:16});} }
function renderMarkers(fit=true) {
  if(!map||!markers)return; markers.clearLayers();
  for(const store of currentResults.filter(hasCoordinates)){const pin=element('span','pin-shape');pin.append(brandVisual(store));const markerIcon=L.divIcon({className:`store-pin ${store.id===selectedId?'is-selected':''}`,html:pin,iconSize:[46,54],iconAnchor:[23,54]});const marker=L.marker(store.coordinates,{icon:markerIcon,title:`${store.name} ${store.branch??''}`,alt:`${store.name} ${store.branch??''}`}).addTo(markers);const label=element('span','',`${store.name} ${store.branch??''}`);marker.bindTooltip(label,{className:'store-label',direction:'top',offset:[0,-55],permanent:store.id===selectedId});marker.on('click',()=>selectStore(store,false));}
  if(fit)fitResults();
}
function render(fit=true) {
  if(!data)return; const query=normalize(search.value);
  currentResults=availableStores.filter(store=>normalize(`${store.name}${store.branch??''}`).includes(query)&&(activeCategory==='全部'||store.categories?.includes(activeCategory))&&methodsFor(store).length&&(activeView!=='favorites'||favorites.has(store.id)));
  $('#clear-search').hidden=!search.value;$('#result-summary').textContent=`${activeView==='favorites'?'我的收藏':'符合條件'} ${currentResults.length} 家`;
  if(!currentResults.some(store=>store.id===selectedId)) selectedId=currentResults[0]?.id??null;
  list.replaceChildren();if(currentResults.length)currentResults.forEach(store=>list.append(createCard(store)));else emptyState(list,activeView==='favorites'?'還沒有符合的收藏':'沒有符合的店家',activeView==='favorites'?'點選店家旁的愛心，收藏常訂的店。':'試試其他店名、分類或訂餐服務。');
  renderDetail(currentResults.find(store=>store.id===selectedId));renderMarkers(fit);
  $('#map-message').hidden=Boolean(map&&!mapFailed);$('#map-message').textContent='地圖暫時無法載入。你仍可透過「店家清單」搜尋及訂餐。';
  for(const button of $('#categories').children)button.setAttribute('aria-pressed',String(button.dataset.category===activeCategory));
}
function setView(view) { activeView=view;$('#map-view').hidden=view!=='map';$('#list-view').hidden=!['list','favorites'].includes(view);$('#about-view').hidden=view!=='about';$('#list-title').textContent=view==='favorites'?'我的收藏':'店家清單';for(const button of document.querySelectorAll('[data-view]')){if(button.dataset.view===view)button.setAttribute('aria-current','page');else button.removeAttribute('aria-current');}render();if(view==='map'&&map)requestAnimationFrame(()=>{map.invalidateSize();fitResults();}); }
for(const [name,glyph] of categoryDefinitions){const button=element('button','category-button',name);button.type='button';button.dataset.category=name;button.setAttribute('aria-pressed',String(name==='全部'));button.prepend(icon(glyph));button.addEventListener('click',()=>{activeCategory=name;render();});$('#categories').append(button);}
search.addEventListener('input',()=>render());$('#clear-search').addEventListener('click',()=>{search.value='';render();search.focus();});$('#search-form').addEventListener('submit',event=>event.preventDefault());$('#filter-toggle').addEventListener('click',()=>{const open=$('#service-filters').hidden;$('#service-filters').hidden=!open;$('#filter-toggle').setAttribute('aria-expanded',String(open));});$('#service').addEventListener('change',()=>render());$('#reset-map').addEventListener('click',fitResults);for(const button of document.querySelectorAll('[data-view]'))button.addEventListener('click',()=>setView(button.dataset.view));
async function start() {
  try {const response=await fetch('./stores.json');if(!response.ok)throw new Error(`HTTP ${response.status}`);data=await response.json();if(!Array.isArray(data.stores))throw new Error('Invalid store data');availableStores=data.stores.filter(store=>(store.ordering??[]).some(allowedMethod));}
  catch(error){$('#result-summary').textContent='無法讀取店家資料，請重新整理。';emptyState(detail,'店家資料載入失敗','請透過本機 HTTP 伺服器開啟網站。');search.disabled=true;console.error(error);return;}
  $('#data-date').textContent=`店家資料查核日期：${data.coverage?.checkedAt??'尚未提供'}。資訊持續整理中。`;
  if(window.L){try{map=L.map('map',{zoomControl:false,scrollWheelZoom:true}).setView(data.mapCenter,data.mapZoom);L.control.zoom({position:'topright'}).addTo(map);const tiles=L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'}).addTo(map);let failed=0;tiles.on('tileerror',()=>{if(++failed>=3){mapFailed=true;$('#map-message').hidden=false;}});tiles.on('tileload',()=>{failed=0;mapFailed=false;$('#map-message').hidden=true;});markers=L.layerGroup().addTo(map);}catch(error){mapFailed=true;console.error(error);}}else mapFailed=true;
  $('#reset-map').disabled=!map;render();
  let resizeTimer;window.addEventListener('resize',()=>{clearTimeout(resizeTimer);resizeTimer=setTimeout(()=>{map?.invalidateSize();if(activeView==='map')fitResults();},150);});
}
start();
