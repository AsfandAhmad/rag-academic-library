import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { getSite } from '../apis/axios';

const STORE = 'mkSite';
export const DEFAULT_SITE = {
  site_name: 'Maktab e Hikmat', tagline: 'Every answer comes from your books, with the page number.', announcement: '',
  allow_registration: true, uploads_enabled: true, asking_enabled: true, max_upload_mb: 20, default_theme: 'dark', show_3d: true,
};

const SiteContext = createContext({ ...DEFAULT_SITE, update: () => {} });
export const useSite = () => useContext(SiteContext);

const publicPart = (site) => Object.fromEntries(Object.keys(DEFAULT_SITE).map((key) => [key, site?.[key] ?? DEFAULT_SITE[key]]));

/* The last known settings are shown first, so the name and theme do not change while the page opens. */
function remembered() {
  try {
    return publicPart(JSON.parse(localStorage.getItem(STORE)));
  } catch {
    return DEFAULT_SITE;
  }
}

export function SiteProvider({ children }) {
  const [site, setSite] = useState(remembered);

  const update = useCallback((next) => {
    const seen = publicPart(next);
    localStorage.setItem(STORE, JSON.stringify(seen));
    setSite(seen);
  }, []);

  useEffect(() => {
    let alive = true;
    getSite().then(({ data }) => { if (alive) update(data); }).catch(() => { /* the remembered settings stay */ });
    return () => { alive = false; };
  }, [update]);

  const value = useMemo(() => ({ ...site, update }), [site, update]);
  return <SiteContext.Provider value={value}>{children}</SiteContext.Provider>;
}
