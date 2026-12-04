'use strict';
const $ = id => document.getElementById(id);
let analysis = null, view = 'original', busy = false;
let futureVersion = null;
const labels = {correction:'Français', clarity:'Clarté', contradiction:'À clarifier', missing:'Information manquante'};
const statuses = {pending:'À examiner', accepted:'Accepté', rejected:'Écarté'};
const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function alertMessage(message) { $('alert').textContent = message || ''; $('alert').classList.toggle('hidden', !message); }
async function api(path, options={}) {
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Le contenu est invalide. Vérifiez la longueur du texte et les champs saisis.');
  return data;
}
function setBusy(value) {
  busy = value;
  for (const id of ['analyze','sample','file','new-document','edit-source']) $(id).disabled = value;
  $('analyze').textContent = value ? 'Analyse en cours…' : 'Examiner le document →';
  $('compose').setAttribute('aria-busy', String(value));
}
function count() { $('counter').textContent = $('text').value.length.toLocaleString('fr-FR') + ' / 30 000'; }
$('text').addEventListener('input', count);
$('sample').addEventListener('click', async () => {
  try {
    alertMessage('');
    const sample = await api('/api/sample');
    $('title').value = sample.title; $('text').value = sample.text;
    $('instruction').value = 'Corrige le français et relève les incohérences sans inventer de faits.';
    $('reference').value = ''; $('reference-title').value = ''; count();
  } catch(error) { alertMessage(error.message); }
});
$('file').addEventListener('change', async event => {
  const file = event.target.files[0]; if (!file) return;
  if (file.size > 5*1024*1024) { alertMessage('Le fichier dépasse 5 Mo.'); event.target.value=''; return; }
  setBusy(true);
  try {
    alertMessage(''); const form = new FormData(); form.append('file', file);
    const data = await api('/api/import', {method:'POST', body:form});
    $('title').value = data.title; $('text').value = data.text; count();
  } catch(error) { alertMessage(error.message); }
  finally { setBusy(false); event.target.value=''; }
});
$('analyze').addEventListener('click', async () => {
  if (busy) return;
  if ($('text').value.trim().length < 10) { alertMessage('Ajoutez au moins 10 caractères à examiner.'); $('text').focus(); return; }
  setBusy(true); alertMessage('');
  const references = $('reference').value.trim() ? [{id:'reference_1', title:$('reference-title').value.trim() || 'Référence', text:$('reference').value}] : [];
  try {
    analysis = await api('/api/analyses', {method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({title:$('title').value.trim() || 'Document sans titre', text:$('text').value,
        instruction:$('instruction').value, references})});
    view='original'; $('filter').value='all'; history.replaceState(null,'', '#'+analysis.id); render();
    $('review').scrollIntoView({behavior:'smooth', block:'start'});
  } catch(error) { alertMessage(error.message); }
  finally { setBusy(false); }
});
function startNew() {
  if (busy) return;
  if (analysis?.museum) { location.assign('/#explorer'); return; }
  document.body.classList.remove('reviewing');
  analysis=null; history.replaceState(null,'',location.pathname);
  $('review').classList.add('hidden'); $('compose').classList.remove('hidden');
  $('step2').classList.remove('active'); $('step3').classList.remove('active'); alertMessage('');
  $('title').focus();
}
$('new-document').addEventListener('click', startNew);
$('edit-source').addEventListener('click', startNew);
function renderDocument() {
  $('tab-original').classList.toggle('active',view==='original');
  $('tab-current').classList.toggle('active',view==='current');
  if (view==='current') { $('document').textContent=analysis.current; return; }
  // Offsets are Python code points; Array.from also handles non-BMP text correctly.
  const points=Array.from(analysis.original), boundaries=new Set([0,points.length]);
  analysis.issues.forEach(i=>{boundaries.add(i.start);boundaries.add(i.end);});
  const sorted=[...boundaries].sort((a,b)=>a-b);
  let html='';
  for(let n=0;n<sorted.length-1;n++) {
    const start=sorted[n],end=sorted[n+1], issue=analysis.issues.find(i=>i.start<=start && i.end>=end);
    const text=escape(points.slice(start,end).join(''));
    html+=issue ? '<mark tabindex="0" role="button" data-issue="'+issue.id+'" aria-label="'+escape(issue.title)+'">'+text+'</mark>' : text;
  }
  $('document').innerHTML=html;
}
function render() {
  document.body.classList.add('reviewing');
  $('compose').classList.add('hidden'); $('review').classList.remove('hidden');
  $('step2').classList.add('active'); $('step3').classList.add('active');
  $('review-title').textContent=analysis.title; $('revision').textContent='Révision '+analysis.revision;
  $('future-standard-text').textContent=analysis.current;
  if(!futureVersion||futureVersion.id!==analysis.id||futureVersion.revision!==analysis.revision){
    futureVersion=null;
    $('future-document-text').textContent='Générez la version 2046 après votre relecture.';
    $('future-document-glossary').innerHTML='';$('future-document-notice').textContent='';
    $('export-future').classList.add('hidden');
  }
  const museum=analysis.museum;
  $('museum-context').classList.toggle('hidden',!museum);
  if(museum) $('museum-context').textContent=(museum.perspective==='alternative'?'HYPOTHÈSE DU VISITEUR':museum.kind==='history'?'ARCHIVE HISTORIQUE':'FUTUR IMAGINÉ')+' · '+museum.year+' · '+museum.theme+(museum.kind==='history'?' — Citations localisées, faits à examiner.':' — Les citations vérifient le récit du musée, pas la réalité du futur.');
  $('edit-source').textContent=museum?'← Retour au musée':'← Nouveau document';
  $('trace').innerHTML=analysis.trace.map(t=>'<span>'+escape(t)+'</span>').join('');
  $('issue-count').textContent=analysis.issues.length;
  const accepted=analysis.issues.filter(i=>i.status==='accepted').length;
  $('approved-count').textContent=accepted+' modification'+(accepted!==1?'s':'')+' acceptée'+(accepted!==1?'s':'');
  $('export-txt').href='/api/analyses/'+analysis.id+'/export?format=txt';
  $('export-json').href='/api/analyses/'+analysis.id+'/export?format=json';
  if(museum) $('export-json').href='/api/museum/cards/'+analysis.id+'?download=true';
  $('export-json').textContent=museum?'↓ Fiche d’exposition':'↓ Dossier JSON';
  $('summary').innerHTML=analysis.summary.map(s=>'<li>'+escape(s)+'</li>').join('');
  const filter=$('filter').value;
  const visible=analysis.issues.filter(i=>filter==='all'||i.status===filter);
  $('issues').innerHTML=visible.length ? visible.map(i=>'<article class="issue '+i.status+'" id="issue-'+i.id+'">'+
    '<div class="issue-top"><span class="kind">'+labels[i.kind]+'</span><span class="status">'+statuses[i.status]+'</span></div>'+
    '<h4>'+escape(i.title)+'</h4><p>'+escape(i.explanation)+'</p>'+
    (i.replacement!==null ? '<div class="diff"><del>'+escape(i.quote)+'</del><ins>'+escape(i.replacement)+'</ins></div>' : '<div class="question">'+escape(i.question)+'</div>')+
    '<details><summary>Voir les passages à l’appui · '+i.evidence.length+'</summary>'+
    i.evidence.map(e=>'<blockquote class="evidence"><small>'+escape(e.source_id==='document'?'Document original':analysis.references.find(r=>r.id===e.source_id)?.title||e.source_id)+'</small>'+escape(e.quote)+'</blockquote>').join('')+
    '<p class="muted">Passages localisés, faits non certifiés.</p></details><div class="issue-actions">'+
    (i.replacement!==null&&i.status!=='accepted'?'<button class="button primary" data-id="'+i.id+'" data-status="accepted">✓ Accepter</button>':'')+
    (i.status!=='rejected'?'<button class="button subtle" data-id="'+i.id+'" data-status="rejected">Écarter</button>':'')+
    (i.status!=='pending'?'<button class="button subtle" data-id="'+i.id+'" data-status="pending">Annuler la décision</button>':'')+
    (i.replacement===null?'<span class="muted">Clarification nécessaire avant correction.</span>':'')+'</div></article>').join('') :
    '<div class="empty">'+(analysis.issues.length?'Aucun point pour ce filtre.':'Aucune intervention proposée. Cela ne certifie pas l’absence d’erreurs.')+'</div>';
  renderDocument();
  if(analysis.warnings.length) alertMessage(analysis.warnings.join(' '));
}
$('filter').addEventListener('change',()=>analysis&&render());
$('tab-original').addEventListener('click',()=>{view='original';renderDocument();});
$('tab-current').addEventListener('click',()=>{view='current';renderDocument();});
$('issues').addEventListener('click',async event=>{
  const button=event.target.closest('button[data-status]');
  if(!button||busy) return;
  busy=true; button.disabled=true; alertMessage('');
  try {
    analysis=await api('/api/analyses/'+analysis.id+'/issues/'+button.dataset.id,{method:'PATCH',
      headers:{'Content-Type':'application/json'},body:JSON.stringify({revision:analysis.revision,status:button.dataset.status})});
    render();
  } catch(error) {
    alertMessage(error.message);
    // Preserve the error while refreshing stale state after a revision conflict.
    try { analysis=await api('/api/analyses/'+analysis.id); render(); } catch(_) {}
  } finally { busy=false; button.disabled=false; }
});
function focusIssue(event) {
  const mark=event.target.closest('[data-issue]'); if(!mark)return;
  $('filter').value='all'; render();
  document.querySelectorAll('.focused').forEach(e=>e.classList.remove('focused'));
  const card=$('issue-'+mark.dataset.issue);
  if(card){card.classList.add('focused');card.scrollIntoView({behavior:'smooth',block:'nearest'});}
  document.querySelectorAll('mark[data-issue="'+mark.dataset.issue+'"]').forEach(e=>e.classList.add('focused'));
}
$('document').addEventListener('click',focusIssue);
$('document').addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();focusIssue(e);}});
async function boot() {
  try { document.documentElement.dataset.theme=localStorage.getItem('open-space-theme')||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'); } catch(_) {}
  try {
    const health=await api('/api/health');
    $('mode').textContent=health.demo?'● Démo guidée · sans API':'● '+health.provider;
    $('storage-note').textContent=health.demo?'Démo fixe. Une API est nécessaire pour vos documents.':'Analyses locales · texte transmis au fournisseur IA configuré.';
    const identifier=location.hash.slice(1);
    if(/^[a-f0-9]{32}$/.test(identifier)){analysis=await api('/api/analyses/'+identifier);render();}
  } catch(error){alertMessage(error.message);$('mode').textContent='Serveur indisponible';}
}
boot();

$('generate-future').addEventListener('click',async()=>{
  if(!analysis||busy)return;
  const identifier=analysis.id,revision=analysis.revision;
  $('generate-future').disabled=true;$('future-document-error').classList.add('hidden');
  try{
    const data=await api('/api/analyses/'+identifier+'/future-language',{method:'POST',
      headers:{'Content-Type':'application/json'},body:JSON.stringify({revision})});
    if(analysis.id!==identifier||analysis.revision!==revision)return;
    futureVersion=data.future_content?{...data,id:identifier}:null;
    $('future-standard-text').textContent=data.content;
    $('future-document-text').textContent=data.future_content||'Version 2046 non générée. Le français clair reste disponible.';
    $('future-document-glossary').innerHTML=data.future_glossary.map(t=>'<dt>'+escape(t.term)+(t.origin?' <small>'+escape(t.origin)+'</small>':'')+'</dt><dd>'+escape(t.meaning)+'</dd>').join('');
    $('future-document-notice').textContent=data.future_notice+(data.future_warning?' '+data.future_warning:'');
    $('export-future').classList.toggle('hidden',!futureVersion);
  }catch(error){$('future-document-error').textContent=error.message;$('future-document-error').classList.remove('hidden');}
  finally{$('generate-future').disabled=false;}
});
$('export-future').addEventListener('click',()=>{
  if(!futureVersion||!analysis||futureVersion.revision!==analysis.revision)return;
  const content='Français clair\n\n'+futureVersion.content+'\n\nParler 2046 — fiction linguistique\n\n'+futureVersion.future_content+'\n\nLexique\n'+futureVersion.future_glossary.map(t=>t.term+' : '+t.meaning).join('\n')+'\n\n'+futureVersion.future_notice;
  const url=URL.createObjectURL(new Blob([content],{type:'text/plain;charset=utf-8'}));
  const link=document.createElement('a');link.href=url;link.download='deux-registres-2046.txt';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
});
