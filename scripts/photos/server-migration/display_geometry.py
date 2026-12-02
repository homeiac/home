"""Display transforms with explicit positive rational source pixel aspect ratio."""
from fractions import Fraction
import numpy as np


def geometry(stream: dict, maximum_side: int) -> tuple:
    """Return ffmpeg transform, bounded dimensions and source-edge mapping.

    Rotation/sign and strict display-matrix checks match frame_producer.py's
    accepted generated-fixture path. Reflection, shear and unknown SAR abstain; known non-square pixels normalize.
    """
    rotation=next((s['rotation'] for s in stream.get('side_data_list',[]) if 'rotation' in s),0)
    if rotation not in (0,90,-90,180,-180,270):raise ValueError('unsupported_display_rotation')
    encoded_mjpeg='sample_aspect_ratio' not in stream and stream.get('codec_name')=='mjpeg'
    try:
        sar=Fraction(1) if encoded_mjpeg else Fraction(str(stream['sample_aspect_ratio']).replace(':','/'))
    except (KeyError,ValueError,ZeroDivisionError):
        raise ValueError('unknown_sample_aspect_ratio') from None
    if sar<=0:raise ValueError('invalid_sample_aspect_ratio')
    expected={0:[65536,0,0,0,65536,0,0,0,1073741824],90:[0,-65536,0,65536,0,0,0,0,1073741824],-90:[0,65536,0,-65536,0,0,0,0,1073741824],270:[0,65536,0,-65536,0,0,0,0,1073741824],180:[-65536,0,0,0,-65536,0,0,0,1073741824],-180:[-65536,0,0,0,-65536,0,0,0,1073741824]}[rotation]
    for side in stream.get('side_data_list',[]):
        if side.get('side_data_type')=='Display Matrix':
            actual=[int(n) for line in side.get('displaymatrix','').strip().splitlines() for n in line.split(':',1)[-1].split()]
            if actual!=expected:raise ValueError('unsupported_reflection_shear')
    w,h=stream['width'],stream['height']
    if min(w,h)<=0 or maximum_side<16:raise ValueError('invalid_extent')
    oriented=(h,w) if rotation in (90,-90,270) else (w,h)
    display=(Fraction(h),w*sar) if rotation in (90,-90,270) else (w*sar,Fraction(h))
    scale=min(Fraction(1),Fraction(maximum_side)/max(display))
    ow,oh=[max(2,int(round(n*scale/2)*2)) for n in display]
    if sar==1:
        scale=min(1,maximum_side/max(oriented))
        ow,oh=[max(2,int(round(n*scale/2)*2)) for n in oriented]
    matrices={0:[[1,0,0],[0,1,0],[0,0,1]],90:[[0,1,0],[-1,0,w],[0,0,1]],-90:[[0,-1,h],[1,0,0],[0,0,1]],270:[[0,-1,h],[1,0,0],[0,0,1]],180:[[-1,0,w],[0,-1,h],[0,0,1]],-180:[[-1,0,w],[0,-1,h],[0,0,1]]}
    matrix=np.diag([ow/oriented[0],oh/oriented[1],1])@np.asarray(matrices[rotation])
    transform={0:'',90:'transpose=cclock,',-90:'transpose=clock,',270:'transpose=clock,',180:'hflip,vflip,',-180:'hflip,vflip,'}[rotation]
    result={'source':[w,h],'output':[ow,oh],'rotation':rotation,'rotation_convention':'counterclockwise display degrees','source_to_output':matrix.tolist(),'output_to_source':np.linalg.inv(matrix).tolist(),'coordinate_convention':'continuous image-edge pixels','sample_aspect_ratio':'1:1','oriented_extent':list(oriented),'fit_rounding':'nearest even dimension; explicit independent x/y scales'}
    if sar!=1:
        result.update(source_sample_aspect_ratio=f'{sar.numerator}:{sar.denominator}',display_extent=[str(n) for n in display])
    if encoded_mjpeg:
        result.update(source_sample_aspect_ratio=None,aspect_ratio_basis='encoded_pixel_grid_unspecified_mjpeg')
    return transform,ow,oh,result
