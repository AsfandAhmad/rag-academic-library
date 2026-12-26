import { Suspense, useLayoutEffect, useRef } from 'react';
import { Link, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useSite } from '../context/SiteContext';
import { useTheme } from '../context/ThemeContext';
import { SceneBackground } from '../three';
import ErrorBoundary from './ErrorBoundary';
import Navbar, { ThemeToggle } from './Navbar';
import { Loading } from './Status';
import UstadFace from './UstadFace';

function Backdrop({ mode }) {
  return (
    <div className="scene-layer" aria-hidden="true">
      <ErrorBoundary silent><SceneBackground mode={mode} /></ErrorBoundary>
    </div>
  );
}

function TempleFrame() {
  return (
    <div className="temple" aria-hidden="true">
      <div className="pillar pillar-left"><i /><b /><s /></div>
      <div className="pillar pillar-right"><i /><b /><s /></div>
      <div className="frieze" />
      <div className="emblem"><img className="badge" src="/logo.svg" alt="" /></div>
    </div>
  );
}

export default function Layout() {
  const { pathname } = useLocation();
  const { signedIn } = useAuth();
  const { theme } = useTheme();
  const { announcement } = useSite();
  const main = useRef(null);
  const previous = useRef(pathname);
  const onSignIn = pathname === '/login';
  const showsMenu = signedIn && !onSignIn;

  // Before the pages' own effects, so the chat can scroll to its latest question afterwards.
  useLayoutEffect(() => {
    if (previous.current === pathname) return;
    previous.current = pathname;
    window.scrollTo(0, 0);
    main.current?.focus({ preventScroll: true });
  }, [pathname]);

  return (
    <>
      <Backdrop mode={theme === 'light' ? 'day' : 'night'} />
      <a className="skip-link" href="#main">Skip to content</a>
      <div className="shell">
        <TempleFrame />
        <div className="content">
          {showsMenu ? <Navbar /> : <div className="corner"><ThemeToggle /></div>}
          {announcement && <p className={`panel announcement${showsMenu ? '' : ' beside-corner'}`} role="note">{announcement}</p>}
          <main id="main" ref={main} tabIndex={-1}>
            <div className="page" key={pathname}>
              <ErrorBoundary>
                <Suspense fallback={<section className="panel"><Loading>Opening the page</Loading></section>}>
                  <Outlet />
                </Suspense>
              </ErrorBoundary>
            </div>
          </main>
          {showsMenu && pathname !== '/chat' && (
            <aside className="ask-ustad" aria-label="Shortcut">
              <Link to="/chat"><UstadFace /><span>Ask Ustad</span></Link>
            </aside>
          )}
        </div>
      </div>
    </>
  );
}
