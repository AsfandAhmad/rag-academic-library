// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

let reduced;
let listeners;
let webgl;
let sceneError;

const stub = (name) => ({
  default: (props) => {
    if (sceneError) throw new Error('scene failed');
    stubProps[name] = props;
    return <i data-testid={`${name}-3d`} data-intro={props.intro} data-state={props.state} />;
  },
});
const stubProps = {};
vi.mock('./BackgroundScene', () => stub('background'));
vi.mock('./UstadScene', () => stub('ustad'));
vi.mock('./DragonScene', () => stub('dragon'));

function setReduced(value) {
  reduced = value;
  act(() => listeners.forEach((listener) => listener({ matches: value })));
}

/* Loads fresh modules, because WebGL support and "intro seen" are remembered per page load. */
async function load() {
  vi.resetModules();
  return import('./index');
}

const settle = () => act(async () => { await vi.advanceTimersByTimeAsync(300); });
async function drawFirstFrame(name) {
  await settle();
  await act(async () => { stubProps[name].onReady(); });
}

beforeEach(() => {
  vi.useFakeTimers();
  reduced = false;
  webgl = true;
  sceneError = false;
  listeners = new Set();
  Object.keys(stubProps).forEach((key) => delete stubProps[key]);
  sessionStorage.clear();
  window.matchMedia = () => ({
    get matches() { return reduced; },
    addEventListener: (_, listener) => listeners.add(listener),
    removeEventListener: (_, listener) => listeners.delete(listener),
  });
  Object.defineProperty(navigator, 'hardwareConcurrency', { value: 8, configurable: true });
  HTMLCanvasElement.prototype.getContext = () => (webgl ? { getExtension: () => null } : null);
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe('2D fallback', () => {
  it('keeps the flat sky, with its sun and moon as separate layers, behind the 3D one', async () => {
    const { SceneBackground } = await load();
    const { container } = render(<SceneBackground mode="day" />);
    const shell = container.firstChild;
    expect(shell.dataset.render).toBe('2d');
    expect(container.querySelectorAll('.sky-land')).toHaveLength(2);
    expect(container.querySelectorAll('.sky-orb')).toHaveLength(2);
    await drawFirstFrame('background');
    expect(shell.dataset.render).toBe('3d');
    expect(container.querySelectorAll('.sky-land')).toHaveLength(2);
    setReduced(true);
    expect(shell.dataset.render).toBe('2d');
    expect(screen.queryByTestId('background-3d')).toBeNull();
  });

  it('is shown while 3D loads and until the first frame is drawn', async () => {
    const { UstadKamil } = await load();
    const { container } = render(<UstadKamil />);
    expect(container.querySelector('svg')).toBeTruthy();
    expect(screen.queryByTestId('ustad-3d')).toBeNull();
    await settle();
    expect(screen.getByTestId('ustad-3d')).toBeTruthy();
    expect(container.firstChild.dataset.render).toBe('2d');
    await act(async () => stubProps.ustad.onReady());
    expect(container.firstChild.dataset.render).toBe('3d');
  });

  it.each([
    ['WebGL is unavailable', () => { webgl = false; }],
    ['the device is low-powered', () => Object.defineProperty(navigator, 'hardwareConcurrency', { value: 2, configurable: true })],
    ['reduced motion is requested', () => { reduced = true; }],
  ])('stays when %s', async (_, arrange) => {
    arrange();
    const { SceneBackground, UstadKamil, DragonLamp } = await load();
    const { container } = render(<><SceneBackground mode="day" /><UstadKamil /><DragonLamp /></>);
    await settle();
    expect(container.querySelectorAll('.mk3d-canvas')).toHaveLength(0);
    expect(container.querySelector('[data-lamp-only="false"]')).toBeTruthy();
    expect(container.querySelector('.mk3d-scene-day').dataset.shown).toBe('true');
    expect(screen.queryByRole('button')).toBeNull();
  });

  it('returns after a scene error and after the WebGL context is lost', async () => {
    const { UstadKamil } = await load();
    const { container } = render(<UstadKamil />);
    await drawFirstFrame('ustad');
    act(() => stubProps.ustad.onLost());
    expect(container.firstChild.dataset.render).toBe('2d');
    act(() => stubProps.ustad.onReady());
    expect(container.firstChild.dataset.render).toBe('3d');

    vi.spyOn(console, 'error').mockImplementation(() => {});
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    sceneError = true;
    const second = render(<UstadKamil />);
    await settle();
    expect(second.container.querySelector('svg')).toBeTruthy();
    expect(second.container.querySelector('.mk3d-canvas')).toBeNull();
  });

  it('follows changes to the reduced-motion setting', async () => {
    const { UstadKamil } = await load();
    const { container } = render(<UstadKamil />);
    await drawFirstFrame('ustad');
    setReduced(true);
    expect(container.querySelector('.mk3d-canvas')).toBeNull();
    expect(container.firstChild.dataset.render).toBe('2d');
    setReduced(false);
    await drawFirstFrame('ustad');
    expect(container.firstChild.dataset.render).toBe('3d');
  });

  it('draws a different picture for each Ustad state', async () => {
    reduced = true;
    const { UstadKamil } = await load();
    const pictures = ['idle', 'listening', 'thinking', 'speaking'].map((state) => {
      const { container, unmount } = render(<UstadKamil state={state} />);
      const html = container.querySelector('svg').innerHTML;
      unmount();
      return html;
    });
    expect(new Set(pictures).size).toBe(4);
  });
});

it('labels placeholder models only while they are on screen', async () => {
  const { UstadKamil } = await load();
  render(<UstadKamil />);
  await drawFirstFrame('ustad');
  expect(screen.queryByText('Placeholder 3D model')).toBeNull();
  act(() => stubProps.ustad.onPlaceholder(true));
  expect(screen.getByText('Placeholder 3D model')).toBeTruthy();
  act(() => stubProps.ustad.onLost());
  expect(screen.queryByText('Placeholder 3D model')).toBeNull();
});

it('pauses scenes while the tab is hidden', async () => {
  const { UstadKamil } = await load();
  render(<UstadKamil />);
  await settle();
  expect(stubProps.ustad.active).toBe(true);
  const hidden = vi.spyOn(document, 'hidden', 'get').mockReturnValue(true);
  act(() => { document.dispatchEvent(new Event('visibilitychange')); });
  expect(stubProps.ustad.active).toBe(false);
  hidden.mockRestore();
});

describe('dragon intro', () => {
  it('has a keyboard-focusable skip button outside the hidden artwork', async () => {
    const { DragonLamp } = await load();
    const { container } = render(<DragonLamp />);
    expect(container.querySelector('[data-lamp-only="true"]')).toBeTruthy();
    await drawFirstFrame('dragon');
    const skip = screen.getByRole('button', { name: 'Skip intro' });
    expect(skip.closest('[aria-hidden="true"]')).toBeNull();
    skip.focus();
    expect(document.activeElement).toBe(skip);
    expect(screen.getByTestId('dragon-3d').dataset.intro).toBe('playing');
    fireEvent.click(skip);
    expect(screen.queryByRole('button')).toBeNull();
    expect(screen.getByTestId('dragon-3d').dataset.intro).toBe('done');
  });

  it('ends by itself in under four seconds', async () => {
    const { DragonLamp } = await load();
    render(<DragonLamp />);
    await drawFirstFrame('dragon');
    await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
    expect(screen.getByRole('button')).toBeTruthy();
    await act(async () => { await vi.advanceTimersByTimeAsync(999); });
    expect(screen.queryByRole('button')).toBeNull();
  });

  it('plays once per session, also after a reload', async () => {
    const first = await load();
    const { unmount } = render(<first.DragonLamp />);
    await drawFirstFrame('dragon');
    expect(screen.getByRole('button')).toBeTruthy();
    unmount();

    const reloaded = await load();
    render(<reloaded.DragonLamp />);
    await drawFirstFrame('dragon');
    expect(screen.queryByRole('button')).toBeNull();
    expect(screen.getByTestId('dragon-3d').dataset.intro).toBe('done');
  });

  it('still plays only once when session storage is blocked', async () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('blocked'); });
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('blocked'); });
    const { DragonLamp } = await load();
    const { unmount } = render(<DragonLamp />);
    await drawFirstFrame('dragon');
    unmount();
    render(<DragonLamp />);
    await drawFirstFrame('dragon');
    expect(screen.getByTestId('dragon-3d').dataset.intro).toBe('done');
  });
});
