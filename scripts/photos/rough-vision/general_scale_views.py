"""Render the reviewed contact-page format for one exact scope, without decoding video."""
import io
import json
from pathlib import Path

from general_contract import PROMPT, schema
from rollout_contract import digest, encoded
from rollout_io import pin, seal


def request_identity(root: Path) -> dict:
    """Stable request identity independent of worker paths and wall clocks."""
    inp=json.loads((root/'input.json').read_bytes())
    names=['input.json','schema.json','prompt.txt','binding.py','render.py']+[i['file'] for i in inp['images']]
    return {'files':{n:pin(root/n) for n in names},'model_requested':'gpt-6-luna','reasoning_effort':'high'}


def render(inp: dict, frame_root: Path | None, output: Path) -> dict:
    """Build only this scope's source-bound panels; no other chunk enters the images."""
    from PIL import Image, ImageDraw
    images=[]
    for offset in range(0,len(inp['panels']),4):
        selected=inp['panels'][offset:offset+4]
        tiles=[]
        for panel in selected:
            sample=panel['sample'];index=panel['frame_index']
            path = (frame_root / f'frame-{index:08d}.jpg' if frame_root is not None
                    else Path(sample['retained_path']))
            if pin(path)!=sample['sha256']:
                raise ValueError('retained_frame_changed')
            image=Image.open(path).convert('RGB')
            if list(image.size)!=sample['geometry']['output']:
                raise ValueError('retained_frame_geometry')
            draw=ImageDraw.Draw(image)
            for row in panel['observations']:
                draw.rectangle(row['box'],outline='yellow',width=2)
                draw.text((row['box'][0],max(0,row['box'][1]-12)),row['track'],fill='yellow',stroke_width=1,stroke_fill='black')
            tile=Image.new('RGB',(image.width,image.height+35),'white');tile.paste(image,(0,35))
            ImageDraw.Draw(tile).text((8,8),f'F{index} | {sample["time"]:.3f}s',fill='black');tiles.append(tile)
        width=max(t.width for t in tiles);height=max(t.height for t in tiles)
        page=Image.new('RGB',(width*2,height*2),'#dddddd')
        for i,tile in enumerate(tiles):page.paste(tile,((i%2)*width,(i//2)*height))
        name=f'page-{offset//4:03d}.png';stream=io.BytesIO();page.save(stream,format='PNG')
        seal(output/name,stream.getvalue())
        images.append({'file':name,'sha256':pin(output/name),'frames':[p['frame_index'] for p in selected],
                       'transform':'full retained frame, unscaled, header35px; grid2x2'})
    value={**inp,'images':images}
    context={k:value[k] for k in ('asset','scopes','previous_ingest','coverage','audio_segments')}
    context['observations']=[{'frame':p['frame_index'],'tracks':[r['track'] for r in p['observations']]} for p in value['panels']]
    context['background_context']={k:value['context'].get(k) for k in
        ('saved_immich','saved_locations','saved_reconciliations','saved_luna_captions','user_context')}
    if 'chunk_results' in value:
        context['chunk_results']=value['chunk_results']
        context['summary_policy']=value['summary_policy']
    seal(output/'input.json',encoded(value));seal(output/'schema.json',encoded(schema()))
    seal(output/'prompt.txt',(PROMPT+'\nScope metadata: '+json.dumps(context,sort_keys=True)).encode())
    seal(output/'binding.py',Path(__file__).with_name('general_contract.py').read_bytes())
    seal(output/'render.py',Path(__file__).read_bytes())
    return {'root':str(output),'input_digest':digest(value),'scope_id':value['scopes'][0]['id'],
            **{k:value[k] for k in ('asset','source_version','source_sha256','binding_digest')}}
