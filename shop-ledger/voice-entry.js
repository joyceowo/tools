import {connectLive, voiceCommand, voiceCategory, transcriptCommands} from './voice-live.js';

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

export function openVoiceEntry({date, initial, stores, categories, existing, incomplete, issue, apply, onClose}) {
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
<dialog id="leave" aria-labelledby="leave-title">
 <h2 id="leave-title">要捨棄這次的記帳變更嗎？</h2>
 <button id="stay" autofocus>繼續記帳</button>
 <button id="discard">捨棄記錄</button>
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
    if(row.review)return row.item||'未分類';
    return row.note && !row.source && row.note!==row.item ? row.item+'・'+row.note : row.item;
  }
  function tag(row) {
    if(row.review)return el('span',row.review.newCategory?'待確認・新分類':'待確認','review-flag');
    return row.amount>0 ? el('span','收入','type income') : el('span','支出','type');
  }
  const proposals=[];
  // This timer changes the label only. Audio and parsing continue independently.
  let statusTimer, recognizing=false;
  function waitForResult(){
    if(statusTimer || recognizing)return;
    statusTimer=setTimeout(()=>{
      statusTimer=null;
      recognizing=true;
      controls();
    },500);
  }
  function resultReady(){
    clearTimeout(statusTimer);
    statusTimer=null;
    if(recognizing){
      recognizing=false;
      controls();
    }
  }
  function controls() {
    if (issue) {
      $('main').classList.toggle('paused',!playing);
      $('#count').textContent = drafts.size+' 筆';
      $('#state').textContent = {idle:'尚未收音',connecting:'準備麥克風',buffering:playing?'聆聽中':'已暫停',ready:playing?(recognizing?'辨識中…':'聆聽中'):'已暫停',error:'已停止'}[phase];
      $('#toggle').hidden = phase==='error';
      $('#toggle').disabled = phase==='connecting';
      $('#toggle span').textContent = (phase==='ready'||phase==='buffering')?(playing?'暫停':'繼續'):'開始';
      $('#symbol').setAttribute('d',playing?'M8 5v14M16 5v14':'M7 4l12 8-12 8Z');
      $('#next').hidden = true;
      $('#finish').disabled = !drafts.size && !transcript;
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
      const neutral=row.review?.level==='low';
      line.append(el('small',row.store),display(row));
      if(row.review) line.append(tag(row));
      line.append(el('strong',neutral?money(Math.abs(row.amount)):(row.amount>0?'+':'')+money(row.amount)));
      line.disabled = !!pending || !!row.review;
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
      [latest.review?.newCategory?'完成後選擇收支，儲存時再確認新增分類':latest.review?'已留在草稿，完成後到「記一筆」核對':other?'僅此筆 · 下一筆仍記在'+store:'✓ 已加入草稿']);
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
    let unfinished;
    const commands=transcriptCommands((answer||'')+phrase,{
      stores,categories,store:turnStore,drafts,review:true,proposals,
      onMissingAmount:(target,item)=>{unfinished={target,item};}
    });
    if(commands.length)resultReady();
    for (const [i,line] of commands.entries()) {
      const prior=parsed[i];
      // A bare store can turn into the first entry when the next packet arrives.
      if (prior && !(prior.switchTo && !line.switchTo)) {
        // A later fragment may finish a number, e.g. "2" followed by "000".
        const row=drafts.get(prior.edit||prior.id);
        if(prior.review && row && !row.changed && !prior.paired){
          Object.assign(prior,{item:line.item,amount:line.amount,review:line.review});
          Object.assign(row,{item:line.item,amount:line.amount,review:line.review});
          if(latest===row)showLatest();
          renderRows();
        } else if (sameLine(prior,line) && row && !row.changed && row.amount===prior.amount && prior.amount!==line.amount) {
          prior.amount=line.amount;
          commit({edit:row.id,amount:line.amount});
        }
        continue;
      }
      const fromTool=tools.find(t=>!t.paired && ((sameLine(t,line) && t.amount===line.amount) ||
        (line.review && t.id && t.store===line.store && Math.abs(t.amount)===Math.abs(line.amount) &&
          !commands.some(other=>other!==line && !other.review && sameLine(other,t) && other.amount===t.amount))));
      if (fromTool && line.review) {
        fromTool.review={level:'medium',raw:line.review.raw};
        const row=drafts.get(fromTool.id);
        if(row){row.review=fromTool.review; if(latest===row)showLatest();renderRows();}
      }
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
    if(unfinished && !tools.some(t=>t.store===unfinished.target && t.item===unfinished.item && !t.paired)){
      awaitingAmount=unfinished.target+unfinished.item;
      $('#message').textContent=unfinished.target+'的'+unfinished.item+'金額是多少？';
      $('#message').hidden=false;
      return;
    }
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
    resultReady();
    readSpeech(true);
    transcript=missing='';
    parsed=[];
    tools=[];
    proposals.length=0;
    controls();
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
          waitForResult();
          transcript=speechText(transcript+content.inputTranscription.text);
          controls();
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
        if (args.operation==='clarify') {
          missing=args.missing;
          if(missing==='category' && args.itemName)proposals.push(args);
          return {ok:true};
        }
        const line=voiceCommand(args,{stores,categories,store,drafts});
        if (!line || dialog.open || !screen.open) return {ok:false,error:'未套用，請詢問使用者確認資料'};
        resultReady();
        if (transcript) readSpeech();
        // An add without a store can refer to an earlier store in this turn.
        // Pair in speech order, without moving a draft to the last active store.
        const local=parsed.find(t=>t && !t.paired && t.amount===line.amount &&
          (sameLine(t,line) || (line.id && !args.store && t.id && t.item===line.item)));
        const uncertain=!local && line.id && parsed.find(t=>t?.review && !t.paired && t.store===line.store &&
          Math.abs(t.amount)===Math.abs(line.amount));
        if(uncertain){
          const row=drafts.get(uncertain.id);
          uncertain.paired=true;
          Object.assign(row,{item:line.item,amount:line.amount,review:{level:'medium',raw:uncertain.review.raw}});
          if(latest===row)showLatest();
          renderRows();
          return {ok:true,store,id:row.id};
        }
        if (local) {
          if(line.review && local.id){
            const row=drafts.get(local.id);
            row.review={level:'medium',raw:transcript||line.item};
            if(latest===row)showLatest();
            renderRows();
          }
          local.paired=true;
          return {ok:true,store:local.store||store,id:local.id||local.edit};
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
    if (!drafts.size) {controls();return;}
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
  const leave=$('#leave');
  let resumeOnStay=false;
  function requestClose(){
    if(leave.open || dialog.open)return;
    const added=drafts.size-existing.length;
    const edited=existing.some(original=>{
      const current=drafts.get(original.id);
      return !current || ['store','item','amount','note'].some(key=>current[key]!==original[key]);
    });
    if(!added && !edited && !pending && !statusTimer && !recognizing)return close();
    $('#leave-title').textContent=added>0 && !edited && !pending && !statusTimer && !recognizing
      ? '要捨棄這次新增的 '+added+' 筆記錄嗎？' : '要捨棄這次的記帳變更嗎？';
    resumeOnStay=playing;
    if(playing){
      playing=false;
      session?.pause(true);
      controls();
    }
    leave.showModal();
  }
  function stay(){
    leave.close();
    if(resumeOnStay && !document.hidden && phase!=='error'){
      playing=true;
      session?.pause(false);
      controls();
    }
    resumeOnStay=false;
  }
  $('#close').onclick=requestClose;
  screen.oncancel=event=>{event.preventDefault();requestClose();};
  leave.oncancel=event=>{event.preventDefault();event.stopPropagation();stay();};
  $('#stay').onclick=stay;
  $('#discard').onclick=()=>close();
  const timer = issue ? null : setInterval(()=>{
    if (playing && !dialog.open && !document.hidden) advance();
  },200);
  const close = ()=>{clearTimeout(statusTimer);session?.stop();leave.close();dialog.close();screen.close()};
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
    clearTimeout(statusTimer);
    clearTimeout(settle);
    window.removeEventListener('hashchange',close);
    host.remove();
    onClose();
  };
  start();
  return close;
}
