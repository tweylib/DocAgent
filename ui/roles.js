'use strict';
(function(){
  const $=id=>document.getElementById(id);
  const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let busy=false,result=null;
  function show(id,text){$(id).textContent=text||'';$(id).classList.toggle('hidden',!text);}
  function setBusy(value){busy=value;document.querySelectorAll('#roles button,#roles input,#roles textarea,#roles select').forEach(e=>e.disabled=value);}
  async function api(path,body){
    const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    let data;try{data=await response.json();}catch(_){throw new Error('Réponse du serveur illisible. Réessayez.');}
    if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'Vérifiez le métier, les champs saisis, le consentement et l’année.');
    return data;
  }
  function invalidate(){
    result=null;$('role-result').classList.add('hidden');$('role-exports').classList.add('hidden');$('role-placeholder').classList.remove('hidden');
  }
  const fields=['profile-role','profile-skills','profile-interests','profile-tasks','profile-ai','role-year'];
  fields.forEach(id=>$(id).addEventListener('input',()=>{$('profile-consent').checked=false;invalidate();}));
  $('cv-text').addEventListener('input',()=>{$('cv-consent').checked=false;});
  $('cv-file').addEventListener('change',async event=>{
    const file=event.target.files[0];if(!file||busy)return;
    if(file.size>5*1024*1024){show('cv-error','Le fichier dépasse 5 Mo.');event.target.value='';return;}
    setBusy(true);show('cv-error','');show('cv-status','Lecture du fichier sur ce serveur local…');
    try{
      const form=new FormData();form.append('file',file);
      const response=await fetch('/api/import',{method:'POST',body:form}),data=await response.json();
      if(!response.ok)throw new Error(data.detail||'Import impossible.');
      if(data.text.length>18000)throw new Error('Le CV dépasse 18 000 caractères. Réduisez-le avant extraction.');
      $('cv-text').value=data.text;$('cv-consent').checked=false;
      show('cv-status','Le texte est prêt à être relu. Aucun appel au modèle à cette étape.');
    }catch(error){show('cv-error',error.message);show('cv-status','');}
    finally{setBusy(false);event.target.value='';}
  });
  $('extract-profile').addEventListener('click',async()=>{
    if(busy)return;
    if(!$('cv-consent').checked){show('cv-error','Confirmez l’envoi du texte au modèle avant l’extraction.');return;}
    if($('cv-text').value.trim().length<20){show('cv-error','Ajoutez au moins 20 caractères de présentation professionnelle.');return;}
    setBusy(true);show('cv-error','');show('cv-status','Le modèle extrait les informations explicitement présentes…');
    try{
      const data=await api('/api/roles/extract',{text:$('cv-text').value,consent:true});
      $('profile-role').value=data.role?.value||'';
      $('profile-skills').value=data.skills.map(s=>s.value).join('\n');
      $('profile-interests').value=data.interests.map(s=>s.value).join('\n');
      $('profile-consent').checked=false;invalidate();
      const facts=[...(data.role?[{...data.role,label:'Métier'}]:[]),...data.skills.map(s=>({...s,label:'Compétence'})),...data.interests.map(s=>({...s,label:'Intérêt'}))];
      $('cv-quotes').innerHTML=facts.map(f=>'<blockquote class="role-quote"><strong>'+escape(f.label)+' · '+escape(f.value)+'</strong><p>'+escape(f.quote)+'</p></blockquote>').join('');
      $('cv-evidence').classList.toggle('hidden',!facts.length);
      show('cv-status','Extraction terminée. Corrigez les champs ci-dessous, puis confirmez le profil.'+(data.missing.length?' À préciser : '+data.missing.join(' '):''));
      if(data.warnings.length)show('cv-error',data.warnings.join(' '));
    }catch(error){show('cv-error',error.message);show('cv-status','');}
    finally{setBusy(false);}
  });
  const lines=id=>$(id).value.split('\n').map(s=>s.trim()).filter(Boolean);
  $('project-role').addEventListener('click',async()=>{
    if(busy)return;
    if(!$('profile-consent').checked){show('role-error','Relisez et confirmez le profil avant de générer la projection.');return;}
    const role=$('profile-role').value.trim(),year=Number($('role-year').value);
    const skills=lines('profile-skills'),interests=lines('profile-interests');
    if(role.length<2){show('role-error','Indiquez le métier à explorer.');return;}
    if(!Number.isInteger(year)||year<2027||year>2046){show('role-error','Choisissez une année entre 2027 et 2046.');return;}
    if(skills.length>15||interests.length>8||[...skills,...interests].some(s=>s.length>180)){show('role-error','Limites : 15 compétences, 8 intérêts et 180 caractères par ligne.');return;}
    setBusy(true);show('role-error','');$('project-role').textContent='Le Conservateur explore ce métier…';
    try{
      result=await api('/api/roles/project',{profile:{role,skills,interests,tasks:$('profile-tasks').value,ai_attitude:$('profile-ai').value},year,consent:true});
      render();$('role-result').scrollIntoView({behavior:'smooth',block:'nearest'});
    }catch(error){show('role-error',error.message);}
    finally{setBusy(false);$('project-role').textContent='Explorer mon métier demain →';}
  });
  function render(){
    if(result.kind==='role_fallback'){
      $('role-placeholder').classList.add('hidden');$('role-result').classList.remove('hidden');$('role-exports').classList.add('hidden');
      $('role-result').innerHTML='<div class="role-result-label">MODE SECOURS · MESSAGE GÉNÉRAL</div><h3>'+escape(result.role)+'</h3><p class="role-outlook">'+escape(result.content)+'</p><p class="role-notice">'+escape(result.notice)+'</p>';
      return;
    }
    const p=result.projection;
    $('role-placeholder').classList.add('hidden');$('role-result').classList.remove('hidden');$('role-exports').classList.remove('hidden');
    $('role-result').innerHTML='<div class="role-result-label">'+result.year+' · PROJECTION DU MÉTIER</div><h3>'+escape(p.title)+'</h3><h4 class="paired-heading">Français clair</h4><p class="role-outlook">'+escape(p.outlook)+'</p><section class="future-answer role-future"><h4>Parler 2046 <span>mutation maximale · fiction</span></h4><p class="role-outlook future-content">'+escape(result.future_content||'Version 2046 non générée. Le français clair reste disponible.')+'</p>'+(result.future_glossary?.length?'<dl class="future-glossary">'+result.future_glossary.map(t=>'<dt>'+escape(t.term)+(t.origin?' <small>'+escape(t.origin)+'</small>':'')+'</dt><dd>'+escape(t.meaning)+'</dd>').join('')+'</dl>':'')+'<p class="language-notice">'+escape((result.future_notice||'Variante linguistique fictive.')+(result.future_warning?' '+result.future_warning:''))+'</p></section>'+
      '<h4>Ce qui pourrait changer</h4><ul>'+p.changes.map(s=>'<li>'+escape(s)+'</li>').join('')+'</ul>'+
      '<h4>Ce qui reste humain</h4><ul>'+p.human_strengths.map(s=>'<li>'+escape(s)+'</li>').join('')+'</ul>'+
      '<h4>Des pistes de compétences</h4><div class="role-actions">'+p.actions.map(a=>'<section><h5>'+escape(a.skill)+'</h5><p>'+escape(a.why)+'</p><p><strong>Un premier pas :</strong> '+escape(a.first_step)+'</p></section>').join('')+'</div>'+
      '<p class="role-humour">'+escape(p.playful_note)+'</p><details><summary>Hypothèses et limites de la projection</summary><ul>'+p.assumptions.map(s=>'<li>'+escape(s)+'</li>').join('')+'</ul><p>'+escape(p.uncertainty)+'</p></details>'+
      '<p class="role-notice">'+escape(result.notice)+'</p><p class="field-help">'+escape(result.storage)+'</p>'+
      (result.inspirations.length?'<details><summary>Sources du musée · repères et projections</summary>'+result.inspirations.map(s=>'<blockquote class="role-quote"><strong>'+escape((s.kind==='fiction'?'PROJECTION POSSIBLE':'REPÈRE HISTORIQUE À VÉRIFIER')+' · '+(s.date_label||s.year)+' · '+s.title)+'</strong><p>'+escape(s.quote)+'</p></blockquote>').join('')+'</details>':'');
  }
  function markdown(){
    const p=result.projection;
    const clean=s=>String(s).replace(/</g,'&lt;').replace(/>/g,'&gt;');
    return '# '+clean(p.title)+'\n\n'+result.year+' · '+clean(result.role)+'\n\n'+result.notice+'\n\n'+clean(p.outlook)+'\n\n## Parler 2046 — fiction linguistique\n\n'+clean(result.future_content||'Version 2046 non générée.')+'\n\n'+clean(result.future_notice||'Variante fictive.')+'\n\n'+(result.future_glossary||[]).map(t=>'- '+clean(t.term)+' : '+clean(t.meaning)).join('\n')+
      '\n\n## Ce qui pourrait changer\n\n'+p.changes.map(s=>'- '+clean(s)).join('\n')+
      '\n\n## Ce qui reste humain\n\n'+p.human_strengths.map(s=>'- '+clean(s)).join('\n')+
      '\n\n## Pistes de compétences\n\n'+p.actions.map(a=>'### '+clean(a.skill)+'\n\n'+clean(a.why)+'\n\nPremier pas : '+clean(a.first_step)).join('\n\n')+
      '\n\n## Hypothèses et limites\n\n'+p.assumptions.map(s=>'- '+clean(s)).join('\n')+'\n\n'+clean(p.uncertainty)+'\n\n'+clean(p.playful_note)+'\n';
  }
  function download(format){
    if(!result||result.kind==='role_fallback')return;
    const content=format==='json'?JSON.stringify(result,null,2):markdown();
    const url=URL.createObjectURL(new Blob([content],{type:format==='json'?'application/json;charset=utf-8':'text/markdown;charset=utf-8'}));
    const link=document.createElement('a');link.href=url;link.download='mon-metier-'+result.year+'.'+format;link.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  $('role-export-md').addEventListener('click',()=>download('md'));
  $('role-export-json').addEventListener('click',()=>download('json'));
})();
