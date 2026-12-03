"""Daft GPU video decoding into retained, timestamp-bound indexing frames."""
import base64
from fractions import Fraction
import hashlib
import io
import json
import os
import socket
from pathlib import Path

import daft


@daft.cls(gpus=1)
class GpuVideoFrames:
    """Require an allocated GPU and actual NVDEC; unsupported codecs fail visibly."""

    def __init__(self):
        import av
        from av.codec.hwaccel import HWAccel
        if not os.environ.get('CUDA_VISIBLE_DEVICES'):
            raise RuntimeError('gpu_allocation_missing')
        self.av=av
        self.accel=HWAccel(device_type='cuda',device='0',allow_software_fallback=False)

    @daft.method(return_dtype=daft.DataType.string())
    def extract(self, spec_json: str) -> str:
        """Keep codec keyframes and interval samples without any model inference."""
        import ray
        from PIL import Image
        from display_geometry import geometry

        spec=json.loads(spec_json)
        source=Path(spec['worker_source'])
        if not source.resolve().is_relative_to(Path('/external/gphotos').resolve()):
            raise ValueError('source_mount_scope')
        with source.open('rb') as handle:
            if hashlib.file_digest(handle,'sha256').hexdigest()!=spec['source_sha256']:
                raise ValueError('source_bytes_changed')
        identity=source.stat()
        _,width,height,proof=geometry(spec['metadata'],960)
        origin=Fraction(spec['origin_pts'])*Fraction(spec['time_base'])
        interval=Fraction(1,8)
        selected=[];previous=None;decoded=0;missing_pts=0
        with self.av.open(str(source),hwaccel=self.accel) as container:
            stream=container.streams.video[0]
            key_packets=set()
            def frames():
                for packet in container.demux(stream):
                    if packet.is_keyframe and packet.pts is not None:key_packets.add(packet.pts)
                    yield from packet.decode()
            for frame in frames():
                decoded+=1
                if stream.codec_context.is_hwaccel is not True:
                    raise RuntimeError('software_decode_forbidden')
                if frame.pts is None:
                    missing_pts+=1;continue
                when=Fraction(frame.pts)*Fraction(frame.time_base)-origin
                if when<0 or when>=Fraction(spec['duration']):continue
                sampled=previous is None or when-previous>=interval
                key_frame=frame.pts in key_packets
                if not sampled and not key_frame:continue
                image=frame.to_image()
                source_size=tuple(proof['source']);cropped=tuple(proof.get('cropped_extent',proof['source']))
                if image.size==source_size and 'source_crop' in proof:
                    crop=proof['source_crop']
                    image=image.crop((crop['left'],crop['top'],source_size[0]-crop['right'],source_size[1]-crop['bottom']))
                elif image.size!=cropped:
                    raise ValueError('unqualified_decoder_crop_geometry')
                rotate={90:Image.Transpose.ROTATE_90,-90:Image.Transpose.ROTATE_270,
                        270:Image.Transpose.ROTATE_270,180:Image.Transpose.ROTATE_180,-180:Image.Transpose.ROTATE_180}
                if proof['rotation'] in rotate:image=image.transpose(rotate[proof['rotation']])
                image=image.resize((width,height),Image.Resampling.BICUBIC)
                target=io.BytesIO();image.save(target,format='JPEG',quality=75);raw=target.getvalue()
                selected.append({'pts':frame.pts,'time_base':str(frame.time_base),'time':str(when),
                    'is_key_frame':key_frame,'interval_sample':sampled,
                    'sha256':hashlib.sha256(raw).hexdigest(),'jpeg':base64.b64encode(raw).decode()})
                if sampled:previous=when
            if not selected:raise ValueError('no_timestamped_frames')
            after=source.stat()
            if (after.st_size,after.st_mtime_ns)!=(identity.st_size,identity.st_mtime_ns):
                raise ValueError('source_changed_during_decode')
            return json.dumps({'frames':selected,'decoded_frames':decoded,'missing_pts':missing_pts,
                'codec':stream.codec_context.name,'hardware_decode':stream.codec_context.is_hwaccel,
                'backend':'cuda-nvdec','software_fallback':False,'geometry':proof,
                'executor':socket.gethostname(),'ray_node_id':ray.get_runtime_context().get_node_id(),
                'cuda_visible_devices':os.environ['CUDA_VISIBLE_DEVICES'],'av':self.av.__version__,
                'source_sha256':spec['source_sha256'],'keyframe_basis':'demux_packet_key_flag_and_pts','model_calls':0})
