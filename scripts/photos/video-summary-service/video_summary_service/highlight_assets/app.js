/* Offline viewer. All overlays refer to exact saved frames. No identity propagation. */
'use strict';
const $=id=>document.getElementById(id), clips=window.SHOWCASE.clips, canvas=$('canvas'), ctx=canvas.getContext('2d');
const COCO=[[0,1],[0,2],[1,3],[2,4],[5,6],[5,7],[7,9],[6,8],[8,10],[5,11],[6,12],[11,12],[11,13],[13,15],[12,14],[14,16]];
const MP=[[11,12],[11,13],[13,15],[12,14],[14,16],[11,23],[12,24],[23,24],[23,25],[25,27],[24,26],[26,28],[27,29],[29,31],[28,30],[30,32],[15,17],[15,19],[16,18],[16,20]];
let scene=0,mode='tracking',t=0,playing=false,last=0,index=-1,loaded=new Map(),renderNeeded=true;
const safeText=(id,text)=>$(id).textContent=text??'';
const end=c=>Math.max(c.frames.at(-1).time+.75,...c.chunks.map(x=>x.end||0));
const format=t=>`${String(Math.floor(t/60)).padStart(2,'0')}:${(t%60).toFixed(2).padStart(5,'0')}`;
const date=c=>c.date?new Date(c.date).toLocaleDateString('en-US',{month:'long',day:'numeric',year:'numeric',timeZone:c.timezone||'UTC'}):'Capture date unavailable';
function imageFor(f){if(!loaded.has(f.image)){const im=new Image();im.onload=()=>renderNeeded=true;im.src=f.image;loaded.set(f.image,im);}return loaded.get(f.image);}
clips.forEach(c=>c.frames.forEach(imageFor));
document.querySelector('h1').textContent=window.SHOWCASE.headline||'Small moments. A bigger story.';
document.querySelector('.intro p').textContent=`${clips.length} memories, brought into focus.`;
document.querySelector('.collection-head span').textContent='Choose a memory';
const download=document.querySelector('a[download]');if(download)download.textContent=`Download the ${clips.length*8}-second teaser ↓`;
function setScene(n,reset=true){scene=(n+clips.length)%clips.length;const c=clips[scene];if(reset)t=0;index=-1;renderNeeded=true;
 safeText('scene-no',`MEMORY / ${String(scene+1).padStart(2,'0')}`);safeText('scene-title',c.title);safeText('scene-subtitle',c.subtitle);safeText('place',c.location||'No recorded place label');safeText('date',date(c));
 safeText('caption-title',c.title);safeText('caption-place',`${c.location} / ${date(c)}`);safeText('caption-subtitle',c.subtitle);$('immich').href=c.url;
 $('people').replaceChildren(...(c.people.length?c.people:['No named face links']).map(name=>{let e=document.createElement('span');e.className='tag';e.textContent=name;return e;}));
 safeText('narrative',[c.narrative,c.activity?'Saved action: '+c.activity.value:null,c.context_excerpt&&!c.narrative.includes(c.context_excerpt)?'User-provided context: '+c.context_excerpt:null].filter(Boolean).join('\n\n'));$('chunks').replaceChildren(...c.chunks.map(x=>{let p=document.createElement('p');p.textContent=`${format(x.start)}–${format(x.end)} · ${typeof x.description==='string'?x.description:JSON.stringify(x.description)}${x.activity?' · Action: '+x.activity.value:''}`;return p;}));
 safeText('source',`Saved run: ${c.run} · Asset: ${c.asset}`);$('original').disabled=!c.original;
 const audio=c.audio||{status:'no_saved_transcript',segments:[]};
 safeText('transcript-status',`Saved audio assessment: ${audio.status.replaceAll('_',' ')}. ${audio.assessment||''}`);
 $('transcript').replaceChildren(...(audio.segments||[]).map(s=>{const p=document.createElement('p');p.textContent=`${format(s.start||0)}–${format(s.end||0)} · ${s.text||''}`;return p;}));
 document.querySelectorAll('.card').forEach((e,i)=>e.setAttribute('aria-pressed',String(i===scene)));
 const caption=document.querySelector('.caption');caption.style.animation='none';void caption.offsetWidth;caption.style.animation='';
}
function setMode(m){mode=m;document.body.className=m;document.querySelectorAll('[data-mode]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.mode===m)));t=0;index=-1;renderNeeded=true;if(m==='reel')setPlaying(true);}
function setPlaying(value){playing=value;safeText('play',playing?'Ⅱ Pause':'▶ Play');last=0;}
function bracket(box,scale,x,y,color,label){let [l,top,r,b]=box.map((v,i)=>v*scale+(i%2?y:x));const a=Math.min(17,(r-l)/3,(b-top)/3);ctx.strokeStyle=color;ctx.lineWidth=1.7;ctx.shadowColor=color;ctx.shadowBlur=5;
 ctx.beginPath();for(const [px,py,sx,sy] of [[l,top,1,1],[r,top,-1,1],[l,b,1,-1],[r,b,-1,-1]]){ctx.moveTo(px,py+sy*a);ctx.lineTo(px,py);ctx.lineTo(px+sx*a,py);}ctx.stroke();ctx.shadowBlur=0;
 ctx.font='11px ui-monospace, monospace';const w=ctx.measureText(label).width+14;const ly=Math.max(y,top-24);ctx.fillStyle='#06151de8';ctx.fillRect(l,ly,w,21);ctx.fillStyle=color;ctx.fillText(label,l+7,ly+14);
}
function draw(frame,c){const bounds=canvas.getBoundingClientRect(),w=Math.round(bounds.width),h=Math.round(bounds.height),dpr=Math.min(devicePixelRatio||1,2);if(canvas.width!==w*dpr||canvas.height!==h*dpr){canvas.width=w*dpr;canvas.height=h*dpr;}ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);ctx.fillStyle='#071019';ctx.fillRect(0,0,w,h);const im=imageFor(frame);if(!im.complete||!im.naturalWidth)return;
 const cover=Math.max(w/frame.width,h/frame.height);ctx.save();ctx.globalAlpha=.23;ctx.filter='blur(30px)';ctx.drawImage(im,(w-frame.width*cover)/2,(h-frame.height*cover)/2,frame.width*cover,frame.height*cover);ctx.restore();
 const margin=mode==='tracking'?38:0,scale=Math.min((w-margin*2)/frame.width,(h-margin*2)/frame.height),x=(w-frame.width*scale)/2,y=(h-frame.height*scale)/2;
 ctx.drawImage(im,x,y,frame.width*scale,frame.height*scale);
 if(mode!=='cinema'){
  ctx.save();ctx.beginPath();ctx.rect(x,y,frame.width*scale,frame.height*scale);ctx.clip();
  for(let oi=0;oi<frame.observations.length;oi++){const o=frame.observations[oi];if($('boxes').checked&&o.box)bracket(o.box,scale,x,y,'#8cf6e5',`TRACK ${String(oi+1).padStart(2,'0')}`);
   if($('poses').checked&&o.xy){const xy=o.xy,scores=o.scores||xy.map(()=>0);const pt=i=>[x+xy[i][0]*scale,y+xy[i][1]*scale];ctx.strokeStyle='#a0ffdf';ctx.lineWidth=2;ctx.shadowColor='#3ef7c9';ctx.shadowBlur=6;ctx.beginPath();for(const [a,b] of o.kind==='mediapipe33'?MP:COCO){if(xy[a]&&xy[b]&&scores[a]>=.5&&scores[b]>=.5){ctx.moveTo(...pt(a));ctx.lineTo(...pt(b));}}ctx.stroke();ctx.shadowBlur=0;for(let i=0;i<xy.length;i++)if(scores[i]>=.5){ctx.beginPath();ctx.arc(...pt(i),2.6,0,Math.PI*2);ctx.fillStyle='#e4fff5';ctx.fill();}}
  }
  if($('names').checked)for(const f of frame.faces)bracket(f.box,scale,x,y,'#ffdc99',f.name.toUpperCase());ctx.restore();
 }
 if(mode!=='tracking'){let g=ctx.createLinearGradient(0,h*.35,0,h);g.addColorStop(0,'#06101900');g.addColorStop(1,'#061019ee');ctx.fillStyle=g;ctx.fillRect(0,0,w,h);}
 safeText('timecode',format(frame.time));safeText('frame-label',mode==='tracking'?'SAVED MOTION / INSPECT':mode==='cinema'?'ARCHIVE / CINEMA':'RECALL / HIGHLIGHTS');
 safeText('overlay-status',`${frame.faces.length} LINKED FACES · ${frame.observations.filter(o=>o.xy).length} SAVED POSES · SAMPLE ${index+1}/${c.frames.length}`);
 safeText('evidence-count',`${frame.observations.length} bodies · ${frame.faces.length} named faces`);
 safeText('evidence-status',frame.observations.some(o=>o.xy)?'Saved pose coordinates available.':'No saved joint coordinates in this sample.');
}
function tick(now){if(playing&&last){t+=(now-last)/1000*Number($('speed').value);if(t>(mode==='reel'?8:end(clips[scene]))){if(mode==='reel')setScene(scene+1);else{t=0;index=-1;}}}last=now;const c=clips[scene],sourceTime=mode==='reel'?t/8*end(c):t;let fi=0;while(fi+1<c.frames.length&&c.frames[fi+1].time<=sourceTime)fi++;
 if(fi!==index||renderNeeded){index=fi;draw(c.frames[index],c);renderNeeded=false;}
 $('scrub').max=mode==='reel'?8:end(c);$('scrub').value=t;safeText('elapsed',format(t));safeText('duration',format(Number($('scrub').max)));requestAnimationFrame(tick);}
function step(delta){setPlaying(false);if(mode==='reel')setMode('tracking');const fs=clips[scene].frames;t=fs[Math.max(0,Math.min(fs.length-1,index+delta))].time;renderNeeded=true;}
clips.forEach((c,i)=>{let b=document.createElement('button');b.className='card';b.setAttribute('aria-pressed',String(i===0));let img=document.createElement('img');img.src=c.frames[0].image;img.alt='';let wrap=document.createElement('span');let title=document.createElement('strong');title.textContent=c.subtitle;let small=document.createElement('small');small.textContent=c.location;let em=document.createElement('em');em.textContent=`${c.frames.length} saved samples · ${c.people.length} verified names`;wrap.append(title,small,em);b.append(img,wrap);b.onclick=()=>setScene(i);$('cards').append(b);});
document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>setMode(b.dataset.mode));$('play').onclick=()=>setPlaying(!playing);$('prev').onclick=()=>step(-1);$('next').onclick=()=>step(1);$('replay').onclick=()=>{t=0;index=-1;renderNeeded=true;};$('scrub').oninput=e=>{t=Number(e.target.value);renderNeeded=true;};['boxes','poses','names'].forEach(id=>$(id).onchange=()=>renderNeeded=true);$('fullscreen').onclick=()=>document.fullscreenElement?document.exitFullscreen():$('viewer').requestFullscreen();
$('original').onclick=()=>{setPlaying(false);$('video').src=clips[scene].original;safeText('video-title',clips[scene].subtitle);$('video-dialog').showModal();$('video').play().catch(()=>{});};$('close-video').onclick=()=>{$('video-dialog').close();};$('video-dialog').onclose=()=>{$('video').pause();$('video').removeAttribute('src');$('video').load();};
document.addEventListener('keydown',e=>{if(/INPUT|SELECT|BUTTON|VIDEO/.test(e.target.tagName)||$('video-dialog').open)return;if(e.code==='Space'){e.preventDefault();setPlaying(!playing);}if(e.key==='ArrowLeft')step(-1);if(e.key==='ArrowRight')step(1);if('123'.includes(e.key)&&e.key.length===1)setScene(Number(e.key)-1);if(e.key.toLowerCase()==='f')$('fullscreen').click();});new ResizeObserver(()=>renderNeeded=true).observe(canvas);setScene(0);requestAnimationFrame(tick);
