import { createContext, useContext, useState, useEffect } from 'react';
import { useSite } from './SiteContext';

const ThemeContext = createContext();

const TEXT_ZOOM = { '-1': 0.95, 0: 1, 1: 1.12, 2: 1.25 };
const clampScale = (value) => Math.max(-1, Math.min(2, Math.round(Number(value) || 0)));

export const useTheme = () => {
  const context = useContext(ThemeContext);
  if (!context) throw new Error('useTheme must be used within ThemeProvider');
  return context;
};

export const ThemeProvider = ({ children }) => {
  // The administrator's default applies until the reader picks a theme.
  const { default_theme: siteTheme } = useSite();
  const [chosen, setTheme] = useState(() => localStorage.getItem('mkTheme'));
  const theme = (chosen || siteTheme) === 'light' ? 'light' : 'dark';
  const [textScale, setTextScaleRaw] = useState(() => clampScale(localStorage.getItem('mkTextScale')));
  const [highContrast, setHighContrast] = useState(() => localStorage.getItem('mkHighContrast') === 'true');

  useEffect(() => {
    if (chosen) localStorage.setItem('mkTheme', chosen);
    document.documentElement.classList.toggle('light', theme === 'light');
  }, [chosen, theme]);

  useEffect(() => {
    localStorage.setItem('mkTextScale', String(textScale));
    document.documentElement.style.setProperty('--mk-text-zoom', TEXT_ZOOM[textScale]);
  }, [textScale]);

  useEffect(() => {
    localStorage.setItem('mkHighContrast', String(highContrast));
    document.documentElement.classList.toggle('high-contrast', highContrast);
  }, [highContrast]);

  const setTextScale = (value) => setTextScaleRaw(clampScale(value));
  const toggleTheme = () => setTheme(theme === 'dark' ? 'light' : 'dark');
  const increaseText = () => setTextScaleRaw((prev) => clampScale(prev + 1));
  const decreaseText = () => setTextScaleRaw((prev) => clampScale(prev - 1));
  const resetAccessibility = () => {
    setTextScaleRaw(0);
    setHighContrast(false);
  };

  return (
    <ThemeContext.Provider
      value={{
        theme,
        setTheme,
        toggleTheme,
        textScale,
        setTextScale,
        increaseText,
        decreaseText,
        highContrast,
        setHighContrast,
        resetAccessibility,
      }}
    >
      {children}
    </ThemeContext.Provider>
  );
};
