import { useCallback, useEffect, useRef, useState } from 'react';
import { useSite } from '../context/SiteContext';
import { errorMessage } from './format';

export function useTitle(title) {
  const { site_name: site } = useSite();
  useEffect(() => {
    document.title = title ? `${title} | ${site}` : site;
  }, [title, site]);
}

/* Loads data once on mount and again on reload(). `load` must return an axios promise. */
export function useLoad(load, failure) {
  const loadRef = useRef(load);
  loadRef.current = load;
  const [state, setState] = useState({ data: null, loading: true, error: '' });
  const run = useRef(0);

  const reload = useCallback(async () => {
    const mine = ++run.current;
    setState((now) => ({ ...now, loading: true, error: '' }));
    try {
      const res = await loadRef.current();
      if (mine === run.current) setState({ data: res.data, loading: false, error: '' });
    } catch (error) {
      if (mine === run.current) setState({ data: null, loading: false, error: errorMessage(error, failure) });
    }
  }, [failure]);

  useEffect(() => {
    reload();
    return () => { run.current += 1; };
  }, [reload]);

  const setData = useCallback((change) => {
    setState((now) => ({ ...now, data: typeof change === 'function' ? change(now.data) : change }));
  }, []);

  return { ...state, reload, setData };
}
