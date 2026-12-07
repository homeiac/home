/* Video owns the clock. Canvas shows only saved, source-bound observations. */
'use strict';
const $ = id => document.getElementById(id), video = $('video'), canvas = $('overlay'), ctx = canvas.getContext('2d');
const clips = window.SHOWCASE.clips, geometry = window.OverlayGeometry;
const COCO = [[0,1],[0,2],[1,3],[2,4],[5,6],[5,7],[7,9],[6,8],[8,10],[5,11],[6,12],[11,12],[11,13],[13,15],[12,14],[14,16]];
const MP = [[11,12],[11,13],[13,15],[12,14],[14,16],[11,23],[12,24],[23,24],[23,25],[25,27],[24,26],[26,28],[27,29],[29,31],[28,30],[30,32],[15,17],[15,19],[16,18],[16,20]];
let scene = 0;
const text = (id, value) => { $(id).textContent = value ?? ''; };
const clock = time => `${String(Math.floor(time / 60)).padStart(2,'0')}:${(time % 60).toFixed(2).padStart(5,'0')}`;
function setScene(index) {
  video.pause(); scene = index;
  const c = clips[scene];
  video.src = c.original; video.load();
  text('title', c.title); text('place', c.location || 'No recorded location');
  text('date', c.date ? new Date(c.date).toLocaleDateString('en-US', {year:'numeric', month:'long', day:'numeric', timeZone:c.timezone}) : 'Date unavailable');
  const backfill=c.face_backfill || {status:'unknown'};
  text('face-status', 'Face backfill: '+backfill.status+(backfill.status==='unknown' ? '' : ` · ${backfill.completed_frames}/${backfill.retained_frames} frames complete · ${backfill.remaining_frames} remaining`));
  text('narrative', c.narrative); $('immich').href = c.url;
  text('action-gaps', (c.action_gaps||[]).length ? 'No individually linked action is saved for '+c.action_gaps.map(p=>p.name).join(', ')+'.' : '');
  $('people').replaceChildren(...c.people.map(name => {const e=document.createElement('span');e.className='tag';e.textContent=name;return e;}));
  text('audio-status', 'Saved audio: ' + (c.audio.status || 'unavailable').replaceAll('_',' '));
  text('transcript', (c.audio.segments || []).map(s=>`${clock(s.start || 0)} · ${s.text || ''}`).join('\n'));
  text('source', `Saved run: ${c.run}\nOriginal SHA256: ${c.source_sha256}\n${c.frames.length} saved samples · original video verified · no frame images`);
  [...$('collection').children].forEach((b,i)=>b.setAttribute('aria-pressed', String(i===scene)));
  draw(0);
}
function bracket(box, point, color, label) {
  if (!Array.isArray(box) || box.length !== 4 || !box.every(Number.isFinite)) return;
  const [l,t,r,b] = box;
  const corners = [[l,t],[r,t],[l,b],[r,b]].map(point);
  if (!corners.flat().every(Number.isFinite)) return;
  const x = Math.min(...corners.map(p=>p[0])), y = Math.min(...corners.map(p=>p[1]));
  const w = Math.max(...corners.map(p=>p[0]))-x, h = Math.max(...corners.map(p=>p[1]))-y;
  const a = Math.min(15,w/3,h/3);
  ctx.strokeStyle=color;ctx.lineWidth=1.6;ctx.shadowColor=color;ctx.shadowBlur=5;ctx.beginPath();
  for (const [px,py,sx,sy] of [[x,y,1,1],[x+w,y,-1,1],[x,y+h,1,-1],[x+w,y+h,-1,-1]]) {
    ctx.moveTo(px,py+sy*a);ctx.lineTo(px,py);ctx.lineTo(px+sx*a,py);
  }
  ctx.stroke();ctx.shadowBlur=0;ctx.font='12px ui-monospace,monospace';
  const labelY=Math.max(2,y-24);ctx.fillStyle='#06151dea';ctx.fillRect(x,labelY,ctx.measureText(label).width+14,21);
  ctx.fillStyle=color;ctx.fillText(label,x+7,labelY+15);
}
function draw(time = video.currentTime) {
  const bounds=canvas.getBoundingClientRect(), dpr=Math.min(devicePixelRatio||1,2), w=bounds.width, h=bounds.height;
  if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);}
  ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);text('clock',clock(time));
  canvas.dataset.sample = ''; canvas.dataset.faces = '0';
  if(video.error){text('status','This browser could not decode the original video');return;}
  if(!video.videoWidth || video.seeking){text('status',video.seeking?'Seeking…':video.readyState>=2?'Video codec unavailable in this browser':'Loading original video');return;}
  if(!$('tracking').checked){text('status','Original video · overlays off');return;}
  const sample=geometry.sampleAt(clips[scene].frames,time,window.SHOWCASE.max_sample_age);
  if(!sample){text('status','No nearby saved observation');return;}
  const f=sample.frame, map=geometry.mapper(f.geometry,video.videoWidth,video.videoHeight);
  if(!map){text('status','Overlays hidden · video geometry not verified');return;}
  const scale=Math.min(w/video.videoWidth,h/video.videoHeight), dx=(w-video.videoWidth*scale)/2, dy=(h-video.videoHeight*scale)/2;
  const point=p=>{const [x,y]=map(p);return [dx+x*scale,dy+y*scale];};
  ctx.save();ctx.beginPath();ctx.rect(dx,dy,video.videoWidth*scale,video.videoHeight*scale);ctx.clip();
  for(const o of f.observations){
    if(o.box)bracket(o.box,point,'#8cf6e5',`TRACK ${o.track}`);
    if(!$('poses').checked||!o.xy)continue;
    const valid=i=>o.xy[i]&&o.xy[i].every(Number.isFinite)&&o.scores[i]>=.5;
    ctx.strokeStyle='#9effdf';ctx.lineWidth=2;ctx.shadowColor='#3ef7c9';ctx.shadowBlur=5;ctx.beginPath();
    for(const [a,b] of o.kind==='mediapipe33'?MP:COCO)if(valid(a)&&valid(b)){ctx.moveTo(...point(o.xy[a]));ctx.lineTo(...point(o.xy[b]));}
    ctx.stroke();ctx.shadowBlur=0;ctx.fillStyle='#eafff8';
    o.xy.forEach((p,i)=>{if(valid(i)){ctx.beginPath();ctx.arc(...point(p),2.4,0,Math.PI*2);ctx.fill();}});
  }
  if($('names').checked)for(const face of f.faces)bracket(face.box,point,'#ffdc99',face.name);
  ctx.restore();
  canvas.dataset.sample=f.sample;canvas.dataset.faces=String($('names').checked?f.faces.length:0);
  text('status',`SAMPLE ${sample.index+1}/${clips[scene].frames.length} · ${clock(f.time)} · +${sample.age.toFixed(2)}s`);
}
function step(direction) {
  video.pause();const times=clips[scene].frames.map(f=>f.time), now=video.currentTime;
  const target=direction>0?times.find(t=>t>now+.002):times.findLast(t=>t<now-.002);
  // Seek just inside the frame: browser microsecond rounding can otherwise
  // select the preceding encoded frame at a rational PTS boundary.
  if(target!==undefined)video.currentTime=Math.min(target+.001,video.duration);
}
text('headline',window.SHOWCASE.headline);
clips.forEach((c,i)=>{const b=document.createElement('button'),title=document.createElement('span'),small=document.createElement('small');title.textContent=`${String(i+1).padStart(2,'0')} / ${c.title}`;small.textContent=c.subtitle;b.append(title,small);b.onclick=()=>setScene(i);$('collection').append(b);});
$('previous').onclick=()=>step(-1);$('next').onclick=()=>step(1);
['tracking','names','poses'].forEach(id=>$(id).onchange=()=>draw());
['loadedmetadata','loadeddata','seeked','seeking','pause','error','timeupdate'].forEach(name=>video.addEventListener(name,()=>draw()));
new ResizeObserver(()=>draw()).observe(canvas);
if(video.requestVideoFrameCallback){const tick=(_now,metadata)=>{draw(metadata.mediaTime);video.requestVideoFrameCallback(tick);};video.requestVideoFrameCallback(tick);}
else {const tick=()=>{draw();requestAnimationFrame(tick);};requestAnimationFrame(tick);}
setScene(0);
