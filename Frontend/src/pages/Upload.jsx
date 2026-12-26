import { useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { getMyDocs, uploadPDFWithProgress } from '../apis/axios';
import { useChat } from '../context/ChatContext';
import { useSite } from '../context/SiteContext';
import { bookTitle, errorMessage, plural, readPath } from '../lib/format';
import { useLoad, useTitle } from '../lib/hooks';

const sizeLabel = (bytes) => (bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`);

const problemWith = (file, maxMb) => {
  if (!/\.pdf$/i.test(file.name)) return `"${file.name}" is not a PDF. Please choose a PDF file.`;
  if (file.size > maxMb * 1024 * 1024) return `"${file.name}" is ${sizeLabel(file.size)}. The limit is ${maxMb} MB.`;
  if (file.size === 0) return `"${file.name}" is empty. Please choose another file.`;
  return '';
};

export default function Upload() {
  useTitle('Add a book');
  const site = useSite();
  const { setDocIds } = useChat();
  const books = useLoad(getMyDocs);
  const picker = useRef(null);
  const [file, setFile] = useState(null);
  const [subject, setSubject] = useState('');
  const [dragging, setDragging] = useState(false);
  const [percent, setPercent] = useState(null);
  const [error, setError] = useState('');
  const [added, setAdded] = useState(null);
  const busy = percent !== null;
  const subjects = [...new Set((books.data || []).map((doc) => doc.category).filter(Boolean))].sort();

  const choose = (files) => {
    if (busy || !files?.length) return;
    const problem = files.length > 1 ? 'Please add one book at a time.' : problemWith(files[0], site.max_upload_mb);
    setError(problem);
    setFile(problem ? null : files[0]);
  };
  const drop = (event) => {
    event.preventDefault();
    setDragging(false);
    choose(event.dataTransfer.files);
  };
  const again = () => {
    setAdded(null);
    setFile(null);
    setSubject('');
  };

  const submit = async (event) => {
    event.preventDefault();
    if (!file || busy) return;
    setError('');
    setPercent(0);
    try {
      const { data } = await uploadPDFWithProgress(file, setPercent, subject.trim());
      setAdded(data);
    } catch (err) {
      setError(errorMessage(err, 'We could not add this book. Please try again.'));
    } finally {
      setPercent(null);
    }
  };

  if (added) {
    const details = [
      plural(added.pages, 'page'),
      added.figures > 0 && plural(added.figures, 'figure'),
    ].filter(Boolean).join(' and ');
    return (
      <section className="panel tall">
        <h1>Add a book</h1>
        <div className="empty-state" role="status">
          <h2>{bookTitle(added.filename)} was added to your library</h2>
          <p>Ustad Kamil read {details} and can now answer from it.</p>
          <div className="button-row">
            <Link className="btn" to="/chat" onClick={() => setDocIds([added.document_id])}>Ask about this book</Link>
            <Link className="btn btn-quiet" to={readPath(added.document_id)}>Open the book</Link>
            <button type="button" className="btn btn-quiet" onClick={again}>Add another book</button>
          </div>
        </div>
      </section>
    );
  }

  if (!site.uploads_enabled) {
    return (
      <section className="panel tall">
        <h1>Add a book</h1>
        <div className="empty-state">
          <p>Adding books is turned off at the moment. You can still read and ask about the books you have.</p>
          <Link className="btn" to="/library">Go to my library</Link>
        </div>
      </section>
    );
  }

  return (
    <section className="panel tall">
      <h1>Add a book</h1>
      <form onSubmit={submit} className="upload">
        <div
          className={`drop-zone${dragging ? ' is-over' : ''}`}
          onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
          onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setDragging(false); }}
          onDrop={drop}
        >
          <p className="drop-title">{file ? file.name : 'Drop your PDF here'}</p>
          <button type="button" className={`btn${file ? ' btn-quiet' : ''}`} onClick={() => picker.current.click()} disabled={busy}>
            {file ? 'Choose a different PDF' : 'Choose PDF'}
          </button>
          <input
            ref={picker} type="file" accept="application/pdf,.pdf" className="sr-only" tabIndex={-1} aria-label="PDF file"
            onChange={(event) => { choose(event.target.files); event.target.value = ''; }}
          />
          <p>{file ? sizeLabel(file.size) : `Up to ${site.max_upload_mb} MB`}</p>
        </div>

        {error && <p className="error-text" role="alert">{error}</p>}

        <div className="field">
          <label htmlFor="subject">Subject (optional)</label>
          <input id="subject" list="subjects" value={subject} maxLength={80} disabled={busy} onChange={(event) => setSubject(event.target.value)} />
          <datalist id="subjects">{subjects.map((name) => <option key={name} value={name} />)}</datalist>
        </div>

        {busy ? (
          <div className="progress" role="status">
            <p>{percent < 100 ? `Sending your book: ${percent}%` : 'Reading your book. A long one can take a few minutes.'}</p>
            <progress max="100" value={percent < 100 ? percent : undefined} aria-label="Upload progress" />
          </div>
        ) : (
          <button type="submit" className="btn upload-button" disabled={!file}>Add to my library</button>
        )}
      </form>
    </section>
  );
}
