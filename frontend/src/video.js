import {iosScrcpyHevcDimensions} from '../../src/mirros/assets/hevc_dimensions.js';
import {frameRotation} from './orientation.js';
import {PacketAssembler} from './packets.mjs';
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
function* latestPacket(packets) {
  let latest;
  for (const packet of packets) latest = packet;
  if (latest) yield latest;
}
const DET_H = 344;
const RVRA_TIERS = [
  [720, 1280],
  [1088, 1920],
  [1170, 2532],
  [1280, 720],
  [1920, 1088],
  [2532, 1170],
];
let detCanvas = null, detCtx = null;
export function detectContentCrop(frame, fw, fh, scratch) {
  if (!fw || !fh || typeof document === 'undefined') return {srcW: fw, srcH: fh};
  let canvasNode = scratch ? scratch.canvas : detCanvas;
  let ctx = scratch ? scratch.ctx : detCtx;
  if (!canvasNode) {
    canvasNode = document.createElement?.('canvas') || null;
    ctx = canvasNode?.getContext?.('2d', {willReadFrequently: true}) || null;
    if (scratch) { scratch.canvas = canvasNode; scratch.ctx = ctx; }
    else { detCanvas = canvasNode; detCtx = ctx; }
  }
  if (!ctx) return {srcW: fw, srcH: fh};
  const DW = Math.max(8, Math.round(DET_H * fw / fh));
  if (canvasNode.width !== DW) canvasNode.width = DW;
  if (canvasNode.height !== DET_H) canvasNode.height = DET_H;
  try {
    ctx.drawImage(frame.bitmap || frame, 0, 0, DW, DET_H);
    const d = ctx.getImageData(0, 0, DW, DET_H)?.data;
    if (!d || d.length < DW * DET_H * 4) return {srcW: fw, srcH: fh};
    // Match both full-range Y=128 (~128) and limited-range BT.601/BT.709 Y=128 (~139 on VAAPI/Mesa).
    const isNeutralPadding = (x, y) => {
      const i = (y * DW + x) * 4;
      const r = d[i], g = d[i + 1], b = d[i + 2];
      return r >= 120 && r <= 146 && Math.abs(r - g) <= 4 && Math.abs(g - b) <= 4 && Math.abs(r - b) <= 4;
    };
    const sampleH = Math.max(8, Math.floor(DET_H * 0.45));
    const sampleW = Math.max(8, Math.floor(DW * 0.45));
    let cr = 0;
    for (let x = 0; x < DW; x++) {
      let g = 0, n = 0;
      for (let y = 0; y < sampleH; y += 2) { n++; if (isNeutralPadding(x, y)) g++; }
      if (g / n < 0.75) cr = x;
    }
    let cb = 0;
    for (let y = 0; y < DET_H; y++) {
      let g = 0, n = 0;
      for (let x = 0; x < sampleW; x += 2) { n++; if (isNeutralPadding(x, y)) g++; }
      if (g / n < 0.75) cb = y;
    }
    const cw = Math.round(((cr + 1) / DW) * fw);
    const ch = Math.round(((cb + 1) / DET_H) * fh);
    for (const [tw, th] of RVRA_TIERS) {
      if (tw < fw && th < fh && Math.abs(cw - tw) <= 28 && Math.abs(ch - th) <= 28) {
        return {srcW: tw, srcH: th};
      }
    }
    if (cw > fw * 0.2 && cw < fw * 0.96 && ch > fh * 0.2 && ch < fh * 0.96) {
      return {srcW: cw, srcH: ch};
    }
  } catch {}
  return {srcW: fw, srcH: fh};
}
const CROP_RECHECK_MS = 750;
const LATENCY_SAMPLE_CAPACITY = 60;
const STALL_THRESHOLD_MS = 250;
const STALE_QUEUE_WIFI_MS = 250;
const STALE_QUEUE_USB_MS = 500;
const PLI_COOLDOWN_MS = 800;
export function decodeYuvFramePacket(packet, VideoFrameCtor = globalThis.VideoFrame) {
  if (!(packet instanceof Uint8Array) || packet.byteLength < 12 || typeof VideoFrameCtor !== 'function') return null;
  const view = new DataView(packet.buffer, packet.byteOffset, packet.byteLength);
  const width = view.getUint16(0, false);
  const height = view.getUint16(2, false);
  if (width < 2 || height < 2 || (width & 1) !== 0 || (height & 1) !== 0) return null;
  const expected = 12 + width * height + (width >> 1) * (height >> 1) * 2;
  if (packet.byteLength !== expected) return null;
  const timestampUs = typeof view.getBigUint64 === 'function'
    ? Number(view.getBigUint64(4, false))
    : view.getUint32(4, false) * 0x100000000 + view.getUint32(8, false);
  return new VideoFrameCtor(packet.subarray(12), {
    format: 'I420',
    codedWidth: width,
    codedHeight: height,
    timestamp: timestampUs,
  });
}
export function startVideo(canvas, {onFrame, onStatus, onDimensions, onRotation = () => {}, onMode = () => {}, onMetrics = null, quality = 'balanced', forceSoftware = false, wireless = false, isMinimized = () => false}) {
  const abort = new AbortController();
  let decoder, pending, pendingEnqueuedAt = null, lastFrame, raf, renderTimer = null, disposed = false, frames = 0, errors = 0, software = forceSoftware, yuvAvailable = true, orientation = 'portrait', rotation = 0, manualAngle = null, lockW = 0, lockH = 0;
  let cropCache = {fw: 0, fh: 0, srcW: 0, srcH: 0, checkedAt: -Infinity};
  const cropScratch = {canvas: null, ctx: null};
  const latencySamples = new Array(LATENCY_SAMPLE_CAPACITY);
  let latencyCount = 0, latencyCursor = 0, stalls250ms = 0, droppedFrames = 0, lastRenderedAt = null;
  const decodeSubmittedAt = new Map();
  let queueNonEmptySince = null;
  const nowMs = () => (typeof performance !== 'undefined' ? performance.now() : Date.now());
  const recordLatency = ms => {
    latencySamples[latencyCursor] = Math.max(0, ms);
    latencyCursor = (latencyCursor + 1) % LATENCY_SAMPLE_CAPACITY;
    if (latencyCount < LATENCY_SAMPLE_CAPACITY) latencyCount++;
  };
  const getMetrics = () => {
    let p95LatencyMs = null;
    if (latencyCount > 0) {
      const sorted = latencySamples.slice(0, latencyCount).sort((a, b) => a - b);
      const idx = Math.min(sorted.length - 1, Math.ceil(sorted.length * 0.95) - 1);
      p95LatencyMs = Math.round(sorted[idx]);
    }
    return {p95LatencyMs, stalls250ms, droppedFrames};
  };
  const emitMetrics = () => {
    if (typeof onMetrics === 'function') onMetrics(getMetrics());
  };
  const context = canvas.getContext('2d', {alpha: false});
  const draw = frame => {
    const fw = frame.displayWidth, fh = frame.displayHeight;
    const angle = manualAngle ?? frameRotation(orientation, fw, fh);
    if (rotation !== angle) { onRotation(angle); rotation = angle; cropCache.checkedAt = -Infinity; }
    const sideways = Math.abs(angle) === 90;
    const targetW = sideways ? fh : fw, targetH = sideways ? fw : fh;
    if ((targetW > targetH) !== (lockW > lockH)) { lockW = 0; lockH = 0; }
    if (targetW > lockW || targetH > lockH) {
      lockW = Math.max(lockW, targetW);
      lockH = Math.max(lockH, targetH);
    }
    const width = lockW || targetW, height = lockH || targetH;
    if (canvas.width !== width || canvas.height !== height) { canvas.width = width; canvas.height = height; onDimensions({width, height}); }
    const now = nowMs();
    if (cropCache.fw !== fw || cropCache.fh !== fh || now - cropCache.checkedAt >= CROP_RECHECK_MS) {
      const detected = detectContentCrop(frame, fw, fh, cropScratch);
      cropCache = {fw, fh, srcW: detected.srcW, srcH: detected.srcH, checkedAt: now};
    }
    const {srcW, srcH} = cropCache;
    const fpW = sideways ? height : width, fpH = sideways ? width : height;
    const source = frame.bitmap || frame;
    if (angle === 0 && srcW === fw && srcH === fh && fpW === fw && fpH === fh) {
      context.drawImage(source, 0, 0, fw, fh);
    } else {
      context.setTransform(1, 0, 0, 1, 0, 0);
      context.translate(width / 2, height / 2);
      context.rotate(angle * Math.PI / 180);
      if (srcW !== fw || srcH !== fh || fpW !== fw || fpH !== fh) {
        context.drawImage(source, 0, 0, srcW, srcH, -fpW / 2, -fpH / 2, fpW, fpH);
      } else {
        context.drawImage(source, -fw / 2, -fh / 2, fw, fh);
      }
      context.setTransform(1, 0, 0, 1, 0, 0);
    }
  };
  const render = () => {
    if (raf) {
      if (typeof cancelAnimationFrame === 'function') cancelAnimationFrame(raf);
      raf = null;
    }
    if (renderTimer) { clearTimeout(renderTimer); renderTimer = null; }
    const frame = pending; pending = null;
    const enqueuedAt = pendingEnqueuedAt; pendingEnqueuedAt = null;
    if (!frame || disposed) { frame?.close(); return; }
    try {
      draw(frame);
      const renderedAt = nowMs();
      const frameLatency = enqueuedAt != null ? Math.max(0, renderedAt - enqueuedAt) : null;
      if (frameLatency != null) recordLatency(frameLatency);
      // iOS CoreDevice HEVC is event-driven (VFR): idle gaps between static
      // screen updates are normal and must not be counted as connection stalls.
      // Only count actual decode-to-render stalls (> 250ms) while active.
      if (!isMinimized() && frameLatency != null && frameLatency > STALL_THRESHOLD_MS) {
        stalls250ms++;
      }
      errors = 0;
      frames++; onFrame(frames);
      emitMetrics();
    } finally { lastFrame?.close(); lastFrame = frame; }
  };
  // HEVC deltas depend on earlier frames. Keep decoding, but coalesce
  // canvas work while hidden and flush the most recent image on restore.
  const output = (frame, submittedAt = null) => {
    if (disposed) { frame.close(); return; }
    const now = nowMs();
    let enqueuedAt = submittedAt;
    if (enqueuedAt == null && frame?.timestamp != null && decodeSubmittedAt.has(frame.timestamp)) {
      enqueuedAt = decodeSubmittedAt.get(frame.timestamp);
      for (const ts of decodeSubmittedAt.keys()) {
        decodeSubmittedAt.delete(ts);
        if (ts === frame.timestamp) break;
      }
    }
    if (!decoder || decoder.decodeQueueSize === 0) queueNonEmptySince = null;
    if (pending) {
      droppedFrames++;
      pending.close();
    }
    pending = frame;
    pendingEnqueuedAt = enqueuedAt ?? now;
    if (isMinimized()) {
      if (!raf && !renderTimer) renderTimer = setTimeout(render, 500);
      return;
    }
    if (!raf && !renderTimer) {
      if (typeof requestAnimationFrame === 'function') {
        raf = requestAnimationFrame(render);
      }
      renderTimer = setTimeout(render, 32);
    }
  };
  async function run() {
    while (!disposed) {
      let reader;
      try {
        if (software) {
          onMode('software');
          onStatus('Conectando video compatible…');
          let response = null;
          let usingYuv = false;
          if (typeof VideoFrame === 'function' && yuvAvailable) {
            const yuvResponse = await fetch(`/frames.yuv?quality=${encodeURIComponent(quality)}`, {signal: abort.signal, cache: 'no-store'});
            if (yuvResponse.ok) {
              response = yuvResponse;
              usingYuv = true;
            } else {
              yuvAvailable = false;
              yuvResponse.body?.cancel?.().catch?.(() => {});
            }
          }
          if (!response) {
            response = await fetch(`/frames.bin?quality=${encodeURIComponent(quality)}`, {signal: abort.signal, cache: 'no-store'});
          }
          if (!response.ok) throw new Error('Esperando video del iPhone…');
          reader = response.body.getReader(); const packets = new PacketAssembler(16 * 1024 * 1024, size => size > 0);
          while (!disposed) {
            const {done,value} = await reader.read();if (done) break;
            if (disposed) break;
            // Software frames are independent. Avoid decoding stale frames
            // when a congested connection delivers a burst in a single read.
            const batch = packets.push(value);
            for (const packet of wireless || isMinimized() ? latestPacket(batch) : batch) {
              const packetAt = nowMs();
              if (usingYuv) {
                let frame;
                try {
                  frame = decodeYuvFramePacket(packet);
                } catch {
                  yuvAvailable = false;
                  throw new Error('Cambiando a video compatible…');
                }
                if (frame) output(frame, packetAt);
              } else {
                const bitmap = await createImageBitmap(new Blob([packet], {type:'image/jpeg'}));
                output({bitmap,displayWidth:bitmap.width,displayHeight:bitmap.height,close:()=>bitmap.close()}, packetAt);
              }
            }
          }
          if (disposed) break;
          throw new Error('El video compatible se interrumpió. Reconectando…');
        }
        onStatus('Conectando con la pantalla…');
        const codecResponse = await fetch('/codec', {signal: abort.signal, cache: 'no-store'});
        if (!codecResponse.ok) throw new Error('Esperando video del iPhone…');
        const info = await codecResponse.json();
        const description = Uint8Array.from(atob(info.description), c => c.charCodeAt(0));
        let config = {codec: info.codec, description, ...iosScrcpyHevcDimensions(description), optimizeForLatency: true};
        const support = typeof VideoDecoder !== 'undefined' && await VideoDecoder.isConfigSupported(config);
        if (!support?.supported) { software = true; continue; }
        const createDecoder = () => {
          const result = new VideoDecoder({output, error: () => { errors++; onStatus('Recuperando imagen…'); }});
          result.configure(config); return result;
        };
        decoder = createDecoder();
        onMode('native');
        const response = await fetch('/stream.bin', {signal: abort.signal, cache: 'no-store'});
        if (!response.ok) throw new Error('No se pudo iniciar el video. Reintentando…');
        reader = response.body.getReader();
        const packets = new PacketAssembler(32 * 1024 * 1024, size => size > 0);
        let timestamp = 0, key = false, lastPliAt = -Infinity;
        while (!disposed) {
          const {done, value} = await reader.read();
          if (done) break;
          if (disposed) break;
          for (const packet of packets.push(value)) {
            const type = packet[0], data = packet.subarray(1);
            if (type === 0 || type === 2) {
              key = true;
              queueNonEmptySince = null;
              if (type === 2 || decoder.state === 'closed') {
                try { decoder.close(); } catch {}
                decodeSubmittedAt.clear();
                cropCache.checkedAt = -Infinity;
                // A restart/rotation can change the SPS; use its new dimensions.
                try {
                  const latest = await (await fetch('/codec', {signal: abort.signal})).json();
                  const extra = Uint8Array.from(atob(latest.description), c => c.charCodeAt(0));
                  config = {codec: latest.codec, description: extra, ...iosScrcpyHevcDimensions(extra), optimizeForLatency: true};
                } catch {}
                decoder = createDecoder();
              }
            }
            if (errors >= 2) { software = true; throw new Error('Cambiando a video compatible…'); }
            if (!key) {
              const now = nowMs();
              if (now - lastPliAt > PLI_COOLDOWN_MS) {
                lastPliAt = now;
                fetch('/pli', {method: 'POST'}).catch(() => {});
              }
              continue;
            }
            if (decoder.state !== 'configured') continue;
            // Recover at a keyframe rather than carrying half a second of
            // decoder backlog through every subsequent gesture over Wi-Fi.
            const now = nowMs();
            const queueSize = decoder.decodeQueueSize || 0;
            if (queueSize > 0) {
              if (queueNonEmptySince === null) queueNonEmptySince = now;
            } else {
              queueNonEmptySince = null;
            }
            const oldestQueuedAt = decodeSubmittedAt.size > 0
              ? decodeSubmittedAt.values().next().value
              : queueNonEmptySince;
            const queueAgeMs = queueSize > 0 && oldestQueuedAt != null ? now - oldestQueuedAt : 0;
            const queueLimit = !wireless ? 32 : quality === 'economy' ? 8 : quality === 'detail' ? 24 : 16;
            const staleThresholdMs = wireless ? STALE_QUEUE_WIFI_MS : STALE_QUEUE_USB_MS;
            if (type === 1 && (queueSize > queueLimit || (queueSize > 0 && queueAgeMs > staleThresholdMs))) {
              if (now - lastPliAt > PLI_COOLDOWN_MS) {
                lastPliAt = now;
                fetch('/pli', {method: 'POST'}).catch(() => {});
              }
              droppedFrames++;
              emitMetrics();
              key = false;
              continue;
            }
            decodeSubmittedAt.set(timestamp, now);
            if (decodeSubmittedAt.size > 120) {
              decodeSubmittedAt.delete(decodeSubmittedAt.keys().next().value);
            }
            decoder.decode(new EncodedVideoChunk({type: type === 0 || type === 2 ? 'key' : 'delta', timestamp, data}));
            timestamp += 16666;
          }
        }
      } catch (error) {
        if (!disposed) onStatus(error.message || 'Recuperando la conexión…');
      } finally {
        lastRenderedAt = null;
        decodeSubmittedAt.clear();
        queueNonEmptySince = null;
        try { await reader?.cancel(); } catch {}
        try { reader?.releaseLock(); } catch {}
        try { decoder?.close(); } catch {}
      }
      if (!disposed) await delay(1000);
    }
  }
  run();
  const stop = () => { if (disposed) return; disposed = true; abort.abort(); if (raf) cancelAnimationFrame(raf); if (renderTimer) clearTimeout(renderTimer); pending?.close(); pending = null; pendingEnqueuedAt = null; lastFrame?.close(); lastFrame = null; decodeSubmittedAt.clear(); queueNonEmptySince = null; try { decoder?.close(); } catch {} };
  stop.flushPending = () => { if (!disposed && pending) render(); };
  stop.getMetrics = () => getMetrics();
  stop.setOrientation = value => { manualAngle = null; orientation = value; cropCache.checkedAt = -Infinity; if (lastFrame && !disposed) draw(lastFrame); };
  stop.rotateView = () => { manualAngle = (rotation + 90) % 360; cropCache.checkedAt = -Infinity; if (lastFrame && !disposed) draw(lastFrame); };
  return stop;
}
