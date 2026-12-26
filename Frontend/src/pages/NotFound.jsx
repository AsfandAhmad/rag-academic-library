import { Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useTitle } from '../lib/hooks';

export default function NotFound() {
  useTitle('Page not found');
  const { signedIn } = useAuth();
  return (
    <section className="panel notice">
      <h1>This page is not on our shelves</h1>
      <p>The address may be mistyped, or the page may have moved.</p>
      <Link className="btn" to={signedIn ? '/dashboard' : '/login'}>{signedIn ? 'Go to Home' : 'Go to sign in'}</Link>
    </section>
  );
}
