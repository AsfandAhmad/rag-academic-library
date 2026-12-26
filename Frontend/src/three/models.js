const GLB_MAGIC = 0x46546c67; // "glTF", little endian
const requests = new Map();

async function fetchGlb(name) {
  try {
    const response = await fetch(`/models/${name}.glb`);
    // Vite and most SPA hosts answer a missing file with index.html and status 200.
    if (!response.ok || (response.headers.get('content-type') || '').includes('text/html')) {
      response.body?.cancel?.().catch(() => {});
      return null;
    }
    const data = await response.arrayBuffer();
    const isGlb = data.byteLength > 12 && new DataView(data).getUint32(0, true) === GLB_MAGIC;
    return isGlb ? data : null;
  } catch {
    return null;
  }
}

/* Resolves to the file's ArrayBuffer, or null when there is no usable model. One request per model. */
export function loadModelData(name) {
  if (!requests.has(name)) requests.set(name, fetchGlb(name));
  return requests.get(name);
}
