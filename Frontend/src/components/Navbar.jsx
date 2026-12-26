import { useEffect, useRef, useState } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useSite } from '../context/SiteContext';
import { useTheme } from '../context/ThemeContext';
import Icon from './Icon';

const LINKS = [
  ['/dashboard', 'Home'],
  ['/chat', 'Ask Ustad'],
  ['/library', 'My library', ['/upload', '/read']],
  ['/saved', 'Saved chats'],
  ['/settings', 'Settings'],
];
const ADMIN_LINKS = [...LINKS, ['/admin', 'Admin']];

export function ThemeToggle() {
  const { theme, toggleTheme } = useTheme();
  const day = theme === 'light';
  return (
    <button
      type="button" className="theme-toggle" onClick={toggleTheme}
      aria-label={day ? 'Day mode is on. Switch to night' : 'Night mode is on. Switch to day'}
    >
      <Icon name={day ? 'sun' : 'moon'} filled={!day} />{day ? 'Day' : 'Night'}
    </button>
  );
}

export default function Navbar() {
  const { user, signOut } = useAuth();
  const { site_name: siteName } = useSite();
  const { pathname } = useLocation();
  const isAdmin = user?.role === 'admin';
  const [open, setOpen] = useState(false);
  const barRef = useRef(null);
  const menuButton = useRef(null);

  useEffect(() => setOpen(false), [pathname]);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (event) => {
      if (event.key !== 'Escape') return;
      setOpen(false);
      menuButton.current?.focus();
    };
    const onPointer = (event) => {
      if (!barRef.current?.contains(event.target)) setOpen(false);
    };
    document.addEventListener('keydown', onKey);
    document.addEventListener('pointerdown', onPointer);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('pointerdown', onPointer);
    };
  }, [open]);

  return (
    <header className={`navbar panel${open ? ' is-open' : ''}`} ref={barRef}>
      <Link to="/dashboard" className="brand">
        <img src="/logo.svg" alt="" width="34" height="34" /><span title={siteName}>{siteName}</span>
      </Link>
      <ThemeToggle />
      <button
        type="button" className="menu-button" ref={menuButton} aria-expanded={open} aria-controls="main-menu"
        onClick={() => setOpen((now) => !now)}
      >
        <Icon name={open ? 'close' : 'menu'} /><span>Menu</span>
      </button>
      <div className="menu" id="main-menu">
        <nav aria-label="Main">
          <ul className={isAdmin ? 'is-long' : undefined}>
            {(isAdmin ? ADMIN_LINKS : LINKS).map(([to, label, within = []]) => {
              const current = within.some((path) => pathname.startsWith(path));
              return (
                <li key={to}>
                  <NavLink to={to} onClick={() => setOpen(false)} className={({ isActive }) => (isActive || current ? 'nav-link is-active' : 'nav-link')}>
                    {label}
                  </NavLink>
                </li>
              );
            })}
          </ul>
        </nav>
        <div className="account">
          {user?.name && <span className="user-name" title={user.name}>{user.name}</span>}
          <button type="button" className="link-button" onClick={signOut}>Sign out</button>
        </div>
      </div>
    </header>
  );
}
