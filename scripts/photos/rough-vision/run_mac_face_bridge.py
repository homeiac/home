"""Run a Darwin Daft client using the existing Immich sync pod for scoped auth."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import socketserver
import subprocess
import sys
import tempfile
import time
from threading import Thread

import daft

from query_video_example import remote
from start_handoff import ssh

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'knowledge-index'))
from cricket.immich_frames import request_batch
from cricket.mac_face_transport import BRIDGE_SOCKET, encode, receive

PREPARE = r'''
import json,os,pathlib,socket,stat
path=pathlib.Path('/run/household-video-face-mac/bridge.sock')
path.parent.mkdir(mode=0o700,exist_ok=True)
info=path.parent.stat()
if info.st_uid!=0 or info.st_mode & 0o077:raise ValueError('mac_face_socket_directory_not_private')
if path.exists():
 if not stat.S_ISSOCK(path.lstat().st_mode):raise ValueError('unexpected_mac_face_socket_type')
 with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as probe:
  try:probe.connect(str(path))
  except ConnectionRefusedError:path.unlink()
  else:raise ValueError('mac_face_tunnel_already_active')
print(json.dumps({'socket_ready':True}))
'''


@daft.func(return_dtype=daft.DataType.string())
def execute_batch(encoded: str) -> str:
    """Run the exact upload/read client stage on this Mac."""
    packets = json.loads(encoded)
    return json.dumps(request_batch(packets))


class BatchServer(socketserver.UnixStreamServer):
    """Accept independent Daft batches into a bounded executor."""

    def __init__(self, path: str, slots: int) -> None:
        super().__init__(path,Handler)
        self.slots = slots
        self.requests = ThreadPoolExecutor(max_workers=slots)
        self.recent = deque(maxlen=96)

    def process_request(self, request, client_address) -> None:
        self.requests.submit(self.run_request,request,client_address)

    def run_request(self, request, client_address) -> None:
        try:
            self.finish_request(request,client_address)
        finally:
            self.shutdown_request(request)

    def peak_overlap(self) -> int:
        points = sorted(point for start,finish in self.recent.copy()
                        for point in ((start,1),(finish,-1)))
        peak = active = 0
        for _,delta in points:
            active += delta
            peak = max(peak,active)
        return peak

    def server_close(self) -> None:
        super().server_close()
        self.requests.shutdown(wait=True)


class Handler(socketserver.StreamRequestHandler):
    """Only accept the bounded face RPC on the private forwarded socket."""

    def handle(self) -> None:
        self.connection.settimeout(45)
        try:
            if not self.rfile.peek(1):
                return
            packet = receive(self.rfile)
            if packet == {'ping':True}:
                self.wfile.write(encode({'platform':sys.platform,'engine':'Daft','ok':True,
                                         'slots':self.server.slots,
                                         'peak_overlap':self.server.peak_overlap()}))
                return
            packets = packet['packets']
            if not isinstance(packets,list) or not 1 <= len(packets) <= 12:
                raise ValueError('invalid_mac_face_batch')
            started = time.monotonic()
            frame = daft.from_pylist([{'batch':json.dumps(packets)}])
            receipt, = frame.select(execute_batch(frame['batch']).alias('frames')).to_arrow().to_pylist()
            response = {'platform':sys.platform,'engine':'Daft','ok':True,
                        'frames':json.loads(receipt['frames'])}
            self.wfile.write(encode(response))
            self.server.recent.append((started,time.monotonic()))
        except (OSError,ValueError,RuntimeError,KeyError) as error:
            try:
                self.wfile.write(encode({'ok':False,'error':type(error).__name__}))
            except OSError:
                pass


def main() -> None:
    """Keep the reverse forwarding session tied to launchd supervision."""
    if sys.platform != 'darwin':
        raise ValueError('mac_runtime_required')
    slots = int(os.environ.get('FACE_MAC_BATCH_SLOTS','1'))
    if not 1 <= slots <= 4:
        raise ValueError('invalid_mac_batch_slots')
    remote('pumped-piglet',PREPARE,{})
    with tempfile.TemporaryDirectory(prefix='fd-',dir='/private/tmp') as directory:
        local = str(Path(directory)/'bridge.sock')
        with BatchServer(local,slots) as server:
            thread = Thread(target=server.serve_forever,daemon=True)
            thread.start()
            command = ssh('pumped-piglet')
            command[1:1] = ['-o','ExitOnForwardFailure=yes','-o','ServerAliveInterval=15',
                            '-o','ServerAliveCountMax=3','-N','-R',BRIDGE_SOCKET+':'+local]
            try:
                subprocess.run(command,check=True)
            finally:
                server.shutdown()


if __name__ == '__main__':
    main()
