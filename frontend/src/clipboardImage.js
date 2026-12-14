export async function fileToPngBytes(file) {
  if (file.type === 'image/png') return file.arrayBuffer();
  const bitmap = await createImageBitmap(file);
  try {
    const offscreen = typeof OffscreenCanvas === 'function'
      ? new OffscreenCanvas(bitmap.width, bitmap.height)
      : Object.assign(document.createElement('canvas'), {width: bitmap.width, height: bitmap.height});
    offscreen.getContext('2d')?.drawImage(bitmap, 0, 0);
    const blob = typeof offscreen.convertToBlob === 'function'
      ? await offscreen.convertToBlob({type: 'image/png'})
      : await new Promise((resolve, reject) => offscreen.toBlob(b => b ? resolve(b) : reject(new Error('PNG conversion failed')), 'image/png'));
    return blob.arrayBuffer();
  } finally { bitmap.close?.(); }
}
