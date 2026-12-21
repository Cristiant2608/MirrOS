import test from 'node:test';
import assert from 'node:assert/strict';
import {setImmediate as flush} from 'node:timers/promises';
import {previewOptions, streamPreview} from '../frontend/src/cameraPreview.mjs';

function png(w, h) {
  const bytes = new DataView(new ArrayBuffer(24));
  bytes.setUint32(0, 0x89504e47);
  bytes.setUint32(12, 0x49484452);
  bytes.setUint32(16, w);
  bytes.setUint32(20, h);
  return new Blob([bytes.buffer], {type:'image/png'});
}

test('Wi-Fi camera profiles scale the local preview proportionally without upscaling', async () => {
  assert.deepEqual(await previewOptions(png(1300, 2600), 'economy'), {resizeWidth:480, resizeHeight:960, resizeQuality:'low'});
  assert.deepEqual(await previewOptions(png(2600, 1300), 'balanced'), {resizeWidth:1568, resizeHeight:784, resizeQuality:'medium'});
  assert.equal((await previewOptions(png(1300, 2600), 'detail')).resizeHeight, 2160);
  assert.deepEqual(await previewOptions(png(640, 480), 'economy'), {});
  assert.deepEqual(await previewOptions(new Blob(['short'], {type:'image/png'})), {});
  assert.deepEqual(await previewOptions(new Blob(['jpeg'], {type:'image/jpeg'})), {});
});

for (const overlap of [true, false]) {
  test(`camera holds at most one prefetch and drops late bitmaps (overlap=${overlap})`, async () => {
    const controller = new AbortController();
    const draws = [], closed = [];
    let reads = 0, finish;
    const loop = streamPreview({
      signal: controller.signal, overlap,
      read: () => ++reads,
      decode: id => new Promise(resolve => { finish = () => resolve({id, close: () => closed.push(id)}); }),
      draw: bitmap => draws.push(bitmap.id),
    });
    await flush();
    assert.equal(reads, overlap ? 2 : 1);
    finish();
    await flush();
    assert.equal(reads, overlap ? 3 : 2);
    assert.deepEqual(draws, [1]);
    controller.abort();
    finish();
    await loop;
    assert.deepEqual(closed, [1, 2]);
    assert.deepEqual(draws, [1]);
  });
}

test('aborting a preview cancels its ongoing request and frees a bitmap on drawing failure', async () => {
  const controller = new AbortController();
  let reads = 0, aborted = false, closed = false;
  await streamPreview({
    signal:controller.signal, overlap:true,
    read: signal => ++reads === 1 ? 1 : new Promise((resolve, reject) => {
      signal.addEventListener('abort', () => { aborted = true; reject(signal.reason); }, {once:true});
    }),
    decode: () => ({close: () => { closed = true; }}),
    draw: () => { controller.abort(); throw Error('canvas detached'); },
  });
  assert.equal(aborted, true);
  assert.equal(closed, true);
});

test('adaptive Wi-Fi preview ignores spikes, reduces on sustained delay, recovers slowly', async () => {
  const {adaptivePreview} = await import('../frontend/src/cameraPreview.mjs');
  const adapt = adaptivePreview('balanced');
  for (const ms of [220, 230, 70, 250, 290]) assert.equal(adapt(ms), 'balanced');
  assert.equal(adapt(230), 'economy');
  for (let i = 0; i < 9; i++) assert.equal(adapt(90), 'economy');
  assert.equal(adapt(95), 'balanced');
  for (const quality of ['detail', 'economy']) {
    const fixed = adaptivePreview(quality);
    for (const ms of [500, 300, 200, 80]) assert.equal(fixed(ms), quality);
  }
});
