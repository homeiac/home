"""Strict native clock fallback for headers with no positive video extent."""
from fractions import Fraction
import json
from pathlib import Path
import subprocess


def stream_clock(source: Path, ffprobe: Path) -> tuple[int, Fraction, Fraction]:
    """Keep positive native extents; otherwise derive from every decoded frame.

    Explicit FFmpeg genpts reconstructs presentation timestamps from packet
    timing. A missing duration, decode error or nonmonotonic sequence holds the
    source. Catalog duration and frame-rate estimates are never used.
    """
    def probe(arguments):
        result=subprocess.run([str(ffprobe),'-v','error','-threads','1',*arguments,
            '-of','json',str(source)],text=True,capture_output=True,timeout=20)
        if result.returncode or result.stderr.strip():raise ValueError('stream_clock_decode_error')
        return json.loads(result.stdout)
    info=probe(['-select_streams','v:0','-show_entries','stream=start_pts,duration_ts,time_base'])['streams'][0]
    origin=int(info['start_pts']);tb=Fraction(info['time_base'])
    if tb<=0:raise ValueError('Unresolved video stream extent')
    ticks=int(info.get('duration_ts',0))
    if ticks>0:return origin,tb,ticks*tb
    frames=probe(['-fflags','+genpts','-select_streams','v:0','-show_frames',
        '-show_entries','frame=pts,duration,pkt_duration'])['frames']
    previous=None;end=origin
    for frame in frames:
        pts=frame.get('pts');duration=int(frame.get('duration',frame.get('pkt_duration',0)))
        if (type(pts) is not int or duration<=0 or pts<origin
                or previous is not None and pts<=previous):
            raise ValueError('Unresolved decoded presentation clock')
        previous=pts;end=max(end,pts+duration)
    if not frames or end<=origin:raise ValueError('Unresolved video stream extent')
    return origin,tb,(end-origin)*tb
