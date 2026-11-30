(function(root) {
  'use strict';
  const normalize = value => String(value ?? '').normalize('NFKC').toLocaleLowerCase('zh-TW').replace(/\s+/g, '');
  function safeUrl(value) {
    try { const u=new URL(value); return ['https:','http:'].includes(u.protocol)&&!u.username&&!u.password ? u : null; } catch { return null; }
  }
  const qualification = r => r.qualification_status??(r.status==='confirmed'?'qualified':r.status==='confirmed_unqualified'?'confirmed_unqualified':'pending');
  function selectPage(records, query='', status='all', page=1, size=25) {
    const q=normalize(query).slice(0,200);
    const matches=records.filter(r=>(status==='all'||(status==='excluded'?(r.scope_excluded||r.status==='excluded'):qualification(r)===({'confirmed':'qualified'}[status]??status)))&&normalize([r.name,...(r.aliases??[]),r.branch,r.address,r.line_id,r.line_id_clue,r.id].join(' ')).includes(q));
    const pages=Math.max(1,Math.ceil(matches.length/size));
    page=Math.max(1,Math.min(pages,Number.isFinite(page)?Math.floor(page):1));
    return {total:matches.length,page,pages,records:matches.slice((page-1)*size,page*size)};
  }
  function sourceLabel(record, url, approved=false) {
    const u=safeUrl(url);
    if(!u)return null;
    if(['line.me','page.line.me','lin.ee','liff.line.me'].includes(u.hostname))return approved&&qualification(record)==='qualified'&&record.line_entry_confirmed===true?'已確認 LINE 訂餐入口':'LINE 線索／加入入口（待確認）';
    return approved&&record.status==='confirmed'?'已核點餐來源':'查核來源';
  }
  const api={qualification,normalize,safeUrl,selectPage,sourceLabel};
  if(typeof module!=='undefined'&&module.exports)module.exports=api;
  else root.AuditSearch=api;
})(globalThis);
