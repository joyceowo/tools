// Sandboxed examples use fixed fixtures and capability flags only.
export function openTips(options,backToManagement){
const host=document.createElement('div');
host.id='ledger-guide';
const root=host.attachShadow({mode:'open'});
root.innerHTML='<link rel="stylesheet" href="./usage-tips.css"><dialog aria-label="使用技巧"><div id="app"><header><button type="button" id="back" autofocus></button><h1>使用技巧</h1></header><main id="tips"><p>示範不會寫入帳本。點動畫可暫停或繼續。</p></main></div></dialog>';
const screen=root.querySelector('dialog');
const controller=new AbortController();
const {signal}=controller;
screen.oncancel=e=>{e.preventDefault();backToManagement()};
const icons={
 back:'M15 5l-7 7 7 7',down:'M5 9l7 7 7-7',right:'M9 5l7 7-7 7',
 calendar:'M5 5h14a2 2 0 012 2v12a2 2 0 01-2 2H5a2 2 0 01-2-2V7a2 2 0 012-2 M7 3v4m10-4v4M3 10h18M7 14h1m4 0h1m4 0h.1M7 17h1m4 0h1',
 enter:'M20 5v8a2 2 0 01-2 2H4m5-5-5 5 5 5',
 search:'M17 10a7 7 0 11-14 0 7 7 0 1114 0M15 15l6 6M7 10h6m-3-3v6',
 mic:'M9 5a3 3 0 016 0v7a3 3 0 01-6 0zM5 10v2a7 7 0 0014 0v-2M12 19v3m-4 0h8',
 store:'M3 10l2-6h14l2 6a3 3 0 01-6 0 3 3 0 01-6 0 3 3 0 01-6 0M4 13v8h16v-8M10 21v-5h4v5',
 edit:'M14 5l5 5M4 20l5-1L21 7a2 2 0 000-3l-1-1a2 2 0 00-3 0L5 15zM14 20h7',
 wave:'M3 10v4m4-8v12m5-15v18m5-14v10m4-7v4',
 play:'M21 12a9 9 0 11-18 0 9 9 0 1118 0M10 8.5l5 3.5-5 3.5z',
 pause:'M8 5v14m8-14v14',again:'M3 11a9 9 0 119 10 9 9 0 01-7-3M3 5v6h6',
 book:'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14'
};
const icon=(name,cls='')=>'<svg class="'+cls+'" viewBox="0 0 24 24" aria-hidden="true"><path d="'+icons[name]+'"/></svg>';
const $=s=>root.querySelector(s);
const badge=income=>'<span class="badge '+(income?'in':'')+'">'+(income?'收入':'支出')+'</span>';
const item=(label,amount,shop='')=>'<div class="item">'+(shop?'<span class="shop">'+shop+'</span>':badge(amount.startsWith('+')))+label+'<strong>'+amount+'</strong></div>';
const paper=s=>'<div class="paper">'+s+'</div>';
const quote=s=>'<div class="quote">「'+s+'」</div>';
const topLine=(a,b)=>'<div class="top"><strong>'+a+'</strong>'+b+'</div>';
function typing(text){
 return '<span class="typing">'+[...text].map((v,n)=>'<i style="animation-delay:'+(.1+n*.16)+'s">'+v+'</i>').join('')+'</span>';
}
Object.assign(icons,{
 overview:'M3 3h18v18H3zM3 10h18M10 10v11',
 list:'M4 6h.1M4 12h.1M4 18h.1M9 6h11M9 12h11M9 18h11',
 add:'M22 12a10 10 0 11-20 0 10 10 0 1120 0M7 12h10m-5-5v10',
 report:'M4 20v-8m5 8V4m6 16V7m5 13V10',
 gear:'M9 3l1-1h4l1 3 3-1 2 3-1 3 3 1v3l-3 1 1 3-3 2-3-1-1 3h-3l-1-3-3 1-2-3 1-3-3-1v-3l3-1-1-3 3-2 2 1zM15 12a3 3 0 11-6 0 3 3 0 116 0',
 bolt:'M14 2L4 14h7l-1 8 10-12h-7z'
});
const topics=[
 ['calendar','連點日期，快速補帳',['總覽','每日結餘月曆'],'<strong>快速點同一天兩下</strong>，就會開啟「記一筆」並帶入日期。限今天或之前。'],
 ['enter','用 Enter 連續記帳',['記一筆','快速記帳','選擇收支分類'],'按 <strong>Enter</strong> 確認分類，輸入金額後再按一次，就會移到下一筆的分類欄。'],
 ['mic','一次說完多筆帳目',['記一筆','日期右側麥克風','開始'],'看到「聆聽中」就能連續說。按「完成」回到草稿，核對後再儲存。'],
 ['store','切換門市，草稿也會保留',['記一筆','快速記帳','門市'],'紫點代表已有草稿，最後可一次儲存所有門市的帳目。']
];
// Cues are shown first. Pulses and keystrokes start later within each step.
const spoken=['收入 3,000','租金 500'];
const labels={
 calendar:['在月曆找到要補帳的日期','連點同一天，開啟「記一筆」','已帶入 1 月 6 日'],
 store:['市集已有兩筆支出','後龍從空白欄位開始','後龍新增一筆租金','兩間門市都有草稿','原來的兩筆還在','儲存前，先核對各店明細'],
 mic:['從「記一筆」開啟語音','按「開始」並允許收音','說　'+spoken[0],'接著說　'+spoken[1],'兩筆都說完了','已帶回兩筆草稿'],
 enter:['先選「租金」','分類已選好','租金 2,000 元','接著輸入「油」']
};
const timing={calendar:[1900,2300],store:[2300,2300,2100,2200,2300],mic:[2400,2200,2200,2300,2400],enter:[2600,1800,2600]};
const cue=(text,side='')=>'<div class="cue '+side+'">'+text+'</div>';
const touch='<i class="pulse"></i>';
const focus=on=>on?' target':'';
function tray(selected,point){
 return '<div class="tray">'+['總覽','明細','記一筆','報表','管理'].map((name,n)=>
 '<span class="'+(selected===n?'selected'+focus(point):'')+'">'+icon(['overview','list','add','report','gear'][n])+name+(point&&n===selected?touch:'')+'</span>').join('')+'</div>';
}
function entryTop(mark){
 return '<div class="switch"><span class="wide on'+focus(mark==='quick')+'">'+icon('bolt')+'快速記帳'+(mark==='quick'?touch:'')+'</span><span>↗ 支出</span><span>↙ 收入</span></div>'+
 (mark==='mic'?cue('點麥克風 ↓','right'):'')+
 '<div class="space"><strong>門市</strong><span class="datefield'+focus(mark==='date')+'">2027/01/06'+icon('calendar')+'</span>'+((mark==='mic'||['live','demo'].includes(options.voice))?'<span class="mic'+focus(mark==='mic')+'">'+icon('mic')+(mark==='mic'?touch:'')+'</span>':'')+'</div>'+
 '<div class="chips"><span>市集</span>'+(options.multiple?'<span>後龍</span>':'')+(options.shared?'<span>共同支出</span>':'')+'</div>';
}
function shell(html,n=2,point=false){
 return '<div class="screen"><div class="content">'+html+'</div>'+tray(n,point)+'</div>';
}
const historyTitle='<div class="top"><strong>上次收支</strong><span>01/05</span><b style="color:var(--purple)">備註　全選</b></div>';
const empty='<div class="cells"><div class="cell" style="justify-content:space-between">選擇收支分類 '+icon('down','arrow')+'</div><div class="cell">金額</div></div>';
function month(i){
 const nums=['520','−300','1,200','','800','450','960','600','300','−150','900','750','980','380'];
 const days=nums.map((v,n)=>'<b class="'+(v.startsWith('−')?'loss':!v?'empty':'')+(n===2?' focusDay':'')+'">'+(n+4)+'<i>'+v+'</i>'+(n===2&&i===1?'<i class="double pulse"></i>':'')+'</b>').join('');
 return shell('<div class="month">'+icon('back')+'2027 年 1 月'+icon('right')+'</div>'+
 '<div class="switch monthly"><span class="on">每日結餘</span><span>去年差異</span></div>'+
 cue(i?'快速連點兩下':'選擇 6 日','day')+'<div class="week">'+[...'一二三四五六日'].map(v=>'<small>'+v+'</small>').join('')+days+'</div>',0);
}
function keyboard(i){
 const key='<kbd class="'+(i===0||i===2?'press':'')+'">Enter '+icon('enter')+'</kbd>';
 const cells=[i?badge(false)+'租金':typing('租金'),i===3?'2,000':i===2?typing('2000'):i===1?'':'金額',i===3?'油':'選擇收支分類','金額'];
 const prompts=['分類選好後按 Enter','在這裡輸入金額 ↓','再按 Enter 換下一筆','下一筆從這裡開始 ↑'];
 return '<div class="screen"><div class="content">'+historyTitle+'<div class="mini">'+item('油','500')+'</div>'+
 '<div class="top"><strong>新增收支</strong>'+key+'</div>'+
 (i<3?cue(prompts[i],i?'right':'left'):'')+
 '<div class="cells">'+cells.map((v,j)=>'<div class="cell '+(j===[0,1,1,2][i]?'active':'')+'">'+v+'</div>').join('')+'</div>'+
 (i===3?cue(prompts[i],'left'):'')+'</div></div>';
}
function spokenItems(count){
 return item('銷售收入','+3,000')+(count===2?item('租金','-500'):'');
}
function spokenDraft(i){
 const words=i===2?typing(spoken[0]):spoken[0]+'，'+(i===3?typing(spoken[1]):spoken[1]);
 return '<div class="quote">'+words+'</div><div class="mini">'+spokenItems(i===2?1:2)+'</div>';
}
function voice(i){
 const wave='<div class="wave">'+Array.from({length:9},(_,j)=>'<i style="animation-delay:-'+(j*.17)+'s"></i>').join('')+'　聆聽中</div>';
 const start=i===1,first=i===2;
 const content=start&&options.voice==='demo'?'<b>模擬語音</b><small>自動示範，不會收音</small>':start?'<b>Gemini 語音記帳</b><small>按開始後使用麥克風</small>':
  wave+spokenDraft(i);
 return '<div class="voiceBody"><div class="voiceHead"><small>關閉</small>語音記帳<span class="liveflag">'+(options.voice==='demo'?'模擬':'Live')+'</span></div>'+
 '<div class="top"><small>2027/01/06</small><strong>市集</strong><small>'+(start?0:first?1:2)+' 筆</small></div><div class="content">'+content+'</div>'+
 (i===4?cue('帶回「記一筆」 ↓','right'):start&&options.voice!=='demo'?cue('開始收音 ↓'):'')+
 '<div class="actions">'+(start&&options.voice!=='demo'?'<span class="purple target">開始'+touch+'</span>':'<span class="ghost">暫停</span><span class="purple'+focus(i===4)+'">✓ 完成'+(i===4?touch:'')+'</span>')+'</div></div>';
}
function frame(id,i){
 if(id==='store')return branchFrame(i);
 if(id==='calendar')return i<2?month(i):shell(entryTop('date')+cue('↑ 日期已帶入，可直接補帳')+empty);
 if(id==='enter')return keyboard(i);
 if(i===0)return shell(entryTop('mic')+empty);
 if(i<5)return voice(i);
 const rows=spokenItems(2);
 return shell('<div class="top"><strong>快速記帳</strong>市集 · 2 筆草稿</div><div class="mini">'+rows+'</div>'+cue('確認無誤再儲存 ↓')+'<div class="purple">儲存帳目</div>');
}
function voiceExamples(){
 const phrases=[];
 if(options.multiple)phrases.push(['跨門市','市集租金 2,000，後龍租金 1,000']);
 phrases.push(['改金額','租金改成 1,500']);
 if(options.shared)phrases.push(['共同支出','共同支出，油費 500']);
 const rows=phrases.map(([label,text])=>{
  const quote=text.replace('，','，</span><wbr><span>');
  return '<div><dt>'+label+'</dt><dd><span>'+quote+'</span></dd></div>';
 });
 return '<div class="examples"><h3>還可以這樣說</h3><dl>'+rows.join('')+'</dl></div>';
}
function branchFrame(step){
 const shop=step>=1&&step<=3?1:0;
 const prompts=['切換到後龍 ↓','↓ 紫點表示草稿還在','輸入租金 1,000 元','切回市集 ↓','↓ 市集草稿已保留','兩間門市一起儲存 ↓'];
 const tabs=['市集','後龍'].map((name,n)=>{
  const point=(step===0&&n===1)||(step===3&&n===0);
  const cls=(n===shop?' current':'')+(n===0||step>=2?' has-draft':'')+focus(point);
  return '<span class="branch'+cls+'">'+name+(point?touch:'')+'</span>';
 }).join('');
 const first=item('租金','2,000')+item('油','500');
 const next=step===1?empty:item('租金',step===2?typing('1,000'):'1,000');
 return '<div class="branches">'+(step===5?'':cue(prompts[step],step===0?'right':'left'))+
 '<div class="branch-tabs">'+tabs+'</div><div class="branch-list">'+(shop?next:first)+'</div>'+
 '<div class="branch-foot"><span>全部合計 · '+(step<2?2:3)+' 筆</span><strong>支出 '+(step<2?'2,500':'3,500')+'</strong></div>'+
  (step===5?cue(prompts[step]):'')+
 '<div class="purple'+focus(step===5)+'">'+(step<2?'儲存帳目':'儲存全部帳目')+'</div></div>';
}
const tips=$('#tips'),back=$('#back');
back.onclick=backToManagement;
back.innerHTML=icon('back')+'<span>管理</span>';
const header=$('header');
const reduce=matchMedia('(prefers-reduced-motion: reduce)');
function build([id,title,path,intro]){

 if(id==='mic'){
  if(options.voice==='demo'){
   path=path.slice(0,2);
   intro='示範帳本會自動模擬語音，不會收音。正式帳本可連續口述，按「完成」後核對草稿。';
   labels.mic[1]='自動播放模擬語音';
  }else{
   labels.mic[1]='按「開始」並允許收音';
   if(options.voice==='quota')intro='<strong>語音額度已用完，目前無法收音。</strong>'+intro;
  }
 }
 const route='<ol class="path" aria-label="操作路徑">'+path.map((part,i)=>'<li>'+(i?icon('right'):'')+part+'</li>').join('')+'</ol>';
 const tag=id==='enter'?'<span class="device">實體鍵盤</span>':'';
 const demo='<div class="demo" data-id="'+id+'"><div class="stage" aria-hidden="true"></div><div class="track" aria-hidden="true"></div><div class="control"><b></b><button data-action="play"></button></div></div>';
 return '<article id="'+id+'"><h2><span class="icon">'+icon(id)+'</span>'+title+tag+'</h2>'+route+'<p>'+intro+'</p>'+
  demo+(id==='mic'?voiceExamples():'')+'</article>';

}
let players=[];
function configure(next){
 if(players.length && next.voice===options.voice && next.multiple===options.multiple && next.shared===options.shared)return;
 options=next;
 for(const [id,...rest] of topics){
  const old=$('#'+id);
  if((id==='store'&&!options.multiple)||(id==='mic'&&options.voice==='hidden')){
   old?.remove();
   continue;
  }
  if(old && id!=='mic')continue;
  const html=build([id,...rest]);
  if(old)old.outerHTML=html;
  else{
   const nextTopic=topics.slice(topics.findIndex(t=>t[0]===id)+1).map(([key])=>$('#'+key)).find(Boolean);
   if(nextTopic)nextTopic.insertAdjacentHTML('beforebegin',html);
   else tips.insertAdjacentHTML('beforeend',html);
  }
 }
 if(active&&!tips.contains(active.box))pause(active,false);
 players=[...tips.querySelectorAll('.demo')].map(box=>{
  const player=players.find(p=>p.box===box)||{box,id:box.dataset.id,step:0,state:'idle',remaining:0,auto:true};
  draw(player,player.state==='paused'||player.state==='playing');
  return player;
 });
 schedule();
}
let active=null,timer=0,settle=0,raf=0;
const targets={
 calendar:[['.focusDay','選擇 6 日'],['.focusDay','快速連點兩下'],['.datefield','日期已帶入',true]],
 enter:[['.active','選好分類，按 Enter'],['.active','輸入金額'],['.active','再按 Enter'],['.active','接著記下一筆',true]],
 mic:[['.mic','點麥克風'],['.actions .purple','開始收音'],null,null,['.actions .purple','帶回草稿'],['.purple','核對後儲存']],
 store:[['.branch:last-child','切換到後龍'],['.has-draft','紫點代表有草稿'],['.branch.current','輸入租金 1,000 元'],['.branch:first-child','切回市集'],['.branch.current','兩筆都還在'],['.purple','一起儲存']]
};
function rect(stage,selector){
 const n=stage.querySelector(selector);
 if(!n)return;
 const a=n.getBoundingClientRect(),b=stage.getBoundingClientRect();
 return {left:a.left-b.left,top:a.top-b.top,width:a.width,height:a.height};
}
const px=v=>v+'px';
function move(el,frames,duration=320,delay=0){
 if(!el?.animate||reduce.matches)return;
 return el.animate(frames,{duration,delay,easing:'cubic-bezier(.22,.8,.32,1)',fill:'backwards'});
}
function decorate(p,stage,prior,animate){
 const {id,step:i}=p;
 stage.querySelectorAll('.float,.halo').forEach(node=>node.remove());
 if(!stage.offsetWidth)return;
 const target=id==='mic'&&i===1&&options.voice==='demo'?null:targets[id][i];
 if(target){
  const [selector,copy,below]=target,anchor=rect(stage,selector),slot=rect(stage,'.cue');
  const tip=document.createElement('span');
  tip.className='float'+(below?' below':'');
  tip.textContent=copy;
  stage.append(tip);
  const x=anchor.left+(id==='store'&&i===1?anchor.width-10:anchor.width/2);
  const left=Math.max(6,Math.min(x-tip.offsetWidth/2,stage.clientWidth-tip.offsetWidth-6));
  const y=slot ? slot.top+(slot.height-tip.offsetHeight)/2 : anchor.top-tip.offsetHeight-8;
  tip.style.left=px(left);tip.style.top=px(Math.max(3,y));
  tip.style.setProperty('--tip',px(Math.min(tip.offsetWidth-12,Math.max(12,x-left))));
  if(animate)move(tip,[{opacity:0,transform:'translateY(5px)'},{opacity:1,transform:'none'}],240,160);
 }
 const current=rect(stage,'.cell.active,.branch.current');
 if(current){
  const halo=document.createElement('div');halo.className='halo';stage.append(halo);
  const coords=r=>Object.fromEntries(Object.entries(r).map(([k,v])=>[k,px(v)]));
  Object.assign(halo.style,coords(current));
  if(animate&&prior)move(halo,[coords(prior),coords(current)],360);
 }
}
// Keep the outgoing layer until its replacement has started moving.
function outgoing(stage,id,i){
 if(reduce.matches || !stage.offsetWidth || !i)return;
 let selector;
 if((id==='calendar'&&i===2)||(id==='mic'&&(i===1||i===5)))selector='.screen,.voiceBody';
 if(id==='store'&&(i===1||i===4))selector='.branch-list';
 if(!selector)return;
 const el=stage.querySelector(selector);
 if(!el)return;
 const r=rect(stage,selector);
 const old=el.cloneNode(true);
 old.classList.add('depart');
 Object.assign(old.style,{left:px(r.left),top:px(r.top),width:px(r.width),height:px(r.height)});
 return old;
}
function transition(p,stage,old){
 if(old){
  stage.append(old);
  const dx=p.id==='store'&&p.step===4?16:-16;
  const a=move(old,[{opacity:1,transform:'none'},{opacity:0,transform:'translateX('+dx+'px)'}],225);
  if(a)a.onfinish=()=>old.remove();else old.remove();
 }
 const {step:i,id}=p;
 const enter=(selector,dx=0,dy=8,delay=0,duration=340)=>move(stage.querySelector(selector),[
  {opacity:0,transform:'translate('+dx+'px,'+dy+'px)'},{opacity:1,transform:'none'}],duration,delay);
 if(id==='calendar'&&i===2||id==='mic'&&(i===1||i===5)){
  enter('.screen,.voiceBody',18,0);
  if(id==='calendar')move(stage.querySelector('.datefield'),[{background:'#e6daf9'},{background:'white'}],650,240);
  else if(i===5){enter('.item',0,9,130);enter('.item+.item',0,9,260)}
 }else if(id==='mic'&&(i===2||i===3)){
  enter('.quote',0,6);enter('.mini .item:last-child',0,10,700);
 }else if(id==='enter'&&i===3){
  move(stage.querySelector('.cells'),[{transform:'translateY(28px)'},{transform:'none'}]);
 }else if(id==='store'){
  if(i===1||i===4)enter('.branch-list',i===1?16:-16,0,40);
  if(i===2){
   enter('.item',0,8);enter('.branch-foot strong',0,6,420);
   move(stage.querySelector('.branch.current'),[{background:'#e8defa'},{background:'white'}],520);
  }
  if(i===5){
   for(const selector of ['.branch-tabs','.branch-list','.branch-foot'])enter(selector,0,28,0,340);
  }
 }
}
function draw(p,keep=false){
 const {box,id,step,state}=p;
 const stage=box.querySelector('.stage'),track=box.querySelector('.track');
 box.dataset.state=state;
 box.classList.toggle('freeze',state==='paused');
 if(!keep){
  const prior=rect(stage,'.cell.active,.branch.current');
  const old=outgoing(stage,id,step);
  stage.innerHTML=frame(id,step);
  decorate(p,stage,prior,state!=='idle');
  transition(p,stage,old);
  track.style.setProperty('--ms',(timing[id][step]||0)+'ms');
  track.innerHTML=timing[id].map((_,n)=>{
   const cls=n<step?'lit':n===step&&state==='playing'?'now':'';
   return '<i class="'+cls+'"></i>';
  }).join('');
 }else{
  // CSS keyframes are paused by .freeze. Keep scripted transitions in sync too.
  for(const a of stage.getAnimations?.({subtree:true})||[]){
   if('animationName' in a)continue;
   if(state==='paused'&&a.playState==='running')a.pause();
   else if(state==='playing'&&a.playState==='paused')a.play();
  }
 }
 box.querySelector('.control b').textContent=labels[id][step];
 const b=box.querySelector('button');
 b.innerHTML=state==='done'?icon('again')+'重播':state==='playing'?icon('pause')+'暫停':icon('play')+(state==='paused'?'繼續':'播放');
 b.setAttribute('aria-label',b.textContent+topics.find(t=>t[0]===id)[1]+'示範');
}
function pause(p,auto){
 if(!p)return;
 clearTimeout(timer);active=null;
 p.remaining=Math.max(1,p.deadline-performance.now());
 p.state='paused';p.auto=auto;draw(p,true);
}
function play(p){
 if(active && active!==p)pause(active,false);
 const resume=p.state==='paused';
 if(p.state==='done')p.step=0;
 active=p;p.state='playing';
 draw(p,resume);
 const ms=p.remaining||timing[p.id][p.step];
 p.remaining=0;p.deadline=performance.now()+ms;
 timer=setTimeout(()=>{
   p.step++;
   if(p.step===labels[p.id].length-1){
     active=null;p.state='done';p.auto=false;draw(p);
     // Deliberately do not advance to another lesson.
   }else play(p);
 },ms);
}
// Use the top half of the reading area as the focus point, not mere visibility.
function focusPlayer(){
 const top=header.getBoundingClientRect().bottom,h=Math.min(screen.clientHeight-top,940);
 if(h<=0)return null;
 // On tall screens the final lesson cannot scroll any higher at the end.
 const bottom=Math.ceil(screen.scrollTop+screen.clientHeight)>=screen.scrollHeight-1;
 const center=bottom && screen.clientHeight>980 ? top+(screen.clientHeight-top)*.56 : top+h*.44;
 let best=null,distance=Infinity;
 for(const p of players){
   const box=p.box.getBoundingClientRect();
   const shown=Math.min(box.bottom,screen.clientHeight)-Math.max(box.top,top);
   const d=Math.abs((box.top+box.bottom)/2-center);
   const lastOnScreen=bottom && p===players.at(-1) && shown>=box.height-1;
   if(shown>=.66*Math.min(box.height,h) && (lastOnScreen || d<=Math.max(122,h*.24)) && d<distance){
     best=p;distance=d;
   }
 }
 return best;
}
function queue(){
 clearTimeout(settle);
 if(active || document.hidden || tips.hidden || reduce.matches)return;
 const candidate=focusPlayer();
 if(!candidate?.auto)return;
 settle=setTimeout(()=>{
   if(!active && !document.hidden && !tips.hidden && !reduce.matches &&
     candidate.auto && candidate===focusPlayer())play(candidate);
 },1200);
}
function update(){
 raf=0;
 if(tips.hidden)return;
 if(active){
  const box=active.box.getBoundingClientRect(),top=header.getBoundingClientRect().bottom;
  const visible=Math.min(screen.clientHeight,box.bottom)-Math.max(top,box.top);
  if(visible<Math.min(box.height,screen.clientHeight-top)*.58 ||
     (focusPlayer() && focusPlayer()!==active))pause(active,true);
 }
 queue();
}
function schedule(){if(!raf)raf=requestAnimationFrame(update)}

// Use native clicks for taps. Suppress synthetic clicks following a drag.
let press=null;
tips.addEventListener('pointerdown',e=>{
 press=e.target.closest('.stage')?{x:e.clientX,y:e.clientY,drag:false}:null;
});
tips.addEventListener('pointermove',e=>{
 if(press && Math.hypot(e.clientX-press.x,e.clientY-press.y)>10)press.drag=true;
});
tips.addEventListener('pointercancel',()=>{press=null});
tips.addEventListener('click',e=>{
 const b=e.target.closest('button,.stage');
 if(!b)return;
 const stage=b.matches('.stage');
 if(stage && (!press||press.drag))return;
 press=null;
 const action=stage?'play':b.dataset.action;
 if(action==='play'){
   const p=players.find(v=>v.box.contains(b));
   clearTimeout(settle);
   if(p===active)pause(p,false);else play(p);
 }
});
screen.addEventListener('scroll',schedule,{passive:true,signal});
function layout(){
 for(const p of players)decorate(p,p.box.querySelector('.stage'),null,false);
 schedule();
}
window.addEventListener('resize',layout,{signal});
document.addEventListener('visibilitychange',()=>{if(document.hidden)pause(active,true);else schedule()},{signal});
reduce.addEventListener('change',()=>{if(reduce.matches)pause(active,false);schedule()},{signal});
const link=$('link');
screen.style.visibility='hidden';
link.onload=link.onerror=()=>{screen.style.visibility='';back.focus({preventScroll:true});layout()};
document.body.append(host);
configure(options);
screen.showModal();
return {
 update:configure,
 close(){
  link.onload=link.onerror=null;
  controller.abort();
  clearTimeout(timer);
  clearTimeout(settle);
  cancelAnimationFrame(raf);
  screen.close();
  host.remove();
 }
};
}
