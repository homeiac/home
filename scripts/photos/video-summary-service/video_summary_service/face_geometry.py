"""Project an exact-frame native face box onto its visible image area."""
import math


def visible_box(face: dict, extent: list) -> list:
    """Clip edge-crossing boxes; reject mismatched sizes and invalid geometry."""
    box=face.get('box')
    if (face.get('image_size')!=extent or not isinstance(extent,list) or len(extent)!=2
            or any(type(v) not in (int,float) or not math.isfinite(v) or v<=0 for v in extent)
            or not isinstance(box,list) or len(box)!=4
            or any(type(v) not in (int,float) or not math.isfinite(v) for v in box)
            or not(box[0]<box[2] and box[1]<box[3])):
        raise ValueError('face_geometry_mismatch')
    clipped=[max(0,box[0]),max(0,box[1]),min(extent[0],box[2]),min(extent[1],box[3])]
    if not(clipped[0]<clipped[2] and clipped[1]<clipped[3]):
        raise ValueError('face_geometry_mismatch')
    return clipped
