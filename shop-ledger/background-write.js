// Only confirmed rows go into the ledger cache. Pending edits are a separate projection.
export function changes(job) {
  const {record,records,expectedRecord,expectedRecords}=job.payload;
  return {
    before:expectedRecords ?? (expectedRecord?[expectedRecord]:[]),
    after:records ?? (job.action==='delete'?[]:[record]),
  };
}

const fields=['date','store','category','amount','type','note'];
function matches(actual,wanted){
  return actual && fields.every(k=>(actual[k]??'')===(wanted[k]??''));
}

export function statusOf(rows,job){
  const {before,after}=changes(job);
  const current=new Map(rows.map(r=>[r.id,r]));
  const next=new Set(after.map(r=>r.id));
  const old=new Set(before.map(r=>r.id));
  const day=job.payload.originalDate;
  const completeDay=ids=>!day||rows.every(r=>r.date!==day||ids.has(r.id));
  if(after.every(r=>matches(current.get(r.id),r)) &&
     before.every(r=>next.has(r.id)||!current.has(r.id)) && completeDay(next))return 'confirmed';
  if(before.every(r=>matches(current.get(r.id),r)&&current.get(r.id).updatedAt===r.updatedAt) &&
     after.every(r=>old.has(r.id)||!current.has(r.id)) && completeDay(old))return 'unchanged';
  return 'conflict';
}

export function project(rows,job){
  const {before,after}=changes(job);
  const ids=new Set(before.map(r=>r.id));
  const saved=rows.filter(r=>!ids.has(r.id));
  saved.splice(ids.size?rows.findIndex(r=>ids.has(r.id)):saved.length,0,...after);
  return saved;
}

// A lost HTTP response doesn't mean the write failed. Never replay on timeout.
export async function reconcile(job,write,read){
  let reason;
  if(write){
    try{
      const rows=await write();
      if(statusOf(rows,job)==='confirmed')return {state:'confirmed',rows};
    }catch(error){reason=error;}
  }
  try{
    const rows=await read();
    return {state:statusOf(rows,job),rows,reason};
  }catch(error){
    return {state:'unknown',reason:reason||error};
  }
}
