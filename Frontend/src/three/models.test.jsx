// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from 'vitest';

const glb = () => {
  const bytes = new Uint8Array(20);
  bytes.set([0x67, 0x6c, 0x54, 0x46, 2, 0, 0, 0, 20]);
  return bytes;
};
const reply = (body, type, status = 200) => vi.fn(async () => new Response(body, { status, headers: { 'content-type': type } }));

let loadModelData;
beforeEach(async () => {
  vi.resetModules();
  ({ loadModelData } = await import('./models'));
});

describe('loadModelData', () => {
  it('treats index.html served with status 200 as missing', async () => {
    vi.stubGlobal('fetch', reply('<!doctype html><html></html>', 'text/html'));
    expect(await loadModelData('ustad')).toBeNull();
  });

  it('checks the file contents when the content type says nothing', async () => {
    vi.stubGlobal('fetch', reply('<!doctype html><html></html>', 'application/octet-stream'));
    expect(await loadModelData('ustad')).toBeNull();
  });

  it('treats a 404 or a network error as missing', async () => {
    vi.stubGlobal('fetch', reply('', 'model/gltf-binary', 404));
    expect(await loadModelData('ustad')).toBeNull();
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('offline'); }));
    expect(await loadModelData('lamp')).toBeNull();
  });

  it('returns a real GLB and asks for each model only once', async () => {
    const fetch = reply(glb(), 'model/gltf-binary');
    vi.stubGlobal('fetch', fetch);
    const [a, b] = await Promise.all([loadModelData('dragon'), loadModelData('dragon')]);
    expect(a.byteLength).toBe(20);
    expect(b).toBe(a);
    await loadModelData('dragon');
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(fetch).toHaveBeenCalledWith('/models/dragon.glb');
  });
});
