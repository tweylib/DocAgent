'use strict';
const el = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let exhibits=[], selected=null, chatExhibitId=null, conversation=[], chatBusy=false, memoryBusy=false, loadSequence=0;
let periodStart=2006, periodEnd=2046;
let timelineContexts={}, nativeExhibitCount=0;
if(matchMedia('(max-width: 780px)').matches)el('period-options').open=false;

function message(id,text){el(id).textContent=text||'';el(id).classList.toggle('hidden',!text);}
async function request(path, options={}){
  const response=await fetch(path,options);
  let data;try{data=await response.json();}catch(_){throw new Error('Réponse du serveur illisible. Réessayez.');}
  if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'Le contenu est invalide. Vérifiez les champs et la longueur du texte.');
  return data;
}
const post=(path,body)=>request(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
function sourcesHTML(sources){
  return sources.map(s=>'<blockquote class="citation"><small>'+esc(s.kind==='fiction'?'FUTUR IMAGINÉ':s.kind==='web'?'SOURCE WEB À EXAMINER':'ARCHIVE HISTORIQUE')+' · '+esc(s.title)+(s.year?' · '+esc(s.date_label||s.year):'')+'</small>'+(s.provenance?'<p class="source-provenance">'+esc(s.provenance)+'</p>':'')+esc(s.quote)+(s.urls||[]).filter(u=>/^https?:\/\//.test(u)).map(u=>'<a href="'+esc(u)+'" target="_blank" rel="noopener noreferrer">'+esc(u)+'</a>').join('')+'</blockquote>').join('');
}


function updateMuseumEra(year){
  const root=el('museum-tour');
  root.dataset.era=year<=2019?'traditional':year<=2032?'transition':'future';
  root.style.setProperty('--future-hatch-opacity',String(Math.max(0,Math.min(1,(year-2026)/20))));
  el('era-label').textContent=year<=2019?'Archives du passé':year<=2032?'Passage vers les futurs imaginés':'Futur imaginé';
  el('era-context').textContent='Année de visite · '+year;

}
function setTheme(theme,persist=false){
  document.documentElement.dataset.theme=theme;
  el('theme-toggle').textContent=theme==='dark'?'Mode clair':'Mode sombre';
  el('theme-toggle').setAttribute('aria-label',theme==='dark'?'Activer le mode clair':'Activer le mode sombre');
  if(persist)try{localStorage.setItem('open-space-theme',theme);}catch(_){}
}
el('theme-toggle').addEventListener('click',()=>setTheme(document.documentElement.dataset.theme==='dark'?'light':'dark',true));
try{setTheme(localStorage.getItem('open-space-theme')||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'));}catch(_){setTheme('light');}
function updatePeriodControls(){
  updateMuseumEra(periodEnd);
  el('year').min=periodStart; el('year').value=periodEnd;
  el('year-value').textContent=periodEnd;
  el('period-start').value=periodStart; el('period-end').value=periodEnd;
  el('period-caption').textContent=periodStart+'–'+periodEnd;
  el('range-start').textContent=periodStart;
  el('anchor-2026').classList.toggle('hidden',periodStart>2026);
  el('anchor-2026').style.left=((2026-periodStart)/(2046-periodStart||1)*100)+'%';
  el('range-middle').textContent=Math.round((periodStart+2046)/2);
  el('period-status').textContent='Période explorée : '+periodStart+'–'+periodEnd+' · bornes incluses';
}
function updateBusyControls(){
  for(const id of ['year','period-start','period-end','apply-period','chat-route','restore','chat-send'])
    el(id).disabled=chatBusy||memoryBusy;
}
function updateChatContext(){
  const current=exhibits.find(e=>e.id===chatExhibitId);
  const context=selected?.id===chatExhibitId?selected.timeline_context:null;
  el('chat-context').textContent=(current?'Pièce suivie : '+current.title+(context?' · '+context.year+' / horizon '+context.source_date:''):'Toute la collection')+' · '+periodStart+'–'+periodEnd;
  el('clear-chat-context').classList.toggle('hidden',!current);
}
function resetConversation(text='« Bienvenue, voyageur. Posez votre question : je chercherai dans la période choisie. »'){
  conversation=[];
  el('messages').innerHTML='<p class="chat-welcome">'+esc(text)+'</p>';
  el('agent-trace').textContent='Archiviste → Conservateur → Vérification des citations';
  message('chat-error','');updateChatContext();
}
async function applyPeriod(start,end){
  if(chatBusy||memoryBusy)return;
  if(!Number.isInteger(start)||!Number.isInteger(end)||start<2006||end>2046||start>end){
    message('period-error','Choisissez un début et une fin entre 2006 et 2046, avec début ≤ fin.');
    return;
  }
  message('period-error','');
  periodStart=start;periodEnd=end;updatePeriodControls();
  const context=exhibits.find(e=>e.id===chatExhibitId);
  if(context&&((selected?.id===context.id&&selected.timeline_context)?(selected.timeline_context.year<start||selected.timeline_context.year>end):((context.year_end||context.year)<start||context.year>end)))chatExhibitId=null;
  if(selected&&(selected.timeline_context?(selected.timeline_context.year<start||selected.timeline_context.year>end):((selected.year_end||selected.year)<start||selected.year>end))){
    selected=null;el('visit').classList.add('hidden');el('memory-section').classList.add('hidden');
  }
  resetConversation('La période a changé. Une nouvelle conversation commence pour éviter de mélanger les époques.');
  await loadExhibits();
}
el('period-form').addEventListener('submit',event=>{
  event.preventDefault();applyPeriod(Number(el('period-start').value),Number(el('period-end').value));
});
el('clear-chat-context').addEventListener('click',()=>{if(chatBusy||memoryBusy)return;chatExhibitId=null;resetConversation();});


const archiveCylinder=new ArchiveCylinder(el('archive-cylinder'),renderYearExhibits);
function renderExhibits(){
  archiveCylinder.setEntries(exhibits,periodStart,periodEnd,selected?.timeline_context?.year??selected?.year,timelineContexts);
}
function renderYearExhibits(year,records){
  const inferred=records.some(e=>e.timeline_context);
  el('archive-selected-year').textContent=(inferred?'Autour de ':'Les archives de ')+year;
  el('archive-year-count').textContent=inferred?records.length+' piste'+(records.length===1?'':'s')+' prospectives · horizons voisins':records.length+' archive'+(records.length===1?'':'s')+' pour cette année · '+nativeExhibitCount+' dans votre période';
  message('archive-context-notice',inferred?'Pistes imaginées pour cette année à partir d’un horizon voisin. Les dates des sources ne changent pas.':'');
  el('archive-year-empty').classList.toggle('hidden',Boolean(records.length));
  el('exhibits').innerHTML=records.map(e=>{
    const context=e.timeline_context,summary=context?.summary||e.summary;
    const chosen=selected?.id===e.id&&(selected.timeline_context?.year??null)===(context?.year??null);
    return '<button class="exhibit'+(chosen?' selected':'')+'" data-id="'+e.id+'"'+(context?' data-context-year="'+context.year+'"':'')+' data-domain="'+e.domain+'" data-kind="'+e.kind+'"><span class="exhibit-art"><span class="exhibit-symbol" aria-hidden="true"></span><span class="exhibit-date">'+esc(context?.year||e.date_label||e.year)+'</span></span><span class="exhibit-info"><small>'+esc(e.theme.toUpperCase()+(context?' · '+context.label.toUpperCase():''))+'</small><h3>'+esc(e.title)+'</h3><p>'+esc(summary.length>160?summary.slice(0,160)+'…':summary)+'</p><span class="exhibit-bottom"><span>'+esc(context?'HORIZON SOURCE : '+context.source_date:e.kind==='fiction'?'FUTUR IMAGINÉ':'ARCHIVE HISTORIQUE')+'</span><b aria-hidden="true">↗</b></span></span></button>';
  }).join('');
}

async function loadExhibits(){
  const sequence=++loadSequence, year=periodEnd;
  el('year-value').textContent=year;
  try{
    const data=await request('/api/museum/exhibits?year='+year+'&start_year='+periodStart);
    if(sequence!==loadSequence)return;
    nativeExhibitCount=data.entries.length;timelineContexts=data.year_contexts||{};
    exhibits=[...data.entries,...(data.context_entries||[])].sort((a,b)=>a.year-b.year||a.domain.localeCompare(b.domain));
    el('archive-notice').textContent=data.notice;
    renderExhibits();
    el('empty-era').classList.toggle('hidden',Boolean(exhibits.length));
    if(selected&&!exhibits.some(e=>e.id===selected.id)){selected=null;el('visit').classList.add('hidden');el('memory-section').classList.add('hidden');conversation=[];}
    if(chatExhibitId&&!exhibits.some(e=>e.id===chatExhibitId))chatExhibitId=null;
    updateChatContext();
  }catch(error){message('global-error',error.message);}
}
el('year').addEventListener('input',()=>{el('year-value').textContent=el('year').value;el('period-end').value=el('year').value;updateMuseumEra(Number(el('year').value));});
el('year').addEventListener('change',()=>applyPeriod(periodStart,Number(el('year').value)));
el('exhibits').addEventListener('click',async event=>{
  const button=event.target.closest('[data-id]');if(!button||chatBusy||memoryBusy)return;
  try{
    selected=await request('/api/museum/exhibits/'+button.dataset.id+(button.dataset.contextYear?'?context_year='+button.dataset.contextYear:''));
    const context=selected.timeline_context;
    chatExhibitId=selected.id;
    resetConversation('« Cette pièce vous intrigue ? Posez-moi une question, je consulterai les archives. »');
    el('visit').dataset.domain=selected.domain;el('exhibit-title').textContent=selected.title;el('exhibit-year').textContent=context?.year||selected.date_label||selected.year;
    el('exhibit-theme').textContent=selected.theme;el('exhibit-summary').textContent=context?.summary||selected.summary;
    el('exhibit-kind').textContent=context?context.label.toUpperCase():selected.kind==='fiction'?'FUTUR IMAGINÉ':'ARCHIVE HISTORIQUE';
    el('exhibit-quiz').classList.toggle('hidden',!selected.question);
    el('exhibit-provenance').textContent=selected.provenance?'Document : '+selected.provenance+' · '+(selected.kind==='history'?'repère éditorial à vérifier':'projection possible, horizon indicatif'):'';
    if(context)el('exhibit-provenance').textContent+=' · Horizon original : '+context.source_date+'. '+context.notice;
    message('editorial-note',selected.editorial_note);
    el('quiz-question').textContent=selected.question||'';
    el('quiz-choices').innerHTML=selected.choices.map(c=>'<button class="choice" data-choice="'+c.id+'"><span>'+esc(c.id)+'</span>'+esc(c.text)+'</button>').join('');
    el('quiz-hint').textContent=selected.hint;el('quiz-hint').classList.add('hidden');
    message('quiz-result','');el('archive-text').textContent=selected.archive.text;
    document.querySelector('.archive-details').open=!selected.question;
    el('agent-trace').textContent='Archiviste → Conservateur → Vérification des citations';
    message('chat-error','');message('memory-error','');el('memory').value='';el('perspective').value='museum';updatePerspective();
    el('visit').classList.remove('hidden');el('memory-section').classList.remove('hidden');
    document.querySelectorAll('.exhibit').forEach(e=>e.classList.toggle('selected',e.dataset.id===selected.id&&(e.dataset.contextYear||'')===String(context?.year||'')));
    el('visit').scrollIntoView({behavior:'smooth'});
  }catch(error){message('global-error',error.message);}
});
el('hint-button').addEventListener('click',()=>el('quiz-hint').classList.toggle('hidden'));
el('quiz-choices').addEventListener('click',async event=>{
  const button=event.target.closest('[data-choice]');if(!button||!selected)return;
  document.querySelectorAll('.choice').forEach(b=>b.disabled=true);
  try{
    const result=await post('/api/museum/exhibits/'+selected.id+'/answer',{choice_id:button.dataset.choice});
    document.querySelectorAll('.choice').forEach(b=>{b.classList.toggle('correct',b.dataset.choice===result.answer);b.classList.toggle('incorrect',b===button&&!result.correct);});
    el('quiz-result').innerHTML='<strong>'+esc(result.correct?'Bien vu, voyageur !':'Un souvenir à reconstruire…')+'</strong><br>'+esc(result.explanation)+'<details><summary>Voir le passage de cette archive</summary>'+sourcesHTML([result.citation])+'</details>';
    el('quiz-result').classList.remove('hidden');
  }catch(error){message('quiz-result',error.message);document.querySelectorAll('.choice').forEach(b=>b.disabled=false);}
});
el('chat-route').addEventListener('change',()=>{
  resetConversation('Une nouvelle piste s’ouvre. Quelle est votre question ?');
  el('route-help').textContent=el('chat-route').value==='web'?'Sources publiées dans votre période, au plus tard en 2026. Le web ne vérifie pas les événements fictifs du futur.':'Le guide consulte les repères historiques et les futurs possibles du document Open Space.';
});
function addMessage(role,content,reply=null){
  const item=document.createElement('article');item.className='message '+role;
  item.innerHTML='<div class="message-label">'+(role==='user'?'VOUS, VOYAGEUR':'LE CONSERVATEUR')+'</div>'+
    (reply?'<div class="answer-pair"><section class="standard-answer"><h4>Français clair</h4><div class="message-content">'+esc(content)+'</div></section><section class="future-answer"><h4>Parler 2046 <span>mutation maximale · fiction</span></h4><div class="message-content future-content">'+esc(reply.future_content||'Version 2046 non générée. Le français clair reste disponible.')+'</div>'+
      (reply.future_glossary?.length?'<dl class="future-glossary">'+reply.future_glossary.map(t=>'<dt>'+esc(t.term)+(t.origin?' <small>'+esc(t.origin)+'</small>':'')+'</dt><dd>'+esc(t.meaning)+'</dd>').join('')+'</dl>':'')+
      '<p class="language-notice">'+esc(reply.future_notice||'Variante fictive du français, sans prédiction linguistique.')+'</p>'+
      ((reply.future_references||[]).length?'<p class="language-references">Inspirations actuelles : '+reply.future_references.filter(r=>/^https:\/\//.test(r.url)).map(r=>'<a href="'+esc(r.url)+'" target="_blank" rel="noopener noreferrer">'+esc(r.title)+'</a>').join(' · ')+'</p>':'')+
      (reply.future_warning?'<p class="language-notice">'+esc(reply.future_warning)+'</p>':'')+'</section></div>':'<div class="message-content">'+esc(content)+'</div>')+
    (reply?.citations?.length?'<details><summary>Sources retrouvées · '+reply.citations.length+'</summary>'+sourcesHTML(reply.citations)+'</details>':'')+
    (reply?.notice?'<p class="message-notice">'+esc(reply.notice)+'</p>':'');
  el('messages').appendChild(item);el('messages').scrollTop=el('messages').scrollHeight;
}
async function sendChat(text){
  if(chatBusy||memoryBusy||!text.trim())return;
  if(conversation.length>=14){message('chat-error','Changez la période ou la source de recherche pour commencer une nouvelle conversation.');return;}
  chatBusy=true;message('chat-error','');
  updateBusyControls();
  el('chat-send').textContent='Recherche…';
  addMessage('user',text);
  const pending=[...conversation,{role:'user',content:text}];
  el('agent-trace').textContent=el('chat-route').value==='web'?'Éclaireur : recherche web → Conservateur : rédaction…':'Archiviste : recherche dans la collection → Conservateur : rédaction…';
  try{
    const reply=await post('/api/museum/chat',{messages:pending,route:el('chat-route').value,year:periodEnd,start_year:periodStart,exhibit_id:chatExhibitId,context_year:chatExhibitId===selected?.id?selected.timeline_context?.year??null:null});
    addMessage('assistant',reply.content,reply);
    conversation=[...pending,{role:'assistant',content:reply.content}];
    el('agent-trace').textContent=reply.trace.join(' → ');
    if(reply.warnings.length)message('chat-error',reply.warnings.join(' '));
    el('chat-input').value='';
  }catch(error){message('chat-error',error.message);el('agent-trace').textContent='Le guide attend une connexion disponible.';}
  finally{chatBusy=false;updateBusyControls();el('chat-send').textContent='Envoyer ↗';}
}
el('chat-form').addEventListener('submit',event=>{event.preventDefault();sendChat(el('chat-input').value.trim());});
document.querySelectorAll('[data-prompt]').forEach(button=>button.addEventListener('click',()=>sendChat(button.dataset.prompt)));
el('damaged-memory').addEventListener('click',()=>{if(selected)el('memory').value=selected.timeline_context?.summary||selected.sample_memory;});
function updatePerspective(){el('perspective-help').textContent=el('perspective').value==='alternative'?'Vos inventions seront préservées. La relecture porte sur le français et la cohérence interne.':'Les différences avec l’archive seront proposées comme des questions, pas corrigées automatiquement.';}
el('perspective').addEventListener('change',updatePerspective);
el('memory-file').addEventListener('change',async event=>{
  const file=event.target.files[0];if(!file)return;
  if(file.size>5*1024*1024){message('memory-error','Le fichier dépasse 5 Mo.');event.target.value='';return;}
  try{const form=new FormData();form.append('file',file);const data=await request('/api/import',{method:'POST',body:form});el('memory').value=data.text.slice(0,12000);
    if(data.text.length>12000)message('memory-error','Le souvenir a été limité à 12 000 caractères. Vérifiez votre brouillon.');
  }catch(error){message('memory-error',error.message);}finally{event.target.value='';}
});
el('restore').addEventListener('click',async()=>{
  if(!selected||memoryBusy||chatBusy)return;
  if(el('memory').value.trim().length<10){message('memory-error','Racontez votre souvenir en au moins 10 caractères.');return;}
  memoryBusy=true;updateBusyControls();el('restore').textContent='Le Conservateur relit votre souvenir…';message('memory-error','');
  try{
    const body={exhibit_id:selected.id,year:periodEnd,start_year:periodStart,text:el('memory').value,perspective:el('perspective').value,context_year:selected.timeline_context?.year??null};
    if(el('memory-instruction').value.trim())body.instruction=el('memory-instruction').value.trim();
    const result=await post('/api/museum/memories',body);
    location.assign('/review#'+result.id);
  }catch(error){message('memory-error',error.message);}
  finally{memoryBusy=false;updateBusyControls();el('restore').textContent='Restaurer mon souvenir →';}
});
async function boot(){
  try{const health=await request('/api/health');
    el('connection').textContent=health.demo?'Archives ouvertes · IA non connectée':health.model_configured?'Conservateur connecté · '+health.provider:'Configuration IA incomplète';
    el('connection').title=health.web_configured?'Recherche web configurée':'Recherche web : clé Tavily nécessaire';
    updatePeriodControls();await loadExhibits();
  }catch(error){message('global-error',error.message);el('connection').textContent='Connexion indisponible';}
}
boot();
