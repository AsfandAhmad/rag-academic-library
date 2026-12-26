/* 3D scene parts. This file must not import three: the scenes are separate lazy chunks. */
import { Component, Suspense, lazy, useCallback, useEffect, useRef, useState } from 'react';
import { BackgroundFallback, DragonFallback, UstadFallback } from './Fallbacks';
import { hasSeenIntro, hasWebGL, isLowPower, markIntroSeen, useOnScreen, useReducedMotion, useStartTurn } from './support';
import { useSite } from '../context/SiteContext';
import './three.css';

const BackgroundScene = lazy(() => import('./BackgroundScene'));
const UstadScene = lazy(() => import('./UstadScene'));
const DragonScene = lazy(() => import('./DragonScene'));

export const INTRO_MS = 3600;
const USTAD_STATES = ['idle', 'listening', 'thinking', 'speaking'];

class SceneBoundary extends Component {
  state = { failed: false };

  static getDerivedStateFromError() { return { failed: true }; }

  componentDidCatch(error) {
    console.warn('3D scene unavailable, showing the 2D version.', error);
    this.props.onError();
  }

  render() { return this.state.failed ? null : this.props.children; }
}

/* Shows the 2D fallback until `scene` reports its first frame, and again if WebGL is lost. */
function SceneShell({ className, fallback, scene, placeholderLabel, onVisible, children }) {
  const ref = useRef(null);
  const reducedMotion = useReducedMotion();
  const [capable] = useState(() => hasWebGL() && !isLowPower());
  const [failed, setFailed] = useState(false);
  const [drawn, setDrawn] = useState(false);
  const [placeholder, setPlaceholder] = useState(false);
  const onScreen = useOnScreen(ref);
  const { show_3d: allowed } = useSite();
  const wants3d = allowed && capable && !failed && !reducedMotion;
  const started = useStartTurn(wants3d, drawn);
  const mounts3d = wants3d && started;
  const shows3d = mounts3d && drawn;

  const onReady = useCallback(() => setDrawn(true), []);
  const onLost = useCallback(() => setDrawn(false), []);

  useEffect(() => { if (!mounts3d) setDrawn(false); }, [mounts3d]);
  useEffect(() => { onVisible?.(shows3d); }, [shows3d, onVisible]);

  return (
    <div ref={ref} className={`mk3d ${className}`} data-render={shows3d ? '3d' : '2d'}>
      <div className="mk3d-art" aria-hidden="true">
        <div className="mk3d-fallback">{fallback}</div>
        {mounts3d && (
          <SceneBoundary onError={() => setFailed(true)}>
            <Suspense fallback={null}>
              <div className="mk3d-canvas">
                {scene({ active: onScreen, onReady, onLost, onPlaceholder: setPlaceholder })}
              </div>
            </Suspense>
          </SceneBoundary>
        )}
        {placeholderLabel && shows3d && placeholder && <span className="mk3d-label">Placeholder 3D model</span>}
      </div>
      {children}
    </div>
  );
}

/* `mode` accepts "day" or "night", or the theme names "light" and "dark". */
export function SceneBackground({ mode = 'night' }) {
  const day = mode === 'day' || mode === 'light';
  return (
    <SceneShell
      className="mk3d-background"
      fallback={<BackgroundFallback day={day} />}
      scene={(props) => <BackgroundScene day={day} {...props} />}
    />
  );
}

export function UstadKamil({ state = 'idle', className = '' }) {
  const current = USTAD_STATES.includes(state) ? state : 'idle';
  return (
    <SceneShell
      className={className}
      placeholderLabel
      fallback={<UstadFallback state={current} />}
      scene={(props) => <UstadScene state={current} {...props} />}
    />
  );
}

export function DragonLamp({ className = '' }) {
  // pending -> playing -> done
  const [intro, setIntro] = useState(() => (hasSeenIntro() ? 'done' : 'pending'));
  const reducedMotion = useReducedMotion();
  const [capable] = useState(() => hasWebGL() && !isLowPower());

  const onVisible = useCallback((visible) => {
    if (!visible) return;
    setIntro((now) => (now === 'pending' ? 'playing' : now));
  }, []);

  useEffect(() => {
    if (intro !== 'playing') return undefined;
    markIntroSeen();
    const timer = setTimeout(() => setIntro('done'), INTRO_MS);
    return () => clearTimeout(timer);
  }, [intro]);

  const { show_3d: allowed } = useSite();
  const lampOnly = intro !== 'done' && allowed && capable && !reducedMotion;
  return (
    <SceneShell
      className={className}
      placeholderLabel
      onVisible={onVisible}
      fallback={<DragonFallback lampOnly={lampOnly} />}
      scene={(props) => <DragonScene intro={intro} introMs={INTRO_MS} {...props} />}
    >
      {intro === 'playing' && !reducedMotion && (
        <button type="button" className="mk3d-skip" onClick={() => setIntro('done')}>Skip intro</button>
      )}
    </SceneShell>
  );
}
