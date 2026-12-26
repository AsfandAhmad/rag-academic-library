import API from '../apis/axios';

const REASON = 'mkSignInReason';
const RETURN_TO = 'mkReturnTo';

/* The shared client reloads /login on a 401. Leave a note first, so the sign-in page can say why. */
API.interceptors.response.use(undefined, (error) => {
  if (error.response?.status === 401) {
    sessionStorage.setItem(REASON, 'Your session has ended. Please sign in again to continue.');
    sessionStorage.setItem(RETURN_TO, window.location.pathname + window.location.search);
  }
  return Promise.reject(error);
});

export const readSignInReason = () => sessionStorage.getItem(REASON) || '';

/* Clears the note and returns the page the reader was on, if any. */
export function finishSignIn() {
  const target = sessionStorage.getItem(RETURN_TO);
  sessionStorage.removeItem(REASON);
  sessionStorage.removeItem(RETURN_TO);
  return target && target !== '/login' ? target : '/dashboard';
}
