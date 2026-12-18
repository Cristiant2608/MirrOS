// DVT sends a full screenshot to the PC. Only the local preview is resized.
export async function previewOptions(blob, quality) {
  if (blob.type !== 'image/png' || blob.size < 24) return {};
  const header = new DataView(await blob.slice(0, 24).arrayBuffer());
  if (header.getUint32(0) !== 0x89504e47 || header.getUint32(12) !== 0x49484452) return {};
  const width = header.getUint32(16), height = header.getUint32(20);
  const limit = quality === 'economy' ? 960 : quality === 'detail' ? 2160 : 1568;
  if (!width || !height || Math.max(width, height) <= limit) return {};
  const scale = limit / Math.max(width, height);
  return {
    resizeWidth: Math.max(1, Math.round(width * scale)),
    resizeHeight: Math.max(1, Math.round(height * scale)),
    resizeQuality: quality === 'economy' ? 'low' : 'medium',
  };
}

export async function streamPreview({signal, read, decode, draw, overlap}) {
  // Always consume fetch failures, including a prefetch aborted during decode.
  const request = async () => {
    try { return await read(signal); } catch { return null; }
  };
  let next;
  while (!signal.aborted) {
    const blob = await (next ?? request());
    next = null;
    if (signal.aborted) return;
    if (blob) {
      // Up to one in-flight screenshot while the previous one decodes. Await
      // that decode before scheduling more work, even on a slow renderer.
      if (overlap) next = request();
      let bitmap;
      try {
        bitmap = await decode(blob);
        if (!signal.aborted) draw(bitmap);
        continue;
      } catch {
        // A partial screenshot can occur while iOS resumes mirroring.
      } finally {
        bitmap?.close();
      }
    }
    if (!signal.aborted) await new Promise(resolve => setTimeout(resolve, 200));
  }
}

// Keep explicit quality choices fixed. Balanced mode adjusts local decoding
// only. DVT still delivers a full PNG regardless of the preview resolution.
export function adaptivePreview(quality = 'balanced') {
  let slow = 0, fast = 0, reduced = false;
  return elapsedMs => {
    if (quality !== 'balanced') return quality;
    slow = elapsedMs >= 200 ? slow + 1 : 0;
    fast = elapsedMs < 120 ? fast + 1 : 0;
    if (slow >= 3) reduced = true;
    if (fast >= 10) reduced = false;
    return reduced ? 'economy' : quality;
  };
}
