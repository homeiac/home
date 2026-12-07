"""Route native Daft bridge batches to the next available, attested client.

The socket queues transient client calls only. The existing dispatcher owns
source attempts, checkpoints, recognition and PostgreSQL publication.
"""
from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass
import json
import os
from pathlib import Path
import socket
import sys
import time

SOCKET = Path(os.environ.get('FACE_AVAILABLE_SOCKET', '/run/household-face-bridge-fleet/dispatch.sock'))
LIMIT = 16 * 1024 * 1024
ROUTES = {
    'piglet': ('immich-sync', None),
    'still-fawn': ('deploy/immich-face-bridge-still-fawn', 'k3s-vm-still-fawn'),
    'pve': ('deploy/immich-face-bridge-pve', 'k3s-vm-pve'),
    'mac': (None, None),
    'fun-bedbug': (os.environ.get('FACE_FUN_BEDBUG_TARGET', 'pod/face-capacity-client-canary'),
                   'k3s-vm-fun-bedbug'),
}


def encode(value: dict) -> bytes:
    raw = json.dumps(value, separators=(',', ':')).encode()
    if len(raw) >= LIMIT:
        raise ValueError('face_fleet_message_size')
    return raw + b'\n'


def exchange(packets: list[dict]) -> list[dict] | None:
    """Fall back only when no broker accepted the request."""
    try:
        payload = encode({'packets': packets})
    except ValueError:
        return None
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(200)
        try:
            client.connect(str(SOCKET))
        except (FileNotFoundError, ConnectionRefusedError):
            return None
        client.sendall(payload)
        with client.makefile('rb') as stream:
            raw = stream.readline(LIMIT)
        if not raw.endswith(b'\n'):
            raise RuntimeError('face_fleet_outcome_unknown')
        response = json.loads(raw)
        if not response['ok']:
            raise RuntimeError(response['error'])
        return response['frames']


def kubectl(target: str) -> list[str]:
    return ['/var/lib/household-video/kubectl', '--kubeconfig', '/var/lib/household-video/kubeconfig',
            '-n', 'immich-pilot', 'exec', '-i', target if '/' in target else 'deploy/'+target, '--']


def request(route: str, packets: list[dict]) -> list[dict]:
    """Run the existing Immich adapter and keep its real destination in the receipt."""
    from cricket import immich_frames
    target, node = ROUTES[route]
    if route == 'mac':
        from cricket.mac_face_transport import request_mac
        values = request_mac(packets)
    else:
        values = immich_frames.request_batch(packets, target)
    if node and any(value.get('node') != node for value in values):
        raise ValueError('face_fleet_wrong_node')
    if len(values) != len(packets):
        raise ValueError('face_fleet_incomplete_reply')
    return [{**row, 'bridge': route} for row in values]


@dataclass
class Work:
    packets: list[dict]
    result: asyncio.Future


class Fleet:
    def __init__(self, slots: dict[str, int], execute=request, admission: RecognitionAdmission | None = None):
        self.slots = slots
        self.execute = execute
        self.admission = admission
        self.pending = asyncio.Queue(maxsize=16)
        self.completed = dict.fromkeys(slots, 0)
        self.errors = dict.fromkeys(slots, 0)

    async def consume(self, route: str) -> None:
        while True:
            work = await self.pending.get()
            try:
                values = await asyncio.to_thread(self.execute, route, work.packets)
            except Exception as error:
                self.errors[route] += 1
                work.result.set_result({'ok': False, 'error': 'face_fleet_' + type(error).__name__})
                await asyncio.sleep(1)
            else:
                self.completed[route] += len(values)
                work.result.set_result({'ok': True, 'frames': values})
            finally:
                self.pending.task_done()

    async def handle(self, stream: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            raw = await asyncio.wait_for(stream.readline(), timeout=20)
            if not raw.endswith(b'\n') or len(raw) >= LIMIT:
                raise ValueError('face_fleet_message_size')
            payload = json.loads(raw)
            if payload == {'ping': True}:
                response = {'ok': True, 'slots': self.slots, 'client_frames': self.completed,
                            'errors': self.errors, 'fun_target': ROUTES['fun-bedbug'][0]}
                if self.admission is not None:
                    response['recognition_admission'] = self.admission.status()
            else:
                packets = payload['packets']
                if not isinstance(packets, list) or not 1 <= len(packets) <= 12:
                    raise ValueError('face_fleet_batch_size')
                if self.admission is not None and self.admission.creates_frames(packets):
                    await self.admission.wait_for_upload()
                result = asyncio.get_running_loop().create_future()
                self.pending.put_nowait(Work(packets, result))
                response = await result
            writer.write(encode(response))
            await writer.drain()
        except (ValueError, KeyError, OSError, TimeoutError, asyncio.QueueFull):
            writer.write(encode({'ok': False, 'error': 'face_fleet_invalid_or_full'}))
        finally:
            writer.close()
            await writer.wait_closed()

    async def serve(self, publish: Path | None = None, metrics: Path | None = None) -> None:
        from cricket import immich_frames
        immich_frames.kubectl = kubectl
        SOCKET.parent.mkdir(mode=0o700, exist_ok=True)
        if SOCKET.parent.stat().st_uid != os.getuid() or SOCKET.parent.stat().st_mode & 0o077:
            raise ValueError('face_fleet_socket_directory_not_private')
        if SOCKET.exists():
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
                try:
                    probe.connect(str(SOCKET))
                except ConnectionRefusedError:
                    SOCKET.unlink()
                else:
                    raise ValueError('face_fleet_already_listening')
        async with asyncio.TaskGroup() as group:
            if self.admission is not None:
                group.create_task(self.admission.watch())
            if metrics is not None:
                group.create_task(FunBedbugMetrics(metrics).report())
            for route, count in self.slots.items():
                for _ in range(count):
                    group.create_task(self.consume(route))
            server = await asyncio.start_unix_server(self.handle, str(SOCKET), limit=LIMIT)
            async with server:
                if publish is not None:
                    # Open connections still belong to the previous listener.
                    SOCKET.replace(publish)
                await server.serve_forever()


class FunBedbugMetrics:
    """Publish only committed, current-source receipts for the existing Grafana panels."""

    def __init__(self, path: Path):
        self.path = path
        self.db = None

    def sample(self) -> None:
        if self.db is None:
            sys.path.insert(0, '/var/lib/household-video/coordinator-v1/pg-client/current')
            import psycopg
            os.environ['PGSERVICEFILE'] = '/etc/photo-enrichment/pg_service.conf'
            os.environ['PGPASSFILE'] = '/etc/photo-enrichment/pgpass'
            self.db = psycopg.connect(service='photo_pipeline', connect_timeout=8, autocommit=True)
        now = time.time()
        with self.db.transaction():
            self.db.execute('SET TRANSACTION READ ONLY')
            self.db.execute("SET LOCAL statement_timeout='8s'")
            saved, recent = self.db.execute("""
                SELECT count(DISTINCT (r.asset,r.sample_id)),
                       count(DISTINCT (r.asset,r.sample_id)) FILTER (WHERE r.observed>%s)
                FROM public.household_video_face_observer r
                JOIN household_video_index.partition_data c ON c.asset=r.asset AND c.source_version=r.source_sha256
                JOIN household_video_index.frame_data f ON f.asset=r.asset AND f.sample=r.sample_id
                WHERE r.bridge='fun-bedbug' AND r.complete AND r.observed<=%s
            """, (now-900, now)).fetchone()
        labels = '{backend="fun-bedbug"}'
        temporary = self.path.with_suffix('.tmp')
        temporary.write_text(f'video_face_backfill_saved_by_bridge{labels} {saved}\n'
                             f'video_face_backfill_saved_per_minute_by_bridge{labels} {recent/15}\n')
        temporary.chmod(0o644)
        temporary.replace(self.path)

    async def report(self) -> None:
        while True:
            try:
                await asyncio.to_thread(self.sample)
            except Exception as error:
                self.path.unlink(missing_ok=True)
                if self.db is not None:
                    self.db.close()
                    self.db = None
                print(json.dumps({'face_bridge_observer_error': type(error).__name__}), flush=True)
            await asyncio.sleep(60)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--slots', required=True, help='JSON map of attested client route to request concurrency')
    parser.add_argument('--publish', type=Path, help='Atomically advertise the ready socket at this path')
    parser.add_argument('--metrics', type=Path, help='Textfile output for committed Fun-Bedbug saves')
    parser.add_argument('--recognition-admission', action='store_true',
                        help='Give native recognition a bounded opportunity to drain before new uploads')
    args = parser.parse_args()
    if args.publish and (args.publish.parent != SOCKET.parent or args.publish == SOCKET):
        parser.error('published socket must be a different entry inside the same private directory')
    slots = json.loads(args.slots)
    if not slots or slots.keys() - ROUTES.keys() or any(type(n) is not int or not 1 <= n <= 4
                                                        for n in slots.values()):
        parser.error('slots must name known routes with 1–4 concurrent calls each')
    os.umask(0o077)
    admission = None
    if args.recognition_admission:
        from face_recognition_admission import RecognitionAdmission
        admission = RecognitionAdmission(kubectl)
    asyncio.run(Fleet(slots, admission=admission).serve(args.publish, args.metrics))


if __name__ == '__main__':
    main()
