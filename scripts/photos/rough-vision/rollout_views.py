"""Server-derived model views from exact retained source bytes and observations."""
import hashlib
import io
from PIL import Image,ImageDraw

def render(raw,panel,index):
    if hashlib.sha256(raw).hexdigest()!=panel['sample']['sha256']:raise ValueError('native_frame_hash')
    image=Image.open(io.BytesIO(raw)).convert('RGB');width,height=image.size
    if [width,height]!=panel['sample']['geometry']['output']:raise ValueError('native_frame_geometry')
    draw=ImageDraw.Draw(image)
    for row in panel['observations']:
        box=row['box'];draw.rectangle(box,outline='yellow',width=2)
        draw.text((box[0],max(0,box[1]-13)),row['track'],fill='yellow',stroke_width=1,stroke_fill='black')
    factor=2 if width<=960 else 1
    image=image.resize((width*factor,height*factor),Image.Resampling.LANCZOS)
    page=Image.new('RGB',(image.width,image.height+40),'white');page.paste(image,(0,40))
    ImageDraw.Draw(page).text((12,10),f'F{panel["frame_index"]} | {panel["sample"]["time"]:.4f} s | native {width}x{height}',fill='black')
    stream=io.BytesIO();page.save(stream,format='PNG');data=stream.getvalue()
    return data,{'image':f'view-{index:04d}.png','sha256':hashlib.sha256(data).hexdigest(),'frame_index':panel['frame_index'],
        'source_sample_sha256':panel['sample']['sha256'],'view_to_retained':[[1/factor,0,0],[0,1/factor,-40/factor],[0,0,1]],
        'retained_to_original':panel['sample']['geometry']['output_to_source'],
        'resize':'Lanczos display enlargement; no additional source detail','crop':'none; original retained full frame'}
