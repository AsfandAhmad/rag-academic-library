import { getMe } from '../apis/axios';
import ErrorBoundary from '../components/ErrorBoundary';
import ResearchSettings from '../components/ResearchSettings';
import { Loading, LoadError } from '../components/Status';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import { useLoad, useTitle } from '../lib/hooks';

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

export default function Settings() {
  useTitle('Settings');
  const { signOut } = useAuth();
  const profile = useLoad(getMe, 'We could not load your profile.');
  const { theme, setTheme, textScale, setTextScale, highContrast, setHighContrast } = useTheme();

  return (
    <div className="settings">
      <section className="panel">
        <h1>Settings</h1>
        <div className="rows">
          <div className="row">
            <div className="row-text">
              <h2>Profile</h2>
              {profile.loading && <Loading>Fetching your profile</Loading>}
              {profile.error && <LoadError message={profile.error} onRetry={profile.reload} />}
              {profile.data && <p>{[profile.data.name, profile.data.email, profile.data.role].join(', ')}</p>}
            </div>
            <div className="row-actions"><button type="button" className="btn btn-quiet" onClick={signOut}>Sign out</button></div>
          </div>
          <Choice
            legend="Text size" name="text-size" value={textScale} onChange={setTextScale}
            options={[[-1, 'Smaller'], [0, 'Default'], [1, 'Large'], [2, 'Largest']]}
          />
          <Choice
            legend="Contrast" name="contrast" value={highContrast} onChange={setHighContrast}
            options={[[false, 'Standard'], [true, 'High']]}
          />
          <Choice
            legend="Theme" name="theme" value={theme} onChange={setTheme}
            options={[['light', 'Day'], ['dark', 'Night']]}
          />
        </div>
      </section>
      <ErrorBoundary><ResearchSettings /></ErrorBoundary>
    </div>
  );
}
