import { useEffect, useRef, useState } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { loginUser, registerUser } from '../apis/axios';
import ErrorBoundary from '../components/ErrorBoundary';
import { useAuth } from '../context/AuthContext';
import { useSite } from '../context/SiteContext';
import { errorMessage } from '../lib/format';
import { useTitle } from '../lib/hooks';
import { finishSignIn, readSignInReason } from '../lib/session';
import { UstadKamil } from '../three';

const BLANK = { name: '', email: '', role: 'student', password: '', confirm: '' };

function Field({ label, id, hint, children, ...input }) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {children || <input id={id} name={id} required aria-describedby={hint && `${id}-hint`} {...input} />}
      {hint && <p id={`${id}-hint`} className="soft">{hint}</p>}
    </div>
  );
}

export default function SignIn() {
  const navigate = useNavigate();
  const { signedIn, signIn } = useAuth();
  const site = useSite();
  const [wantsToJoin, setJoining] = useState(false);
  const joining = wantsToJoin && site.allow_registration;
  const [form, setForm] = useState(BLANK);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [reason] = useState(readSignInReason);
  const wasSignedIn = useRef(signedIn);
  const heading = useRef(null);
  const switched = useRef(false);
  useTitle(joining ? 'Create your account' : 'Sign in');

  useEffect(() => {
    if (switched.current) heading.current?.focus();
  }, [joining]);

  if (wasSignedIn.current) return <Navigate to="/dashboard" replace />;

  const set = (key) => (event) => setForm((now) => ({ ...now, [key]: event.target.value }));
  const swap = () => {
    switched.current = true;
    setJoining((now) => !now);
    setForm((now) => ({ ...BLANK, email: now.email }));
    setError('');
  };

  const submit = async (event) => {
    event.preventDefault();
    if (joining && form.password !== form.confirm) {
      setError('The two passwords do not match.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const { data } = joining
        ? await registerUser({ name: form.name.trim(), email: form.email.trim(), password: form.password, role: form.role })
        : await loginUser(form.email.trim(), form.password);
      signIn(data);
      navigate(finishSignIn(), { replace: true });
    } catch (err) {
      setError(errorMessage(err, joining ? 'We could not create your account. Please try again.' : 'We could not sign you in. Please try again.'));
      setBusy(false);
    }
  };

  return (
    <div className="sign-in">
      <section className="panel sign-in-card">
        <h1 className="sign-in-brand"><img src="/logo.svg" alt="" width="56" height="56" /><span>{site.site_name}</span></h1>
        <h2 ref={heading} tabIndex={-1}>{joining ? 'Create your account' : 'Sign in'}</h2>
        {reason && !error && <p className="reason" role="status">{reason}</p>}
        <form onSubmit={submit}>
          {joining && <Field label="Full name" id="name" autoComplete="name" value={form.name} onChange={set('name')} />}
          <Field label="Email address" id="email" type="email" autoComplete="email" value={form.email} onChange={set('email')} />
          {joining && (
            <Field label="Student or faculty" id="role">
              <select id="role" value={form.role} onChange={set('role')}>
                <option value="student">Student</option>
                <option value="faculty">Faculty</option>
              </select>
            </Field>
          )}
          <Field
            label="Password" id="password" type="password" value={form.password} onChange={set('password')}
            autoComplete={joining ? 'new-password' : 'current-password'} hint={joining ? 'At least 8 characters' : undefined}
          />
          {joining && (
            <Field
              label="Confirm password" id="confirm" type="password" autoComplete="new-password"
              value={form.confirm} onChange={set('confirm')}
            />
          )}
          {error && <p className="error-text" role="alert">{error}</p>}
          <button type="submit" className="btn btn-wide" disabled={busy}>
            {busy ? 'One moment' : joining ? 'Create account' : 'Enter the library'}
          </button>
        </form>
        {site.allow_registration ? (
          <button type="button" className="link-button sign-in-swap" onClick={swap}>
            {joining ? 'Already a member? Sign in' : 'New here? Create an account'}
          </button>
        ) : <p className="soft sign-in-swap">New accounts are turned off at the moment.</p>}
      </section>
      <section className="panel sign-in-ustad">
        <div className="ustad-figure"><ErrorBoundary silent><UstadKamil state="idle" /></ErrorBoundary></div>
        <h2>Ustad Kamil, your librarian</h2>
        <p>I will help you find research in your books.</p>
      </section>
    </div>
  );
}
