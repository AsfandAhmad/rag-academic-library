import { useState } from 'react';
import { Link } from 'react-router-dom';
import { bookTitle, plural, subjectOf } from '../lib/format';
import Dialog from './Dialog';
import Icon from './Icon';

/* Chooses which books the next question searches. An empty list means all of them. */
export default function BookPicker({ docs, value, onChange }) {
  const [open, setOpen] = useState(false);
  const [picked, setPicked] = useState([]);

  if (!docs.length) return null;
  const start = () => {
    setPicked(value);
    setOpen(true);
  };
  const flip = (id) => setPicked((now) => (now.includes(id) ? now.filter((x) => x !== id) : [...now, id]));
  const only = value.length === 1 && docs.find((doc) => doc.id === value[0]);
  const label = only ? bookTitle(only.filename) : value.length ? plural(value.length, 'book') : 'All my books';

  return (
    <>
      <button type="button" className="chip picker-button" onClick={start}>
        <Icon name="book" /><span>Searching: {label}</span>
      </button>
      {open && (
        <Dialog
          title="Choose books to search" onClose={() => setOpen(false)}
          actions={(
            <>
              <button type="button" className="btn btn-quiet" onClick={() => setPicked([])}>Search all books</button>
              <button type="button" className="btn" onClick={() => { onChange(picked); setOpen(false); }}>Done</button>
            </>
          )}
        >
          <p>Tick the books Ustad Kamil should use. With none ticked he searches them all.</p>
          <ul className="pick-list">
            {docs.map((doc) => (
              <li key={doc.id}>
                <label>
                  <input type="checkbox" checked={picked.includes(doc.id)} onChange={() => flip(doc.id)} />
                  <span><strong>{bookTitle(doc.filename)}</strong><small>{subjectOf(doc)}</small></span>
                </label>
              </li>
            ))}
          </ul>
          <p>Your <Link to="/settings">research settings</Link> still apply.</p>
        </Dialog>
      )}
    </>
  );
}
