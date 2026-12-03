'use strict';
const auditQuery=document.querySelector('#audit-query');
const auditStatus=document.querySelector('#audit-status');
const auditResults=document.querySelector('#audit-results');
const statusNames={qualified:'符合',pending:'待確認',confirmed_unqualified:'已確認不符合'};
let auditData, auditPage=1;
const initial=new URLSearchParams(location.search);
auditQuery.value=(initial.get('q')??'').slice(0,200);
const initialStatus=initial.get('status')==='confirmed'?'qualified':initial.get('status');
if(['qualified','pending','confirmed_unqualified'].includes(initialStatus))auditStatus.value=initialStatus;
function node(tag,cls,text) {const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;}
function addSources(container,record,urls,approved=false) {
  const valid=[...new Set(urls??[])].filter(u=>AuditSearch.safeUrl(u));
  for(const value of valid.slice(0,8)) {
    const url=AuditSearch.safeUrl(value),a=node('a','source',`${AuditSearch.sourceLabel(record,value,approved)} · ${url.hostname}`);
    a.href=url.href;a.target='_blank';a.rel='noopener noreferrer';container.append(a);
  }
  if(valid.length>8)container.append(node('p','muted',`另有 ${valid.length-8} 個來源，請見完整查核 CSV。`));
}
function renderAudit() {
  if(!auditData)return;
  const result=AuditSearch.selectPage(auditData.records,auditQuery.value,auditStatus.value,auditPage);auditPage=result.page;
  const params=new URLSearchParams();if(auditQuery.value)params.set('q',auditQuery.value);if(auditStatus.value!=='all')params.set('status',auditStatus.value);
  history.replaceState(null,'',`${location.pathname}${params.size?'?'+params:''}`);
  document.querySelector('#audit-summary').textContent=`找到 ${result.total} 筆 · 全部母表 ${auditData.count} 筆（符合 ${auditData.qualification_counts?.qualified??auditData.status_counts.confirmed??0}、待確認 ${auditData.qualification_counts?.pending??auditData.status_counts.pending??0}、已確認不符合 ${auditData.qualification_counts?.confirmed_unqualified??0}）。每頁最多 25 筆。`;
  auditResults.replaceChildren();
  if(!result.total)auditResults.append(node('p','empty','沒有符合的盤點紀錄。可試較短店名、地址或清除狀態篩選；不代表當地沒有該店。'));
  for(const r of result.records) {
    const q=AuditSearch.qualification(r),css={qualified:'confirmed',pending:'pending',confirmed_unqualified:'excluded'}[q];
    const card=node('article','audit-card'),head=node('div','card-head');
    head.append(node('h2','',`${r.name}${r.branch?' · '+r.branch:''}`),node('span',`badge ${css}`,statusNames[q]));
    card.append(head,node('p','',r.address||'地址未記錄，身分待核'),node('p','metadata',`紀錄 ID：${r.id} · ${r.scope} · 查核日期：${r.decision_checked_at||r.checked_at||'未記錄'}`),node('p','status-detail',r.status_detail),node('p','reason',r.qualification_reason||r.reason));
    if(r.aliases?.length)card.append(node('p','metadata',`店家別名：${r.aliases.join('、')}`));
    if(r.line_id)card.append(node('p','line-id',`LINE ID：${r.line_id}（已記錄識別碼，點餐流程依查核狀態）`));
    if(r.line_id_clue)card.append(node('p','line-id',`LINE ID 線索（待核身分）：${r.line_id_clue}`));
    if(q==='qualified'){const link=node('a','map-link','查看主地圖店家');link.href='index.html?q='+encodeURIComponent(r.name)+'&id='+encodeURIComponent(r.id);card.append(link);}else card.append(node('p','metadata','僅保留盤點紀錄，不顯示於主地圖；待確認者接續查核，已確認不符合者有新證據時再查核。'));
    const details=node('details'),summary=node('summary','','來源與 LINE 線索');details.append(summary);
    const sources=node('div','sources');addSources(sources,r,r.official_sources,true);addSources(sources,r,[...(r.line_links??[]),...(r.sources??[])].filter(u=>!r.official_sources?.includes(u)));
    if(!sources.children.length)sources.append(node('p','muted','尚缺可追溯證據，保留待確認。'));
    details.append(sources);card.append(details);auditResults.append(card);
  }
  document.querySelector('#audit-page-number').textContent=`第 ${result.page} / ${result.pages} 頁`;
  document.querySelector('#audit-prev').disabled=result.page<=1;document.querySelector('#audit-next').disabled=result.page>=result.pages;
}
document.querySelector('#audit-search').addEventListener('submit',e=>{e.preventDefault();auditPage=1;renderAudit();});
auditQuery.addEventListener('input',()=>{auditPage=1;renderAudit();});auditStatus.addEventListener('change',()=>{auditPage=1;renderAudit();});
for(const [id,step] of [['#audit-prev',-1],['#audit-next',1]])document.querySelector(id).addEventListener('click',()=>{auditPage+=step;renderAudit();document.querySelector('#audit-summary').scrollIntoView({block:'start'});});
(async()=>{try {
  const response=await fetch('audit-records.json',{cache:'no-store'});if(!response.ok)throw Error(`HTTP ${response.status}`);
  auditData=await response.json();if(!Array.isArray(auditData.records)||auditData.count!==auditData.records.length)throw Error('Invalid audit data');
  document.querySelector('#audit-date').textContent=`本輪最新記錄日期：${auditData.checked_at||'未記錄'}。判定由JSON主檔同步產生；CSV僅為匯出檔，未宣稱全區普查完成。`;renderAudit();
}catch(error){document.querySelector('#audit-summary').textContent='盤點資料讀取失敗。請重新整理，或下載完整查核 CSV；本頁需透過 HTTP 開啟。';console.error(error);}})();
