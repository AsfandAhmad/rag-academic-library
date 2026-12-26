import { useEffect, useState } from 'react';

const REDUCED = '(prefers-reduced-motion: reduce)';

export function useReducedMotion() {
  const [reduced, setReduced] = useState(() => Boolean(window.matchMedia?.(REDUCED).matches));
  useEffect(() => {
    const query = window.matchMedia?.(REDUCED);
    if (!query) return undefined;
    const update = () => setReduced(query.matches);
    update();
    query.addEventListener('change', update);
    return () => query.removeEventListener('change', update);
  }, []);
  return reduced;
}

let webgl;
let software = false;
export function hasWebGL() {
  if (webgl === undefined) {
    try {
      const gl = document.createElement('canvas').getContext('webgl2');
      webgl = Boolean(gl);
      const info = gl?.getExtension('WEBGL_debug_renderer_info');
      software = Boolean(info) && /swiftshader|llvmpipe|software|basic render/i.test(gl.getParameter(info.UNMASKED_RENDERER_WEBGL));
      gl?.getExtension('WEBGL_lose_context')?.loseContext();
    } catch {
      webgl = false;
    }
  }
  return webgl;
}

/* The browser draws on the CPU, so scenes start at reduced quality. */
export const isSoftwareRenderer = () => hasWebGL() && software;

export function isLowPower() {
  const { deviceMemory, hardwareConcurrency, connection } = navigator;
  return Boolean(connection?.saveData) || deviceMemory <= 2 || hardwareConcurrency <= 2;
}

const TYPING_PAUSE = 800;
const MAX_TURN = 5000;
let lastKey = -Infinity;
let starting = null;

/* Starting a scene costs main-thread time, so scenes start one at a time, when the browser is idle and
   nobody is typing. A scene keeps its turn until its first frame is drawn, or for MAX_TURN at most. */
export function useStartTurn(wanted, drawn) {
  const [started, setStarted] = useState(false);
  const [token] = useState(() => ({}));

  useEffect(() => {
    if (!wanted || started) return undefined;
    const onKey = () => { lastKey = performance.now(); };
    window.addEventListener('keydown', onKey, true);
    let timer;
    let idle;
    const attempt = () => {
      if (starting || performance.now() - lastKey < TYPING_PAUSE) {
        timer = setTimeout(attempt, 100);
        return;
      }
      starting = token;
      setTimeout(() => { if (starting === token) starting = null; }, MAX_TURN);
      setStarted(true);
    };
    if (window.requestIdleCallback) idle = window.requestIdleCallback(attempt, { timeout: 1500 });
    else timer = setTimeout(attempt, 100);
    return () => {
      window.removeEventListener('keydown', onKey, true);
      clearTimeout(timer);
      if (idle) window.cancelIdleCallback(idle);
    };
  }, [wanted, started, token]);

  useEffect(() => {
    const release = () => { if (starting === token) starting = null; };
    if (drawn || !wanted) release();
    return release;
  }, [drawn, wanted, token]);

  return started;
}

/* True while the element is on screen and the tab is visible. */
export function useOnScreen(ref) {
  const [inView, setInView] = useState(true);
  const [tabVisible, setTabVisible] = useState(() => !document.hidden);
  useEffect(() => {
    const onVisibility = () => setTabVisible(!document.hidden);
    document.addEventListener('visibilitychange', onVisibility);
    let observer;
    if (window.IntersectionObserver && ref.current) {
      observer = new IntersectionObserver(([entry]) => setInView(entry.isIntersecting));
      observer.observe(ref.current);
    }
    return () => {
      document.removeEventListener('visibilitychange', onVisibility);
      observer?.disconnect();
    };
  }, [ref]);
  return inView && tabVisible;
}

const INTRO_KEY = 'mkDragonIntroSeen';
let introSeen = false;

export function hasSeenIntro() {
  try {
    return introSeen || sessionStorage.getItem(INTRO_KEY) === '1';
  } catch {
    return introSeen;
  }
}

export function markIntroSeen() {
  introSeen = true;
  try {
    sessionStorage.setItem(INTRO_KEY, '1');
  } catch {
    // Storage is blocked: the in-memory flag still covers this page load.
  }
}
