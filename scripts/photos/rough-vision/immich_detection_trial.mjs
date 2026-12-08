// Run one short-lived worker through Immich v3.4.2's native face detection handler.
import {createRequire} from 'node:module';
import {setTimeout as sleep} from 'node:timers/promises';

const root = '/usr/src/app/server';
const require = createRequire(`${root}/package.json`);
const installed = require(`${root}/package.json`).version;
if (installed !== '3.4.2') throw new Error(`Unqualified Immich version ${installed}`);

const {NestFactory} = require('@nestjs/core');
const {Queue, Worker} = require('bullmq');
const fromImmich = (name) => import(`${root}/dist/${name}.js`);
const {MicroservicesModule} = await fromImmich('app.module');
const {QueueName} = await fromImmich('enum');
const {services} = await fromImmich('services/index');
const {ConfigRepository} = await fromImmich('repositories/config.repository');
const {EventRepository} = await fromImmich('repositories/event.repository');
const {JobRepository} = await fromImmich('repositories/job.repository');
const {MachineLearningRepository} = await fromImmich('repositories/machine-learning.repository');
const {SystemConfigService} = await fromImmich('services/system-config.service');

// This isolated process initializes dependency injection without the normal
// server bootstrap, which would start every queue and recurring job.
MicroservicesModule.prototype.onModuleInit = async function () {};
MicroservicesModule.prototype.onModuleDestroy = async function () {};
const startupDeadline = setTimeout(() => {
  console.error('Detection trial startup exceeded 20 seconds');
  process.exit(1);
}, 20_000).unref();
const app = await NestFactory.createApplicationContext(MicroservicesModule, {logger: false, abortOnError: false});
const env = app.get(ConfigRepository).getEnv();
const config = await app.get(SystemConfigService).getAdminConfig();
if (config.job.faceDetection.concurrency !== 2 || !config.machineLearning.facialRecognition.enabled) {
  throw new Error('Expected two enabled production detection slots');
}
const queue = new Queue(QueueName.FaceDetection, env.bull.config);
const events = app.get(EventRepository);
app.get(JobRepository).setup(services);
events.setup({services});
const ml = app.get(MachineLearningRepository);
ml.setup(config.machineLearning);

let worker;
try {
  await queue.waitUntilReady();
  if (await queue.isPaused() || (await queue.getGlobalConcurrency()) !== null) {
    throw new Error('Detection queue is paused or has a global concurrency limit');
  }
  clearTimeout(startupDeadline);
  if (options.seconds === 0) {
    console.log(JSON.stringify({preflight: true, installed, configuredSlots: 2}));
  } else {
    let completed = 0;
    let failed = 0;
    let nativeErrors = 0;
    let peakActive = 0;
    let samplesAtThree = 0;
    const emit = events.emit.bind(events);
    events.emit = async (name, ...args) => {
      if (name === 'JobError') nativeErrors++;
      return emit(name, ...args);
    };
    worker = new Worker(QueueName.FaceDetection, async job => {
      const active = await queue.getActiveCount().catch(() => 0);
      peakActive = Math.max(peakActive, active);
      samplesAtThree += Number(active === 3);
      await events.emit('JobRun', QueueName.FaceDetection, job);
    }, {...env.bull.config, autorun: false, concurrency: 1, name: 'retained-frame-detection-trial'});
    worker.on('completed', () => completed++);
    worker.on('failed', () => failed++);
    worker.on('error', () => failed++);
    await worker.waitUntilReady();
    const started = Date.now() / 1000;
    const run = worker.run();
    console.log(JSON.stringify({started, configuredSlots: 2, additionalSlots: 1, seconds: options.seconds}));
    await sleep(options.seconds * 1000);
    // Close stops new claims and waits for the one existing claim to finish.
    const stoppedAdmitting = Date.now() / 1000;
    await worker.close();
    await run;
    console.log(JSON.stringify({started, stoppedAdmitting, completed, failed, nativeErrors, peakActive, samplesAtThree}));
  }
} finally {
  await worker?.close();
  await queue.close();
  ml.teardown();
  await app.close();
}
