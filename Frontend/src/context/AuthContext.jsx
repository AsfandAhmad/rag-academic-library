import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { getMe } from '../apis/axios';

const AuthContext = createContext();
export const useAuth = () => useContext(AuthContext);

const storedUser = () => {
  try {
    return JSON.parse(localStorage.getItem('user'));
  } catch {
    return null;
  }
};

export function AuthProvider({ children }) {
  const [signedIn, setSignedIn] = useState(() => Boolean(localStorage.getItem('token')));
  const [user, setUser] = useState(storedUser);

  useEffect(() => {
    if (!signedIn || user) return undefined;
    let alive = true;
    getMe()
      .then(({ data }) => {
        if (!alive) return;
        localStorage.setItem('user', JSON.stringify(data));
        setUser(data);
      })
      .catch(() => { /* a 401 is handled by the API client; otherwise the name just stays hidden */ });
    return () => { alive = false; };
  }, [signedIn, user]);

  const signIn = useCallback(({ access_token: token, user: account }) => {
    localStorage.setItem('token', token);
    localStorage.setItem('user', JSON.stringify(account));
    setUser(account);
    setSignedIn(true);
  }, []);

  const signOut = useCallback(() => {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    setUser(null);
    setSignedIn(false);
  }, []);

  const value = useMemo(() => ({ signedIn, user, signIn, signOut }), [signedIn, user, signIn, signOut]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
