import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { getHistory, getMyDocs } from '../apis/axios';
import AskBox from '../components/AskBox';
import ErrorBoundary from '../components/ErrorBoundary';
import { Loading, LoadError } from '../components/Status';
import { useChat } from '../context/ChatContext';
import { useSite } from '../context/SiteContext';
import { bookTitle, readPath } from '../lib/format';
import { useLoad, useTitle } from '../lib/hooks';
import { DragonLamp } from '../three';

const newestFirst = (a, b) => String(b.uploaded_at || '').localeCompare(String(a.uploaded_at || ''));

/* "DataMining" reads better, and wraps better on the shelf, as "Data Mining". */
const words = (title) => title.replace(/([a-z])([A-Z])/g, '$1 $2');

export default function Home() {
  useTitle('Home');
  const site = useSite();
  const navigate = useNavigate();
  const { ask, pending } = useChat();
  const [question, setQuestion] = useState('');
  const books = useLoad(getMyDocs, 'We could not load your books.');
  const history = useLoad(getHistory, 'We could not load your questions.');
  const shelf = [...(books.data || [])].sort(newestFirst).slice(0, 5);

  const submit = (text) => {
    ask(text);
    navigate('/chat');
  };

  return (
    <div className="home">
      <section className="panel hero">
        <h1>Ancient wisdom.<br />Ask it anything.</h1>
        {site.tagline && <p>{site.tagline}</p>}
        <AskBox
          label="Type your question here" action="Ask"
          value={question} onChange={setQuestion} onSubmit={submit} disabled={pending}
        />
      </section>
      <div className="home-dragon"><ErrorBoundary silent><DragonLamp /></ErrorBoundary></div>

      <section className="panel shelf-panel">
        <div className="panel-head">
          <h2>Your books</h2>
          {books.data?.length > 0 && <Link to="/library">See all {books.data.length}</Link>}
        </div>
        {books.loading && <Loading>Fetching your books</Loading>}
        {books.error && <LoadError message={books.error} onRetry={books.reload} />}
        {books.data?.length === 0 && (
          <p className="empty">Your library is empty. Add a PDF and Ustad Kamil can start answering from it.</p>
        )}
        {shelf.length > 0 && (
          <ul className="shelf">
            {shelf.map((doc, i) => (
              <li key={doc.id}>
                <Link to={readPath(doc.id)} className={`book book-${i}`} title={bookTitle(doc.filename)}>
                  <span className="book-body" aria-hidden="true"><i className="book-front" /><i className="book-spine" /><i className="book-top" /></span>
                  <span className="book-title">{words(bookTitle(doc.filename))}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="panel side-panel">
        <h2>Add a book</h2>
        {site.uploads_enabled
          ? <Link to="/upload" className="btn">Upload a PDF</Link>
          : <p className="empty">Adding books is turned off at the moment.</p>}
        <h2>Recent questions</h2>
        {history.loading && <Loading>Fetching your questions</Loading>}
        {history.error && <LoadError message={history.error} onRetry={history.reload} />}
        {history.data?.length === 0 && <p className="empty">Questions you ask will appear here.</p>}
        {history.data?.length > 0 && (
          <ul className="recent">
            {history.data.slice(0, 4).map((item) => (
              <li key={item.id}><Link to={`/saved/${item.id}`}>{item.question}</Link></li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
