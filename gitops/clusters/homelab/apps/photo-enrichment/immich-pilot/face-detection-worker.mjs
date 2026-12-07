// One additional native detection slot. Pin the runtime contract to the tested image.
import {createRequire} from 'node:module';
import {rm, writeFile} from 'node:fs/promises';

const root = '/usr/src/app/server';
const require = createRequire(`${root}/package.json`);
if (require(`${root}/package.json`).version !== '3.4.2') {
  throw new Error('Unqualified Immich detection worker version');
}

const {NestFactory} = require('@nestjs/core');
const {Queue, Worker} = require('bullmq');
const immich = (name) => import(`${root}/dist/${name}.js`);
const {MicroservicesModule} = await immich('app.module');
const {QueueName} = await immich('enum');
const {services} = await immich('services/index');
const {ConfigRepository} = await immich('repositories/config.repository');
const {EventRepository} = await immich('repositories/event.repository');
const {JobRepository} = await immich('repositories/job.repository');
const {MachineLearningRepository} = await immich('repositories/machine-learning.repository');
const {SystemConfigService} = await immich('services/system-config.service');

// Skip server bootstrap in this process. Register the real job handler and
// hooks below without starting any other queue or scheduled task.
MicroservicesModule.prototype.onModuleInit = async function () {};
MicroservicesModule.prototype.onModuleDestroy = async function () {};
const app = await NestFactory.createApplicationContext(MicroservicesModule, {logger: false, abortOnError: false});
const redis = app.get(ConfigRepository).getEnv().bull.config;
const queue = new Queue(QueueName.FaceDetection, redis);
const events = app.get(EventRepository);
const ml = app.get(MachineLearningRepository);
const readiness = '/tmp/immich-detection-ready';
let worker;
try {
  const config = await app.get(SystemConfigService).getAdminConfig();
  if (config.job.faceDetection.concurrency !== 2 || !config.machineLearning.facialRecognition.enabled) {
    throw new Error('Expected two enabled production detection slots');
  }
  if (await queue.isPaused() || (await queue.getGlobalConcurrency()) !== null) {
    throw new Error('Detection queue is paused or globally limited');
  }
  app.get(JobRepository).setup(services);
  events.setup({services});
  ml.setup(config.machineLearning);
  const stop = new Promise(resolve => {
    process.once('SIGINT', resolve);
    process.once('SIGTERM', resolve);
  });
  worker = new Worker(QueueName.FaceDetection,
    job => events.emit('JobRun', QueueName.FaceDetection, job),
    {...redis, concurrency: 1, autorun: false, name: 'immich-face-detection-extra'});
  worker.on('error', error => console.error(JSON.stringify({workerError: error.name})));
  await worker.waitUntilReady();
  const running = worker.run();
  await writeFile(readiness, 'ready\n');
  console.log(JSON.stringify({queue: QueueName.FaceDetection, slots: 1, state: 'ready'}));
  await Promise.race([running, stop]);
} finally {
  await rm(readiness, {force: true});
  await worker?.close();
  await queue.close();
  ml.teardown();
  await app.close();
}
