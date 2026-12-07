"""Pure publication guards for retained input pixels, native rows and face links."""
import json
from pathlib import Path
from PIL import Image,ImageDraw,ImageChops
from rollout_io import pin

def validate_observation_sample(row,sample):
 """A native row must belong to the actual image panel, not another sample."""
 if row['sample_id']!=sample['id'] or row['time']!=sample['time']:
  raise ValueError('observation_panel_sample_time')

def validate(root):
 root=Path(root);inp=json.loads((root/'input.json').read_bytes());native=json.loads((root/'native-input.json').read_bytes());spec=native['spec']
 if pin(root/'native-input.json')!=inp['native_input_sha256'] or any(inp[k]!=spec[k] for k in ('asset','source_version','source_sha256','binding_digest')):raise ValueError('native_input_binding')
 if pin(root/'context.json')!=inp['context_sha256'] or json.loads((root/'context.json').read_bytes())!=inp['context']:raise ValueError('context_binding')
 if pin(root/'prior-input.json')!=inp['prior_input_sha256']:raise ValueError('prior_input_binding')
 prior=json.loads((root/'prior-input.json').read_bytes())
 for k in ('scopes','panels','images','track_map','tracking','face_links','face_link_policy','specialist_enrichment','previous_ingest'):
  if inp[k]!=prior[k]:raise ValueError('context_only_successor_'+k)
 old={r['id']:r for r in spec['observations']}
 for a in native['actions']:
  if all(a[k]==spec[k] for k in ('source_version','source_sha256','binding_digest')):old.update({r['id']:r for r in a['evidence']['observations']})
 panels={p['frame_index']:p for p in inp['panels']}
 if len(panels)!=len(inp['panels']):raise ValueError('duplicate_panel')
 for i,p in panels.items():
  if type(i)!=int or i<0 or i>=len(spec['samples']):raise ValueError('frame_index')
  s=p['sample'];expected=spec['samples'][i]
  if {k:v for k,v in s.items() if k not in ('frame_index','scene')}!=expected or s['frame_index']!=i:raise ValueError('sample_binding')
  if pin(root/f'frame-{i:08d}.jpg')!=s['sha256']:raise ValueError('frame_bytes')
  if len({r['id'] for r in p['observations']})!=len(p['observations']):raise ValueError('duplicate_observation')
  for r in p['observations']:
   source=old.get(r['id'])
   if not source or any(r[k]!=source[k] for k in ('box','confidence','sample_id','time')) or r['frame_index']!=i or r['track'] not in inp['track_map']:raise ValueError('observation_binding')
   validate_observation_sample(r,s)
   if 'source_track' in r and inp['track_map'][r['track']]!=r['source_track']:raise ValueError('track_alias')
   if 'track' in source and inp['track_map'][r['track']]!=source['track']:raise ValueError('saved_track_binding')
   if 'xy' in source and any(r[k]!=source[k] for k in ('xy','scores','geometry','frame_sha256','pts')):raise ValueError('saved_pose_binding')
 for scope in inp['scopes']:
  indices=scope['frame_indices']
  if not indices or len(set(indices))!=len(indices) or any(type(i)!=int or i not in panels for i in indices):raise ValueError('scope_witnesses')
  if any(not scope['start']<=panels[i]['sample']['time']<=scope['end'] for i in indices):raise ValueError('scope_time')
 rebuilt=[]
 for face,receipt,observed in native['faces']:
  matches=[]
  for p in panels.values():
   s=p['sample']
   if face['sample_id']!=s['id']:continue
   if any(face[k]!=s[k] for k in ('pts','origin_pts','time_base','geometry','time')) or face['frame_sha256']!=s['sha256'] or face['source_sha256']!=inp['source_sha256']:raise ValueError('face_binding')
   l,t,r,b=face['box'];w,h=s['geometry']['output']
   if not (0<=l<r<=w and 0<=t<b<=h):continue
   for row in p['observations']:
    a,c,d,e=row['box']
    if a<=l<r<=d and c<=t<b<=e:matches.append(row)
  if len(matches)==1:
   row=matches[0];rebuilt.append({'observation_id':row['id'],'track':row['track'],'frame_index':row['frame_index'],'sample_id':face['sample_id'],'face_id':face['face_id'],'person_id':face['person_id'],'frame_asset':face['frame_asset'],'native_receipt_sha256':receipt,'native_observed':observed,'association':'candidate_unique_same_frame_containment','association_confidence':None,'identity_confidence':None,'native_identity_state':face['identity_status'],'face_box':face['box'],'frame_sha256':face['frame_sha256'],'geometry':face['geometry']})
 if rebuilt!=inp['face_links']:raise ValueError('native_face_link_projection')
 if inp['specialist_enrichment']['results']!=native['existing_specialist_results']:raise ValueError('specialist_not_preserved')
 for page in inp['images']:
  if pin(root/page['file'])!=page['sha256']:raise ValueError('view_hash')
  tiles=[]
  for i in page['frames']:
   p=panels[i];s=p['sample'];im=Image.open(root/f'frame-{i:08d}.jpg').convert('RGB')
   if list(im.size)!=s['geometry']['output']:raise ValueError('frame_extent')
   draw=ImageDraw.Draw(im)
   for r in p['observations']:
    draw.rectangle(r['box'],outline='yellow',width=2);draw.text((r['box'][0],max(0,r['box'][1]-12)),r['track'],fill='yellow',stroke_width=1,stroke_fill='black')
   tile=Image.new('RGB',(im.width,im.height+35),'white');tile.paste(im,(0,35));ImageDraw.Draw(tile).text((8,8),f'F{i} | {s["time"]:.3f}s',fill='black');tiles.append(tile)
  w=max(t.width for t in tiles);h=max(t.height for t in tiles);rebuilt_page=Image.new('RGB',(w*2,h*2),'#dddddd')
  for j,t in enumerate(tiles):rebuilt_page.paste(t,((j%2)*w,(j//2)*h))
  actual=Image.open(root/page['file']).convert('RGB')
  if rebuilt_page.size!=actual.size or ImageChops.difference(rebuilt_page,actual).getbbox() is not None:raise ValueError('derived_view_pixels')
 return {'frames':len(panels),'pages':len(inp['images']),'face_links':len(rebuilt),'native_input_sha256':pin(root/'native-input.json')}
