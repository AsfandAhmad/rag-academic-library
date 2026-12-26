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
export function hasWebGL() {
  if (webgl === undefined) {
    try {
      const gl = document.createElement('canvas').getContext('webgl2');
      webgl = Boolean(gl);
      gl?.getExtension('WEBGL_lose_context')?.loseContext();
    } catch {
      webgl = false;
    }
  }
  return webgl;
}

export function isLowPower() {
  const { deviceMemory, hardwareConcurrency, connection } = navigator;
  return Boolean(connection?.saveData) || deviceMemory <= 2 || hardwareConcurrency <= 2;
}

/* True only after the browser has been idle, so text and inputs are usable before 3D starts loading. */
export function useAfterIdle(enabled) {
  const [idle, setIdle] = useState(false);
  useEffect(() => {
    if (!enabled || idle) return undefined;
    if (window.requestIdleCallback) {
      const id = window.requestIdleCallback(() => setIdle(true), { timeout: 1500 });
      return () => window.cancelIdleCallback(id);
    }
    const id = setTimeout(() => setIdle(true), 200);
    return () => clearTimeout(id);
  }, [enabled, idle]);
  return idle;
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
