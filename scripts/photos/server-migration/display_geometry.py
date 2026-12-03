"""Display transforms with explicit positive rational source pixel aspect ratio."""
from fractions import Fraction
import re
import numpy as np


def geometry(stream: dict, maximum_side: int) -> tuple:
    """Return ffmpeg transform, bounded dimensions and source-edge mapping.

    FFmpeg applies codec/container cropping before the filter graph. Map that
    visible rectangle back to original stream coordinates. Missing SAR uses an
    explicitly recorded pixel-grid basis; it is not measured square-pixel SAR.
    """
    rotation=next((s['rotation'] for s in stream.get('side_data_list',[]) if 'rotation' in s),0)
    if rotation not in (0,90,-90,180,-180,270):raise ValueError('unsupported_display_rotation')
    encoded_mjpeg='sample_aspect_ratio' not in stream and stream.get('codec_name')=='mjpeg'
    unspecified=stream.get('sample_aspect_ratio') in (None,'N/A','0:1')
    try:
        sar=Fraction(1) if unspecified else Fraction(str(stream['sample_aspect_ratio']).replace(':','/'))
    except (KeyError,ValueError,ZeroDivisionError):
        raise ValueError('unknown_sample_aspect_ratio') from None
    if sar<=0:raise ValueError('invalid_sample_aspect_ratio')
    expected={0:[65536,0,0,0,65536,0,0,0,1073741824],90:[0,-65536,0,65536,0,0,0,0,1073741824],-90:[0,65536,0,-65536,0,0,0,0,1073741824],270:[0,65536,0,-65536,0,0,0,0,1073741824],180:[-65536,0,0,0,-65536,0,0,0,1073741824],-180:[-65536,0,0,0,-65536,0,0,0,1073741824]}[rotation]
    for side in stream.get('side_data_list',[]):
        if side.get('side_data_type')=='Display Matrix':
            actual=[int(n) for line in side.get('displaymatrix','').strip().splitlines() for n in line.split(':',1)[-1].split()]
            # Global canvas translation changes placement, not orientation in a
            # standalone image. Preserve it as provenance and rebase the crop.
            if len(actual)!=9 or actual[:6]!=expected[:6] or actual[8]!=expected[8]:raise ValueError('unsupported_reflection_shear')
    source_w,source_h=stream['width'],stream['height']
    crops=[s for s in stream.get('side_data_list',[]) if s.get('side_data_type')=='Frame Cropping']
    if len(crops)>1:raise ValueError('ambiguous_crop')
    crop={key:crops[0].get('crop_'+key,0) if crops else 0 for key in ('left','right','top','bottom')}
    if any(type(n) is not int or n<0 for n in crop.values()):raise ValueError('invalid_crop')
    w,h=source_w-crop['left']-crop['right'],source_h-crop['top']-crop['bottom']
    declared_crop=dict(crop)
    if crops:
        # FFmpeg's automatic container crop uses crop exact=0: both offsets and
        # extents round down to chroma alignment (e.g. 653 -> 652 for yuv420p).
        pixel_format=stream.get('pix_fmt','')
        match=re.match(r'^yuva?j?(420|422|444|440|411|410)',pixel_format)
        if match:ax,ay={'420':(2,2),'422':(2,1),'444':(1,1),'440':(1,2),'411':(4,1),'410':(4,4)}[match[1]]
        elif pixel_format in ('nv12','nv21','p010le','p010be','p016le','p016be'):ax,ay=2,2
        elif pixel_format.startswith(('rgb','bgr','gbr','gray')):ax,ay=1,1
        else:raise ValueError('unknown_crop_chroma_alignment')
        w,h=w//ax*ax,h//ay*ay
        crop['left']=crop['left']//ax*ax;crop['top']=crop['top']//ay*ay
        crop['right']=source_w-crop['left']-w;crop['bottom']=source_h-crop['top']-h
    if min(w,h)<=0 or maximum_side<16:raise ValueError('invalid_extent')
    oriented=(h,w) if rotation in (90,-90,270) else (w,h)
    display=(Fraction(h),w*sar) if rotation in (90,-90,270) else (w*sar,Fraction(h))
    scale=min(Fraction(1),Fraction(maximum_side)/max(display))
    ow,oh=[max(2,int(round(n*scale/2)*2)) for n in display]
    if sar==1:
        scale=min(1,maximum_side/max(oriented))
        ow,oh=[max(2,int(round(n*scale/2)*2)) for n in oriented]
    matrices={0:[[1,0,0],[0,1,0],[0,0,1]],90:[[0,1,0],[-1,0,w],[0,0,1]],-90:[[0,-1,h],[1,0,0],[0,0,1]],270:[[0,-1,h],[1,0,0],[0,0,1]],180:[[-1,0,w],[0,-1,h],[0,0,1]],-180:[[-1,0,w],[0,-1,h],[0,0,1]]}
    matrix=np.diag([ow/oriented[0],oh/oriented[1],1])@np.asarray(matrices[rotation])@np.array([[1,0,-crop['left']],[0,1,-crop['top']],[0,0,1]])
    transform={0:'',90:'transpose=cclock,',-90:'transpose=clock,',270:'transpose=clock,',180:'hflip,vflip,',-180:'hflip,vflip,'}[rotation]
    result={'source':[source_w,source_h],'output':[ow,oh],'rotation':rotation,'rotation_convention':'counterclockwise display degrees','source_to_output':matrix.tolist(),'output_to_source':np.linalg.inv(matrix).tolist(),'coordinate_convention':'continuous image-edge pixels','sample_aspect_ratio':'1:1','oriented_extent':list(oriented),'fit_rounding':'nearest even dimension; explicit independent x/y scales'}
    if crops:result.update(source_crop=crop,declared_source_crop=declared_crop,cropped_extent=[w,h],crop_basis='ffmpeg_default_apply_cropping_all',chroma_alignment=[ax,ay])
    for side in stream.get('side_data_list',[]):
        if side.get('side_data_type')=='Display Matrix':
            actual=[int(n) for line in side.get('displaymatrix','').strip().splitlines() for n in line.split(':',1)[-1].split()]
            if actual[6:8]!=[0,0]:result['rebased_display_translation']=[n/65536 for n in actual[6:8]]
    if sar!=1:
        result.update(source_sample_aspect_ratio=f'{sar.numerator}:{sar.denominator}',display_extent=[str(n) for n in display])
    if encoded_mjpeg:
        result.update(source_sample_aspect_ratio=None,aspect_ratio_basis='encoded_pixel_grid_unspecified_mjpeg')
    elif unspecified:
        result.update(source_sample_aspect_ratio=stream.get('sample_aspect_ratio'),aspect_ratio_basis='encoded_pixel_grid_unspecified_sar')
    return transform,ow,oh,result
