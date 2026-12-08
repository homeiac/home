"""Give Immich's serial recognition queue space to drain accepted detection jobs."""

import asyncio
import json
import time
from collections.abc import Callable


QUEUE_WATCH = r"""
import {createRequire} from 'node:module';
import {setTimeout} from 'node:timers/promises';
const require = createRequire('/usr/src/app/server/package.json');
const {Queue} = require('bullmq');
const {ConfigRepository} = await import('/usr/src/app/server/dist/repositories/config.repository.js');
const {QueueName, JobName} = await import('/usr/src/app/server/dist/enum.js');
const config = new ConfigRepository().getEnv().bull.config;
const queue = new Queue(QueueName.FacialRecognition, {...config,
  connection:{...config.connection, connectTimeout:3000, maxRetriesPerRequest:1, retryStrategy:()=>null}});
queue.on('error',()=>{});
try {
  for (let sample=0; sample<300; sample++) {
    const [active, waiting] = await Promise.all([queue.getActive(0, 7), queue.getWaitingCount()]);
    const blocking = active.some(job => job.name === JobName.FacialRecognitionQueueAll &&
      !job.data.force && Date.now() - job.processedOn >= 3000);
    console.log(JSON.stringify({blocking: blocking && waiting > 0, waiting}));
    await setTimeout(2000);
  }
} finally {await queue.close();}
"""


class RecognitionAdmission:
    """Delay new uploads briefly while native recognition is waiting to start."""

    def __init__(self, command: Callable[[str], list[str]]) -> None:
        self.command = command
        self.changed = asyncio.Event()
        self.observed = 0.0
        self.blocking = False
        self.waiting = 0
        self.deferred = 0
        self.expired = 0

    def status(self) -> dict:
        return {'available': time.monotonic() - self.observed < 8,
                'blocking': self.blocking, 'waiting': self.waiting,
                'deferred': self.deferred, 'expired': self.expired}

    @staticmethod
    def creates_frames(packets: list[dict]) -> bool:
        """Apply admission only to calls that can create thumbnails and detections."""
        return any(not packet.get('frame_asset') for packet in packets)

    async def wait_for_upload(self) -> None:
        deadline = time.monotonic() + 60
        if self.blocking and time.monotonic() - self.observed < 8:
            self.deferred += 1
        while self.blocking and time.monotonic() - self.observed < 8:
            left = deadline - time.monotonic()
            if left <= 0:
                self.expired += 1
                return
            self.changed.clear()
            try:
                await asyncio.wait_for(self.changed.wait(), min(left, 4))
            except TimeoutError:
                continue

    async def watch(self) -> None:
        """Read native BullMQ state over one bounded, reconnecting probe."""
        while True:
            process = None
            try:
                process = await asyncio.create_subprocess_exec(
                    *self.command('immich-server'), 'node', '--input-type=module', '-',
                    stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                process.stdin.write(QUEUE_WATCH.encode())
                await process.stdin.drain()
                process.stdin.close()
                while line := await asyncio.wait_for(process.stdout.readline(), timeout=15):
                    sample = json.loads(line)
                    self.blocking = sample['blocking'] is True
                    self.waiting = int(sample['waiting'])
                    self.observed = time.monotonic()
                    self.changed.set()
            except (OSError, TimeoutError, ValueError, KeyError) as error:
                print(json.dumps({'recognition_admission_observer': type(error).__name__}), flush=True)
            finally:
                if process is not None and process.returncode is None:
                    try:
                        process.kill()
                    except ProcessLookupError:
                        pass
                    await process.wait()
                self.observed = 0.0
                self.changed.set()
            await asyncio.sleep(2)
