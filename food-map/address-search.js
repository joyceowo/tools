(function(root){
  function normalize(value){return String(value??'').normalize('NFKC').replace(/臺/g,'台').replace(/([一二三四五六七八九十])段/g,(_,n)=>`${'一二三四五六七八九十'.indexOf(n)+1}段`).replace(/\s+/g,'').toLowerCase();}
  function search(records,query,limit=25){
    const term=normalize(query).replace(/^(?:新北市)?新店區/,'');
    if(term.length<2)return [];
    return records.filter(row=>Array.isArray(row)&&typeof row[0]==='string'&&Number.isFinite(row[1])&&Number.isFinite(row[2])&&normalize(row[0]).includes(term)).slice(0,limit);
  }
  const api={normalize,search};if(typeof module==='object')module.exports=api;else root.AddressSearch=api;
})(typeof globalThis==='object'?globalThis:this);
