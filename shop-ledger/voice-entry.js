import {connectLive, voiceCommand, voiceCategory, suggestions, transcriptCommands} from './voice-live.js';

import {speechText} from './voice-traditional.js';

const shared = '共同支出';

// Simulate utterances using only available stores and categories.
function scenario(first, stores, categories) {
  const second = stores.find(name => name !== first && name !== shared);
  const expense = index=>categories.expense[index%categories.expense.length];
  const sales = categories.income[0];
  const lines = [];
  if (first !== shared && sales)
    lines.push({words:first+'收入八千', id:'sales1', item:sales, amount:8000});
  if (categories.expense.length) {
    lines.push({words:expense(0)+'一千', id:'rent', item:expense(0), amount:-1000},
      {words:expense(1)+'五百', id:'jelly', item:expense(1), note:'第二筆', amount:-500});
  }
  if (second) {
    lines.push({words:'接下來記'+second, switchTo:second});
    if (sales) lines.push({words:'賣了一萬二', id:'sales2', item:sales, amount:12000});
  }
  if (categories.expense.length) {
    lines.push({edit:'jelly', amount:-600},
      {words:'還有'+expense(2), id:'bags', item:expense(2)},
      {words:'三百元', answer:300});
    if (stores.includes(shared))
      lines.push({words:expense(3)+'六百，這筆算共同支出', id:'gas', item:expense(3), amount:-600, store:shared});
  }
  return lines;
}

export function openVoiceEntry({date, initial, stores, categories, unavailable=[], existing, incomplete, issue, apply, onClose}) {
  const host = document.createElement('div');
  const root = host.attachShadow({mode:'open'});
  root.innerHTML = `<link rel="stylesheet" href="voice-entry.css">
<dialog id="screen" aria-label="模擬語音記帳">
<main>
 <header>
  <button id="close">關閉</button>
  <h1>語音記帳</h1><span class="badge">模擬</span>
 </header>
 <section aria-label="本次草稿">

  <div id="live">
   <div class="context"><time>今天</time><span id="store" aria-live="polite"></span><span id="count"></span></div>
   <div class="status"><div id="wave" aria-hidden="true"></div><span id="state"></span></div>
   <p id="phrase"></p>
  </div>
  <div id="reviews" aria-live="polite"></div>
  <div id="focus" role="status" aria-atomic="true">
   <div id="shop"></div>
   <div id="name"></div>
   <div id="amount"></div>
   <div id="note"></div>
   <button id="manual" hidden>手動補金額</button>
  </div>
  <div id="history">
   <h2>記帳明細</h2>
   <div id="groups"></div>
  </div>
 </section>
 <footer>
  <p id="message" role="status" hidden></p>
  <div class="actions">
   <button id="toggle"><svg viewBox="0 0 24 24" fill="none"><path id="symbol" stroke-width="3.5"/></svg><span></span></button>
   <button id="next" aria-label="下一句" title="下一句"><svg viewBox="0 0 24 24"><path d="M5 5l11 7-11 7zM19 5v14"/></svg></button>
   <button id="finish"><svg viewBox="0 0 24 24"><path d="m4 12 5 5L20 6"/></svg><span>完成</span></button>
  </div>
 </footer>
</main>
<dialog class="editor" aria-labelledby="title">
 <form>
  <h2 id="title"></h2>
  <label id="location">歸屬<select id="target"></select></label>
  <label id="category">分類<select id="item"></select></label>
  <label>金額（元）<input id="value" type="text" inputmode="decimal" pattern="[0-9]{1,9}([.][0-9]{1,2})?" maxlength="12" required title="請輸入正數，最多兩位小數"></label>
  <div class="actions"><button type="button" id="cancel">取消</button><button id="apply">套用修改</button></div>
 </form>
</dialog>
</dialog>`;
  const $ = selector => root.querySelector(selector);
  const screen = $('#screen');
  const lines = issue ? [] : scenario(initial, stores, categories);
  const originalLength = lines.length;
  const extra = stores.includes(shared) && categories.expense.length ?
    [{words:'接下來記共同支出',switchTo:shared},
     {words:categories.expense[0]+'兩百元',id:'extra',item:categories.expense[0],amount:-200},
     {words:'回到'+initial,switchTo:initial}] : [];
  const drafts = new Map(existing.map(row => [row.id, {...row}]));
  const warning = incomplete ? '另有 '+incomplete+' 筆待填，保留在手動頁。' : '';
  $('time').textContent = date.replaceAll('-','/');
  document.body.append(host);
  screen.showModal();
  for (let i=0;i<13;i++) {
    const bar = document.createElement('i');
    bar.style.height = (6+22*Math.sin(i*.81)**2)+'px';
    bar.style.animationDelay = -i*.19+'s';
    $('#wave').append(bar);
  }

  let session, phase='idle', transcript='', turnStore, missing='', awaitingAmount='';
  const money = n => n.toLocaleString('en-US');
  const dialog = $('dialog.editor');
  let store, index, tick, playing, pending, editing, latest, order;
  function el(tag,text,style='') {
    const node = document.createElement(tag);
    node.textContent = text;
    node.className = style;
    return node;
  }
  function display(row) {
    return row.note && !row.source && row.note!==row.item ? row.item+'・'+row.note : row.item;
  }
  function tag(row) {
    return row.amount>0 ? el('span','收入','type income') : el('span','支出','type');
  }
  const reviews=[];
  function askCategory(line) {
    const block=el('div','','voice-review');
    const label=el('label',line.store+' · '+line.item+' $'+money(line.amount)+' 要記在哪一類？');
    const select=el('select','');
    const choices=[];
    function option(text,choice) {
      const opt=el('option',text);
      opt.value=String(choices.length);
      choices.push(choice);
      select.append(opt);
    }
    option('請選擇分類',null);
    const matches=suggestions(line.item,categories);
    const identical=(a,b)=>speechText(a).replace(/\s/g,'').toLowerCase()===speechText(b).replace(/\s/g,'').toLowerCase();
    for (const type of ['expense','income']) {
      if (type==='income' && line.store===shared) continue;
      const title=type==='income'?'收入':'支出';
      const sorted=[...matches.filter(m=>m.type===type).map(m=>m.name),...categories[type]];
      for(const name of new Set(sorted)) {
        const hint=matches.some(m=>m.name===name&&m.type===type)?'建議 · ':'';
        option(hint+title+' · '+name,{type,name});
      }
      if (!unavailable.some(n=>identical(n,line.item)) && !categories[type].some(n=>identical(n,line.item)) &&
          !categories.spoken?.some(c=>c.voiceAliases.some(n=>identical(n,line.item))))
        option('新增'+title+'分類「'+line.item+'」',{type,name:line.item,create:true});
    }
    const actions=el('div','','actions'), skip=el('button','略過'), accept=el('button','加入草稿');
    accept.disabled=true;
    select.onchange=()=>{
      const choice=choices[select.value];
      accept.disabled=!choice;
      accept.textContent=choice?.create?'確認新增並加入草稿':'加入草稿';
    };
    function remove(){
      block.remove();
      reviews.splice(reviews.indexOf(line),1);
      controls();
    }
    skip.onclick=remove;
    accept.onclick=()=>{
      const choice=choices[select.value];
      if(!choice)return;
      if(choice.create&&!categories[choice.type].includes(choice.name))categories[choice.type].push(choice.name);
      remove();
      commit({id:crypto.randomUUID(),store:line.store,item:choice.name,
        amount:choice.type==='income'?line.amount:-line.amount,note:''});
    };
    label.append(select);
    actions.append(skip,accept);
    block.append(label,actions);
    reviews.push(line);
    $('#reviews').append(block);
    controls();
    block.scrollIntoView({block:'nearest'});
  }
  function controls() {
    if (issue) {
      $('main').classList.toggle('paused',!playing);
      $('#count').textContent = drafts.size+' 筆';
      $('#state').textContent = {idle:'尚未收音',connecting:'準備麥克風',buffering:playing?'聆聽中':'已暫停',ready:playing?'聆聽中':'已暫停',error:'已停止'}[phase];
      $('#toggle').hidden = phase==='error';
      $('#toggle').disabled = phase==='connecting';
      $('#toggle span').textContent = (phase==='ready'||phase==='buffering')?(playing?'暫停':'繼續'):'開始';
      $('#symbol').setAttribute('d',playing?'M8 5v14M16 5v14':'M7 4l12 8-12 8Z');
      $('#next').hidden = true;
      $('#finish').disabled = !!reviews.length || !drafts.size;
      return;
    }
    const ended = index===lines.length;
    if (ended) playing = false;
    const canContinue = ended && index===originalLength && extra.length>0;
    $('main').classList.toggle('paused',!playing);
    $('#count').textContent = drafts.size+' 筆';
    $('#state').textContent = ended?'模擬結束':!playing?'已暫停':pending?'等待回答':'模擬聆聽中';
    $('#toggle').hidden = ended && !canContinue;
    $('#toggle span').textContent = canContinue?'繼續說':playing?'暫停':'繼續';
    $('#symbol').setAttribute('d',playing?'M8 5v14M16 5v14':'M7 4l12 8-12 8Z');
    $('#next').hidden = ended;
    $('#finish').disabled = !!pending || !drafts.size;
    $('#manual').hidden = !pending;
  }
  function renderRows() {
    controls();
    const groups = $('#groups');
    groups.replaceChildren();
    $('#history').hidden = !drafts.size;
    for (const row of [...drafts.values()].sort((a,b)=>b.order-a.order)) {
      const line = el('button','','row');
      line.append(el('small',row.store),display(row),el('strong',(row.amount>0?'+':'')+money(row.amount)));
      line.disabled = !!pending;
      line.onclick = ()=>edit(row);
      groups.append(line);
    }
  }
  function card(shop,name,amount,note) {
    $('#shop').textContent = shop;
    $('#name').replaceChildren(...name);
    $('#amount').classList.toggle('long',Math.abs(amount)>=1000000);
    $('#amount').replaceChildren();
    if (amount!=null) $('#amount').append(el('small','$'),money(Math.abs(amount)));
    $('#note').replaceChildren(...note);
    $('#focus').classList.add('changed');
  }
  function showLatest() {
    if (!latest) return;
    const other = latest.store!==store;
    card(other?latest.store:'',[tag(latest),display(latest)],latest.amount,
      [other?'僅此筆 · 下一筆仍記在'+store:'✓ 已加入草稿']);
  }
  function commit(line) {
    latest = null;
    if (line.switchTo) {
      store = line.switchTo;
      $('#store').textContent = store;
      $('#store').classList.add('switch');
      card('', ['已切換門市'],null,['接下來的收支會記在'+store]);
    } else if (line.edit) {
      latest = drafts.get(line.edit);
      const old = latest.amount;
      latest.amount = line.amount;
      latest.order = ++order;
      card('修改'+latest.store+'的記錄',[tag(latest),display(latest)],latest.amount,
        [el('del','$'+money(Math.abs(old))),'已修改 · 下一筆仍記在'+store]);
    } else if (line.id && line.amount==null) {
      pending = {...line,store};
      card('待補金額',[tag(pending),display(pending)],null,[pending.item+'花了多少錢？']);
    } else {
      const data = line.answer ? {...pending,amount:-line.answer} : line;
      pending = null;
      latest = {...data,store:data.store||store,order:++order};
      drafts.set(data.id,latest);
      showLatest();
    }
    if (!issue) {
      index++;
      tick = pending ? -25 : line.edit || line.store ? -15 : -8;
    }
    renderRows();
  }
  function advance(skip=false) {
    if (!skip && tick<0) { tick++; return; }
    if (index===lines.length) return;
    const line = lines[index];
    if (line.edit) {
      const target = drafts.get(line.edit);
      line.words = target.store+'的'+(target.note||target.item)+'改成六百';
    }
    $('#focus').classList.remove('changed');
    $('#store').classList.remove('switch');
    tick = skip ? line.words.length+2 : tick+1;
    $('#phrase').textContent = line.words.slice(0,tick);
    if (tick===line.words.length+2) commit(line);
  }
  function start() {
    store = initial;
    $('#store').textContent = store;
    playing = !existing.length && !incomplete;
    latest = pending = null;
    index = tick = 0;
    order = existing.length;
    if (issue) {
      playing=false;
      screen.setAttribute('aria-label','語音記帳');
      $('.badge').textContent='Live';
      $('#phrase').textContent='按開始後使用麥克風';
      card('', ['Gemini 語音記帳'],null,['將傳送語音、日期、門市、分類、語音別名與本次草稿至 Google，並使用一次語音額度。']);
      $('#message').hidden=!warning;
      $('#message').textContent=warning;
      renderRows();
      return;
    }
    card('', ['模擬語音'],null,[warning || '按完成帶回草稿，關閉則不套用']);
    renderRows();
    if (playing) advance();
    else $('#phrase').textContent = '按繼續新增模擬記錄';
  }
  // Each spoken item can arrive through either transcription or a tool call first.
  // Pair occurrences within this turn only, never by amount across turns.
  let settle, parsed=[], tools=[];
  function sameLine(a,b) {
    if (a.switchTo || b.switchTo) return a.switchTo===b.switchTo;
    if (a.edit || b.edit) return a.edit===b.edit;
    return a.store===b.store && a.item===b.item && Math.sign(a.amount)===Math.sign(b.amount);
  }
  function readSpeech(final=false) {
    clearTimeout(settle);
    if (!transcript || dialog.open || !screen.open) return;
    const phrase=transcript.trim().replace(/[，。,.！!]+$/,'');
    const answer=/^[\d零一二兩三四五六七八九十百千萬]/.test(phrase) && awaitingAmount;
    const commands=transcriptCommands((answer||'')+phrase,{stores,categories,store:turnStore,drafts,review:true});
    const unpaired=tools.filter(t=>!t.paired);
    for (const [i,line] of commands.entries()) {
      if (line.review) {
        if (final) {
          const index=unpaired.findIndex(t=>t.store===line.store && Math.abs(t.amount)===line.amount);
          if(index<0) askCategory(line);
          else unpaired.splice(index,1);
        }
        continue;
      }
      const prior=parsed[i];
      if (prior) {
        // A later fragment may finish a number, e.g. "2" followed by "000".
        const row=drafts.get(prior.edit||prior.id);
        if (sameLine(prior,line) && row && !row.changed && row.amount===prior.amount && prior.amount!==line.amount) {
          prior.amount=line.amount;
          commit({edit:row.id,amount:line.amount});
        }
        continue;
      }
      const fromTool=tools.find(t=>!t.paired && sameLine(t,line) && t.amount===line.amount);
      if (fromTool) {
        fromTool.paired=true;
        parsed[i]=fromTool;
      } else {
        commit(line);
        parsed[i]=line;
      }
    }
    if (!final) return;
    const category=voiceCategory(phrase,categories);
    awaitingAmount='';
    if (!commands.length && !tools.length && !parsed.length) {
      if (categories.expense.includes(category) || categories.income.includes(category)) {
        awaitingAmount=category;
        missing='amount';
      }
      const questions={amount:awaitingAmount?awaitingAmount+'的金額是多少？':'請再說一次分類與金額。',category:'請說出收支分類與金額。',
        store:'要記在哪間門市？',entry:'請說明要修改哪一筆及新金額。'};
      const hint=Object.hasOwn(questions,missing)?questions[missing]:'請再說一次分類和金額。';
      $('#message').textContent='未加入草稿。'+hint;
      $('#message').hidden=false;
    }
  }
  function endSpeech() {
    readSpeech(true);
    transcript=missing='';
    parsed=[];
    tools=[];
  }
  function startLive() {
    phase='connecting';
    controls();
    $('#phrase').textContent='正在開啟麥克風';
    session=connectLive({
      issue,
      context:{date,store,stores,categories,drafts:[...drafts.values()].map(({id,store,item,amount})=>({id,store,item,amount}))},
      onListening(){
        phase='buffering';
        playing=true;
        $('#phrase').textContent='可以開始說了';
        card('', ['正在聆聽'],null,['連線中，語音暫存在本機']);
        controls();
      },
      onReady(){
        phase='ready';
        $('#phrase').textContent=playing?'請說出收支項目與金額':'已暫停';
        card('', [playing?'正在聆聽':'已暫停'],null,['按完成帶回草稿，關閉則不套用']);
        controls();
      },
      onText(content){
        if (content.inputTranscription?.text) {
          if (!transcript) turnStore=store;
          transcript=speechText(transcript+content.inputTranscription.text);
          $('#phrase').textContent=transcript.slice(-64);
          $('#message').hidden=true;
          clearTimeout(settle);
          if (/[。!]\s*$/.test(transcript)) readSpeech();
          else settle=setTimeout(readSpeech,400);
        }
        if (content.turnComplete || content.interrupted) endSpeech();
      },
      onError(reason){
        endSpeech();
        phase='error';
        playing=false;
        $('#phrase').textContent=reason;
        controls();
      },
      onCommand(args){
        if (args.operation==='clarify') { missing=args.missing; return {ok:true}; }
        const line=voiceCommand(args,{stores,categories,store,drafts});
        if (!line || dialog.open || !screen.open) return {ok:false,error:'未套用，請詢問使用者確認資料'};
        if (transcript) readSpeech();
        const local=parsed.find(t=>t && !t.paired && sameLine(t,line) && t.amount===line.amount);
        if (local) {
          local.paired=true;
          return {ok:true,store,id:local.id||local.edit};
        }
        if (line.edit && transcript && !/改|修正|更正|調整|變成|換成/.test(transcript))
          return {ok:false,error:'修改金額需要明確的修改指示'};
        if (line.id && parsed.some(t=>t?.id && t.store===line.store && Math.abs(t.amount)===Math.abs(line.amount) && t.item!==line.item))
          return {ok:false,error:'本機已依帳本名稱或語音別名辨識，請勿重複新增'};
        commit(line);
        tools.push(line);
        awaitingAmount='';
        $('#message').hidden=true;
        return {ok:true,store,id:latest?.id};
      }
    });
  }
  function edit(row) {
    if (issue && playing) {
      session.pause(true);
      playing=false;
      controls();
    }
    editing = row;
    $('#title').textContent = pending?pending.item+'花了多少錢？':'修改'+(row.amount>0?'收入':'支出');
    $('#location').hidden = $('#category').hidden = !!pending;
    $('#target').replaceChildren(...stores.filter(s=>s!==shared || row.amount<0).map(s=>el('option',s)));
    $('#target').value = row.store;
    const choices = [...new Set([row.item,...(row.amount>0?categories.income:categories.expense)])];
    $('#item').replaceChildren(...choices.map(c=>el('option',c)));
    $('#item').value = row.item;
    $('#value').setCustomValidity('');
    $('#value').value = pending?'':Math.abs(row.amount);
    $('#apply').textContent = pending?'補上金額':'套用修改';
    dialog.showModal();
    $('#value').focus();
    $('#value').select();
  }
  $('#value').oninput = ()=>$('#value').setCustomValidity('');
  $('#cancel').onclick = ()=>dialog.close();
  $('form').onsubmit = event=>{
    event.preventDefault();
    const amount = Number($('#value').value);
    if (!(amount>0 && amount<=999999999)) {
      $('#value').setCustomValidity('請輸入 0.01 至 999999999');
      $('#value').reportValidity();
      return;
    }
    dialog.close();
    if (pending) {
      $('#phrase').textContent = '手動補入 '+money(amount)+' 元';
      commit({answer:amount});
      return;
    }
    editing.changed = true;
    editing.store = $('#target').value;
    editing.item = $('#item').value;
    editing.amount = Math.sign(editing.amount)*amount;
    editing.order = ++order;
    latest = editing;
    showLatest();
    renderRows();
  };
  $('#toggle').onclick = ()=>{
    if (issue) {
      if (phase==='idle') return startLive();
      playing=!playing;
      session.pause(!playing);
      controls();
      return;
    }
    if (index===lines.length) {
      lines.push(...extra);
      tick = 0;
    }
    playing = !playing;
    controls();
  };
  $('#finish').onclick = ()=>{
    if (issue) endSpeech();
    if (reviews.length) return;
    playing = false;
    controls();
    if (apply([...drafts.values()],store)) close();
    else {
      $('#message').hidden = false;
      $('#message').textContent = '帳本或日期已變更，請關閉後再試。';
    }
  };
  $('#next').onclick = ()=>advance(true);
  $('#manual').onclick = ()=>edit(pending);
  $('#close').onclick = ()=>close();
  const timer = issue ? null : setInterval(()=>{
    if (playing && !dialog.open && !document.hidden) advance();
  },200);
  const close = ()=>{session?.stop();dialog.close();screen.close()};
  const background = ()=>{
    if (document.hidden && issue && playing) $('#toggle').click();
    if (document.hidden && phase==='connecting') close();
  };
  document.addEventListener('visibilitychange',background);
  window.addEventListener('pagehide',close);
  window.addEventListener('hashchange',close);
  screen.onclose = ()=>{
    session?.stop();
    document.removeEventListener('visibilitychange',background);
    window.removeEventListener('pagehide',close);
    clearInterval(timer);
    clearTimeout(settle);
    window.removeEventListener('hashchange',close);
    host.remove();
    onClose();
  };
  start();
  return close;
}
