import { useEffect, useState } from 'react';
import { getOverview, getSiteSettings, getUsers, saveSiteSettings, setUserRole } from '../apis/axios';
import { Loading, LoadError } from '../components/Status';
import { useAuth } from '../context/AuthContext';
import { useSite } from '../context/SiteContext';
import { errorMessage, plural } from '../lib/format';
import { useLoad, useTitle } from '../lib/hooks';
import './Admin.css';

const ON_OFF = [[true, 'On'], [false, 'Off']];
const ROLES = [['student', 'Student'], ['faculty', 'Faculty'], ['admin', 'Administrator']];

/* [setting, label, hint, extra props] */
const TEXTS = [
  ['site_name', 'Website name', 'Shown in the menu, on the sign-in page and in the browser tab.', { maxLength: 30, required: true }],
  ['tagline', 'Line under the welcome title', 'Leave empty to hide it.', { maxLength: 120 }],
  ['announcement', 'Announcement', 'Shown at the top of every page. Leave empty for none.', { maxLength: 300 }],
];
const CHOICES = [
  ['Access', [
    ['allow_registration', 'New accounts', ON_OFF],
    ['uploads_enabled', 'Adding books', ON_OFF],
    ['asking_enabled', 'Asking questions', ON_OFF],
  ]],
  ['Look', [
    ['default_theme', 'Theme for new visitors', [['light', 'Day'], ['dark', 'Night']]],
    ['show_3d', '3D scenes', ON_OFF],
  ]],
  ['Answers, for readers without research settings of their own', [
    ['default_strictness', 'Strictness', [['relaxed', 'Relaxed'], ['balanced', 'Balanced'], ['strict', 'Strict']]],
    ['default_answer_length', 'Answer length', [['short', 'Short'], ['medium', 'Medium'], ['long', 'Long']]],
  ]],
];

function Choice({ legend, name, value, options, onChange }) {
  return (
    <fieldset className="row choice">
      <legend>{legend}</legend>
      <div className="segments">
        {options.map(([option, label]) => (
          <label key={label}>
            <input type="radio" name={name} checked={value === option} onChange={() => onChange(option)} />
            <span>{label}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function Field({ id, label, hint, ...input }) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input id={id} aria-describedby={`${id}-hint`} {...input} />
      <p id={`${id}-hint`} className="soft">{hint}</p>
    </div>
  );
}

function Overview({ overview }) {
  const { data, loading, error, reload } = overview;
  return (
    <section className="panel">
      <h1>Admin</h1>
      {loading && <Loading>Counting</Loading>}
      {error && <LoadError message={error} onRetry={reload} />}
      {data && (
        <>
          <dl className="admin-counts">
            {[['Accounts', data.users], ['Books', data.books], ['Questions', data.questions],
              ['Helpful votes', data.helpful], ['Not helpful', data.not_helpful]].map(([label, count]) => (
              <div key={label}><dt>{label}</dt><dd>{count}</dd></div>
            ))}
          </dl>
          <p>
            {data.answers_by === 'groq' ? 'Answers are written by Groq.' : 'Answers are direct quotes, because no Groq key is set.'}
            {data.vectors_in === 'pinecone' ? ' Search uses Pinecone.' : ' Search uses the local database.'}
          </p>
          <p className="soft">Keys are kept in Backend/.env on the server, never on this page.</p>
        </>
      )}
    </section>
  );
}

function SiteForm({ limits }) {
  const site = useSite();
  const loaded = useLoad(getSiteSettings, 'We could not load the website settings.');
  const [form, setForm] = useState(null);
  const [saved, setSaved] = useState(null);
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState(null);

  useEffect(() => {
    if (!loaded.data) return;
    setForm(loaded.data);
    setSaved(loaded.data);
  }, [loaded.data]);

  const change = (key, value) => {
    setForm((now) => ({ ...now, [key]: value }));
    setStatus(null);
  };
  const number = (key) => ({
    type: 'number', min: 1, step: 1, value: form[key] ?? '',
    onChange: (event) => change(key, event.target.value === '' ? null : Number(event.target.value)),
  });

  const save = async (event) => {
    event.preventDefault();
    // Only what was changed, so two administrators do not undo each other.
    const changes = Object.fromEntries(Object.entries(form).filter(([key, value]) => value !== saved[key]));
    setSaving(true);
    setStatus(null);
    try {
      const { data } = await saveSiteSettings(changes);
      setForm(data);
      setSaved(data);
      site.update(data);
      setStatus({ ok: true, text: 'Saved. The whole website now uses these settings.' });
    } catch (error) {
      setStatus({ ok: false, text: errorMessage(error, 'The settings were not saved. Please try again.') });
    } finally {
      setSaving(false);
    }
  };

  const dirty = form && saved && Object.keys(form).some((key) => form[key] !== saved[key]);
  return (
    <section className="panel" aria-labelledby="site-title">
      <h2 id="site-title">Website settings</h2>
      {loaded.loading && <Loading>Fetching the settings</Loading>}
      {loaded.error && <LoadError message={loaded.error} onRetry={loaded.reload} />}
      {form && (
        <form onSubmit={save} className="admin-form">
          {TEXTS.map(([key, label, hint, props]) => (
            <Field key={key} id={key} label={label} hint={hint} value={form[key]} onChange={(event) => change(key, event.target.value)} {...props} />
          ))}
          {CHOICES.map(([title, rows]) => (
            <div key={title} className="rows">
              <h3>{title}</h3>
              {rows.map(([key, legend, options]) => (
                <Choice key={key} name={key} legend={legend} options={options} value={form[key]} onChange={(value) => change(key, value)} />
              ))}
            </div>
          ))}
          <h3>Limits</h3>
          <div className="admin-limits">
            <Field id="max_upload_mb" label="Largest book, in MB" hint="From 1 to 20." max={20} required {...number('max_upload_mb')} />
            <Field
              id="questions_per_minute" label="Questions per minute" max={1000} {...number('questions_per_minute')}
              hint={`For each reader. Empty uses the server's limit${limits ? `: ${limits.questions_per_minute}` : ''}.`}
            />
            <Field
              id="uploads_per_hour" label="Books per hour" max={1000} {...number('uploads_per_hour')}
              hint={`For each reader. Empty uses the server's limit${limits ? `: ${limits.uploads_per_hour}` : ''}.`}
            />
          </div>
          {status && !status.ok && <p className="error-text" role="alert">{status.text}</p>}
          <div className="button-row">
            <button type="submit" className="btn" disabled={saving || !dirty}>{saving ? 'Saving' : 'Save website settings'}</button>
            <span role="status">{status?.ok ? status.text : dirty ? 'You have unsaved changes.' : ''}</span>
          </div>
        </form>
      )}
    </section>
  );
}

function Accounts() {
  const { user: me } = useAuth();
  const [search, setSearch] = useState('');
  const accounts = useLoad(() => getUsers(search.trim()), 'We could not load the accounts.');
  const [status, setStatus] = useState(null);
  const { data, loading, error, reload, setData } = accounts;

  const changeRole = async (account, role) => {
    setStatus(null);
    try {
      await setUserRole(account.id, role);
      setData((now) => ({ ...now, users: now.users.map((u) => (u.id === account.id ? { ...u, role } : u)) }));
      setStatus({ ok: true, text: `${account.name} is now: ${ROLES.find(([id]) => id === role)[1]}.` });
    } catch (failure) {
      setStatus({ ok: false, text: errorMessage(failure, 'The role was not changed. Please try again.') });
    }
  };

  return (
    <section className="panel" aria-labelledby="accounts-title">
      <h2 id="accounts-title">Accounts</h2>
      <form className="admin-search" onSubmit={(event) => { event.preventDefault(); setStatus(null); reload(); }}>
        <div className="field">
          <label htmlFor="account-search">Search by name or email</label>
          <input id="account-search" type="search" maxLength={200} value={search} onChange={(event) => setSearch(event.target.value)} />
        </div>
        <button type="submit" className="btn btn-quiet">Search</button>
      </form>
      <p role="status">{status?.ok ? status.text : ''}</p>
      {status && !status.ok && <p className="error-text" role="alert">{status.text}</p>}
      {loading && <Loading>Fetching the accounts</Loading>}
      {error && <LoadError message={error} onRetry={reload} />}
      {data && !data.users.length && <p className="empty">No account matches your search.</p>}
      {data && data.users.length > 0 && (
        <>
          <ul className="rows">
            {data.users.map((account) => (
              <li key={account.id} className="row">
                <div className="row-text admin-account">
                  <h3>{account.name}{account.id === me?.id && ' (you)'}</h3>
                  <p>{account.email}</p>
                  <p className="soft">{plural(account.books, 'book')}, {plural(account.questions, 'question')}</p>
                </div>
                {/* Nobody can lock themselves out by accident: another administrator has to do it. */}
                <div className="field">
                  <select
                    aria-label={`Role of ${account.name}`} value={account.role} disabled={account.id === me?.id}
                    onChange={(event) => changeRole(account, event.target.value)}
                  >
                    {ROLES.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
                  </select>
                </div>
              </li>
            ))}
          </ul>
          {data.total > data.users.length && (
            <p className="soft">Showing the newest {data.users.length} of {data.total}. Search to find the others.</p>
          )}
        </>
      )}
    </section>
  );
}

export default function Admin() {
  useTitle('Admin');
  const overview = useLoad(getOverview, 'We could not load the overview.');
  return (
    <div className="settings admin">
      <Overview overview={overview} />
      <SiteForm limits={overview.data?.server_limits} />
      <Accounts />
    </div>
  );
}
