'use strict';

// A finite, virtual cylinder: years never wrap from 2046 back to 2006.
window.ArchiveCylinder=class ArchiveCylinder {
  constructor(root,onChange){
    this.root=root;this.onChange=onChange;this.year=null;this.entries=[];this.contexts={};this.years=[];this.drag=null;this.ignoreClickUntil=0;
    this.viewport=root.querySelector('.archive-viewport');this.drum=root.querySelector('.archive-drum');
    this.range=root.querySelector('#archive-year');this.previous=root.querySelector('#archive-previous');this.next=root.querySelector('#archive-next');
    this.previous.addEventListener('click',()=>this.select(this.year-1));
    this.next.addEventListener('click',()=>this.select(this.year+1));
    this.range.addEventListener('input',()=>this.select(Number(this.range.value)));
    this.viewport.addEventListener('keydown',event=>{
      const destinations={ArrowLeft:this.year-1,ArrowRight:this.year+1,Home:this.years[0],End:this.years.at(-1)};
      if(event.key in destinations){event.preventDefault();this.select(destinations[event.key]);}
    });
    this.viewport.addEventListener('click',event=>{
      if(performance.now()<this.ignoreClickUntil)return;
      const face=event.target.closest('[data-archive-year]');
      if(face)this.select(Number(face.dataset.archiveYear));
    });
    this.viewport.addEventListener('pointerdown',event=>{
      if(!event.isPrimary||(event.pointerType==='mouse'&&event.button!==0))return;
      this.drag={id:event.pointerId,x:event.clientX,y:event.clientY,index:this.year-this.years[0],moving:false,dx:0};
    });
    this.viewport.addEventListener('pointermove',event=>{
      const drag=this.drag;if(!drag||drag.id!==event.pointerId)return;
      const dx=event.clientX-drag.x,dy=event.clientY-drag.y;
      if(!drag.moving){
        if(Math.abs(dy)>Math.abs(dx)&&Math.abs(dy)>10){this.drag=null;return;}
        if(Math.abs(dx)<10)return;
        drag.moving=true;this.viewport.setPointerCapture(event.pointerId);this.viewport.classList.add('is-dragging');
      }
      event.preventDefault();drag.dx=dx;
      this.paint(Math.max(0,Math.min(this.years.length-1,drag.index-dx/this.dragStep())));
    },{passive:false});
    this.viewport.addEventListener('pointerup',event=>this.finishDrag(event,false));
    this.viewport.addEventListener('pointercancel',event=>this.finishDrag(event,true));
    this.viewport.addEventListener('lostpointercapture',event=>{if(event.target===this.viewport&&this.drag)this.finishDrag(event,true);});
    this.resize=new ResizeObserver(()=>this.paint(this.year-this.years[0]));this.resize.observe(this.viewport);
  }
  dragStep(){return this.viewport.clientWidth<600?70:105;}
  covers(entry,year){return entry.year<=year&&(entry.year_end||entry.year)>=year;}
  recordsAt(year){
    const direct=this.entries.filter(e=>this.covers(e,year));
    if(direct.length)return direct;
    return (this.contexts[year]||[]).map(context=>{
      const source=this.entries.find(e=>e.id===context.source_id);
      return source?{...source,timeline_context:context}:null;
    }).filter(Boolean);
  }
  setEntries(entries,start,end,preferred,contexts={}){
    this.entries=entries;this.contexts=contexts;this.years=Array.from({length:end-start+1},(_,i)=>start+i);
    this.root.classList.toggle('hidden',!entries.length);
    if(!entries.length){this.drum.replaceChildren();this.onChange(start,[]);return;}
    let year=Math.max(start,Math.min(end,preferred??this.year??2026));
    if(!this.recordsAt(year).length){
      year=this.years.filter(y=>this.recordsAt(y).length).sort((a,b)=>Math.abs(a-year)-Math.abs(b-year))[0]??year;
    }
    this.drum.replaceChildren(...this.years.map(y=>{
      const records=this.recordsAt(y);
      const inferred=records.some(e=>e.timeline_context),phases=new Set(records.map(e=>e.timeline_context?.phase));
      const countLabel=inferred?' piste'+(records.length===1?'':'s'):' archive'+(records.length===1?'':'s');
      const face=document.createElement('button');face.type='button';face.className='year-face';face.dataset.archiveYear=y;
      face.dataset.kind=y>2026?'fiction':'history';face.tabIndex=-1;
      face.setAttribute('aria-label',y+' · '+records.length+countLabel);
      const status=document.createElement('span');status.className='year-face-status';status.textContent=inferred?(phases.size>1?'TRANSITION POSSIBLE':records[0].timeline_context.label.toUpperCase()):y===2026?'ANNÉE REPÈRE':y>2026?'FUTURS POSSIBLES':'REPÈRES HISTORIQUES';
      const number=document.createElement('span');number.className='year-face-number';number.textContent=y;
      const count=document.createElement('span');count.className='year-face-count';count.textContent=records.length+countLabel;
      const markers=document.createElement('span');markers.className='year-face-domains';markers.setAttribute('aria-hidden','true');
      for(const domain of new Set(records.map(e=>e.domain))){const dot=document.createElement('i');dot.dataset.domain=domain;markers.append(dot);}
      face.append(status,number,count,markers);return face;
    }));
    this.range.min=start;this.range.max=end;
    this.root.querySelector('#archive-range-start').textContent=start;
    this.root.querySelector('#archive-range-end').textContent=end;
    this.select(year);
  }
  paint(index){
    if(!this.years.length)return;
    const small=this.viewport.clientWidth<600;
    this.root.style.setProperty('--cylinder-radius',small?'280px':'465px');
    for(const [i,face]of Array.from(this.drum.children).entries()){
      const distance=i-index,visible=Math.abs(distance)<3.15;
      face.style.transform='rotateY('+(distance*(small?34:29))+'deg) translateZ(var(--cylinder-radius))';
      face.style.opacity=visible?'1':'0';face.style.visibility=visible?'visible':'hidden';
      face.inert=!visible;face.setAttribute('aria-hidden',String(!visible));
      face.classList.toggle('is-current',Math.abs(distance)<.5);
    }
  }
  select(value){
    if(!this.entries.length)return;
    this.year=Math.max(this.years[0],Math.min(this.years.at(-1),Math.round(value)));
    this.range.value=this.year;this.range.setAttribute('aria-valuetext',String(this.year));
    this.previous.disabled=this.year===this.years[0];this.next.disabled=this.year===this.years.at(-1);
    for(const face of this.drum.children)face.setAttribute('aria-pressed',String(Number(face.dataset.archiveYear)===this.year));
    this.paint(this.year-this.years[0]);
    const records=this.recordsAt(this.year);
    this.root.querySelector('#archive-position').textContent=this.year+' · '+(this.year>2026?'futurs possibles':this.year===2026?'année repère':'repères historiques');
    this.onChange(this.year,records);
  }
  finishDrag(event,cancelled){
    const drag=this.drag;if(!drag||drag.id!==event.pointerId)return;
    this.drag=null;this.viewport.classList.remove('is-dragging');
    if(this.viewport.hasPointerCapture(event.pointerId))this.viewport.releasePointerCapture(event.pointerId);
    if(drag.moving){
      this.ignoreClickUntil=performance.now()+250;
      this.select(cancelled?this.year:this.years[0]+drag.index-Math.round(drag.dx/this.dragStep()));
    }
  }
};
