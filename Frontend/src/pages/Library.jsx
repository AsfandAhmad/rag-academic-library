import { useState } from 'react';
import { Link } from 'react-router-dom';
import API, { deleteDoc, getMyDocs, toggleFavorite } from '../apis/axios';
import ConfirmDialog from '../components/ConfirmDialog';
import Icon from '../components/Icon';
import { Loading, LoadError } from '../components/Status';
import { bookTitle, errorMessage, plural, readPath, subjectOf } from '../lib/format';
import { useLoad, useTitle } from '../lib/hooks';

const sizeOf = (doc) => (doc.page_count ? plural(doc.page_count, 'page') : plural(doc.chunk_count || 0, 'part'));

async function download(doc) {
  const { data } = await API.get(`/upload/${doc.id}/download`, { responseType: 'blob' });
  const url = URL.createObjectURL(data);
  const link = Object.assign(document.createElement('a'), { href: url, download: doc.filename });
  link.click();
  URL.revokeObjectURL(url);
}

export default function Library() {
  useTitle('My library');
  const { data: docs, loading, error, reload, setData } = useLoad(getMyDocs, 'We could not load your books.');
  const [search, setSearch] = useState('');
  const [subject, setSubject] = useState('');
  const [deleting, setDeleting] = useState(null);
  const [problem, setProblem] = useState('');
  const [note, setNote] = useState('');

  const subjects = [...new Set((docs || []).map(subjectOf))].sort();
  const words = search.trim().toLowerCase();
  const shown = (docs || []).filter((doc) =>
    (!subject || subjectOf(doc) === subject) && (!words || bookTitle(doc.filename).toLowerCase().includes(words)));

  const attempt = async (action, fallback) => {
    setProblem('');
    try {
      await action();
    } catch (err) {
      setProblem(errorMessage(err, fallback));
    }
  };
  const favourite = (doc) => attempt(async () => {
    const { data } = await toggleFavorite(doc.id);
    setData((now) => now.map((item) => (item.id === doc.id ? { ...item, is_favorite: data.is_favorite } : item)));
  }, 'We could not update that book. Please try again.');

  return (
    <section className="panel tall">
      <div className="panel-head">
        <h1>My library</h1>
        <Link to="/upload" className="btn">Add a book</Link>
      </div>

      {loading && !docs && <Loading>Fetching your books</Loading>}
      {error && <LoadError message={error} onRetry={reload} />}
      {docs?.length === 0 && (
        <div className="empty-state">
          <h2>Your shelves are empty</h2>
          <p>Add a PDF and Ustad Kamil can start answering from it.</p>
          <Link to="/upload" className="btn">Add your first book</Link>
        </div>
      )}

      {docs?.length > 0 && (
        <>
          <div className="filters">
            <div className="field">
              <label htmlFor="book-search">Search by title</label>
              <input id="book-search" type="search" value={search} onChange={(event) => setSearch(event.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="book-subject">Subject</label>
              <select id="book-subject" value={subject} onChange={(event) => setSubject(event.target.value)}>
                <option value="">All subjects</option>
                {subjects.map((name) => <option key={name}>{name}</option>)}
              </select>
            </div>
          </div>
          <p className="sr-only" role="status">{note || `${plural(shown.length, 'book')} shown`}</p>
          {problem && <p className="error-text" role="alert">{problem}</p>}
          {shown.length === 0 ? (
            <div className="empty-state">
              <p>No books match your search.</p>
              <button type="button" className="btn btn-quiet" onClick={() => { setSearch(''); setSubject(''); }}>Show all books</button>
            </div>
          ) : (
            <ul className="rows">
              {shown.map((doc) => {
                const title = bookTitle(doc.filename);
                return (
                  <li key={doc.id} className="row">
                    <div className="row-text">
                      <h2>{title}</h2>
                      <p>{subjectOf(doc)}, {sizeOf(doc)}</p>
                    </div>
                    <div className="row-actions">
                      <button
                        type="button" className="icon-button" aria-pressed={Boolean(doc.is_favorite)}
                        aria-label={`Favourite ${title}`} title="Favourite" onClick={() => favourite(doc)}
                      >
                        <Icon name="star" filled={doc.is_favorite} />
                      </button>
                      <button
                        type="button" className="icon-button" aria-label={`Download ${title}`} title="Download"
                        onClick={() => attempt(() => download(doc), 'We could not download that book. Please try again.')}
                      >
                        <Icon name="download" />
                      </button>
                      <button type="button" className="icon-button" aria-label={`Delete ${title}`} title="Delete" onClick={() => setDeleting(doc)}>
                        <Icon name="trash" />
                      </button>
                      <Link className="btn" to={readPath(doc.id)} aria-label={`Open ${title}`}>Open</Link>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </>
      )}

      {deleting && (
        <ConfirmDialog
          title="Delete this book?" confirmLabel="Delete book" onClose={() => setDeleting(null)}
          onConfirm={async () => {
            await deleteDoc(deleting.id);
            setData((now) => now.filter((doc) => doc.id !== deleting.id));
            setNote(`${bookTitle(deleting.filename)} was deleted`);
          }}
        >
          <p><strong>{bookTitle(deleting.filename)}</strong> will be removed from your library, and Ustad Kamil will stop using it. This cannot be undone.</p>
        </ConfirmDialog>
      )}
    </section>
  );
}
