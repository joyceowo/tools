(function(root){
  'use strict';
  const validCoordinates=c=>Array.isArray(c)&&c.length===2&&c.every(Number.isFinite)&&Math.abs(c[0])<=90&&Math.abs(c[1])<=180;
  function independentCandidate(record) {
    const c=record.coordinates;
    let valid=false;
    try {const u=new URL(record.coordinateSource);valid=u.protocol==='https:'&&!u.username&&!u.password&&(
      record.coordinateSourceKind==='openstreetmap'&&u.hostname==='www.openstreetmap.org'&&/^\/(node|way|relation)\/[1-9][0-9]*$/.test(u.pathname)||
      record.coordinateSourceKind==='government_address'&&(u.hostname.endsWith('.gov.tw')||u.hostname==='data.taipei'));
    }catch{}
    const review=record.line_account_review;
    let lineVerified=false;
    let ownerReply=false;
    try {const u=new URL(review?.url);const source=new URL(review.owner_reply_source||review.url);ownerReply=review.owner_reply_provided_id===true&&Boolean(review.owner_reply_source)&&source.protocol==='https:'&&!source.username&&!source.password;const profile=review.account_exists===true&&review.identity_matched===true&&review.public_profile_visible===true;lineVerified=record.line_entry_confirmed===true&&review.status==='confirmed'&&review.review_method==='browser_review'&&(ownerReply||profile)&&/^@[a-zA-Z0-9._-]+$/.test(review.line_id)&&/^\d{4}-\d{2}-\d{2}$/.test(review.checked_at)&&u.protocol==='https:'&&!u.username&&!u.password&&['page.line.me','line.me','lin.ee'].includes(u.hostname);}catch{}
    if(record.qualification_status&&record.qualification_status!=='qualified')lineVerified=false;
    const ordering=lineVerified?[{label:'LINE 聯繫點餐',type:'line',url:review.url,services:['contact'],verifiedAt:review.checked_at,verification:{method:'browser',accountExists:review.account_exists??null,identityMatched:review.identity_matched??null,ownerReplyProvidedId:ownerReply,autonomousOrdering:false}}]:(record.qualification_status==='qualified'?record.ordering??[]:[]);
    const accepted=record.qualification_status==='qualified'||lineVerified;
    return {...record,auditPending:!accepted,qualification_status:record.qualification_status||(lineVerified?'qualified':'pending'),lineEntryConfirmed:lineVerified,ordering,coordinates:valid&&validCoordinates(c)?c:null};
  }
  function merge(stores,candidates,eligible) {
    const byId=new Map();
    const decisions=new Map(candidates.filter(r=>r&&typeof r.id==='string').map(r=>[r.id,r]));
    for(const record of candidates){if(!record||typeof record.id!=='string')continue;const candidate=independentCandidate(record);if(!candidate.auditPending&&!candidate.ordering.some(eligible))candidate.auditPending=true;byId.set(record.id,candidate);}
    for(const store of stores){
      const decision=decisions.get(store.id);
      if(decision?.qualification_status&&decision.qualification_status!=='qualified')continue;
      if((store.ordering??[]).some(eligible)) {
        const candidate=byId.get(store.id);
        byId.set(store.id,{...store,aliases:[...new Set([...(store.aliases??[]),...(candidate?.aliases??[])])],auditPending:false,qualification_status:'qualified'});
      }
    }
    return [...byId.values()];
  }
  const matchesService=(store,service,eligible)=>service==='all'&&(store.auditPending||(store.ordering??[]).some(eligible))||!store.auditPending&&(store.ordering??[]).some(m=>eligible(m)&&m.services.includes(service));
  const searchable=store=>[store.name,store.branch,...(store.aliases??[]),store.address,store.line_id,store.line_id_clue].join(' ');
  const api={merge,independentCandidate,matchesService,searchable,validCoordinates};
  if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.MapRecords=api;
})(globalThis);
