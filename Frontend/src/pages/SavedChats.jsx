import { useState } from 'react';
import { Link } from 'react-router-dom';
import { clearHistory, deleteHistoryItem, getHistory } from '../apis/axios';
import ConfirmDialog from '../components/ConfirmDialog';
import Icon from '../components/Icon';
import { Loading, LoadError } from '../components/Status';
import { shortDate } from '../lib/format';
import { useLoad, useTitle } from '../lib/hooks';

export default function SavedChats() {
  useTitle('Saved chats');
  const { data: chats, loading, error, reload, setData } = useLoad(getHistory, 'We could not load your saved chats.');
  const [deleting, setDeleting] = useState(null);
  const [clearing, setClearing] = useState(false);

  return (
    <section className="panel tall">
      <div className="panel-head">
        <h1>Saved chats</h1>
        {chats?.length > 0 && <button type="button" className="btn btn-quiet" onClick={() => setClearing(true)}>Clear all</button>}
      </div>

      {loading && !chats && <Loading>Fetching your chats</Loading>}
      {error && <LoadError message={error} onRetry={reload} />}
      {chats?.length === 0 && (
        <div className="empty-state">
          <h2>No saved chats yet</h2>
          <p>Every question you ask Ustad Kamil is kept here with its answer.</p>
          <Link to="/chat" className="btn">Ask a question</Link>
        </div>
      )}
      {chats?.length > 0 && (
        <ul className="rows">
          {chats.map((chat) => (
            <li key={chat.id} className="row">
              <div className="row-text">
                <h2>{chat.question}</h2>
                <p>{shortDate(chat.created_at)}{chat.refused && ', not answered'}</p>
              </div>
              <div className="row-actions">
                <button type="button" className="icon-button" aria-label={`Delete ${chat.question}`} title="Delete" onClick={() => setDeleting(chat)}>
                  <Icon name="trash" />
                </button>
                <Link className="btn" to={`/saved/${chat.id}`} aria-label={`View ${chat.question}`}>View</Link>
              </div>
            </li>
          ))}
        </ul>
      )}

      {deleting && (
        <ConfirmDialog
          title="Delete this chat?" confirmLabel="Delete chat" onClose={() => setDeleting(null)}
          onConfirm={async () => {
            await deleteHistoryItem(deleting.id);
            setData((now) => now.filter((chat) => chat.id !== deleting.id));
          }}
        >
          <p>"{deleting.question}" and its answer will be removed. This cannot be undone.</p>
        </ConfirmDialog>
      )}
      {clearing && (
        <ConfirmDialog
          title="Clear all saved chats?" confirmLabel="Clear all chats" onClose={() => setClearing(false)}
          onConfirm={async () => {
            await clearHistory();
            setData([]);
          }}
        >
          <p>Every saved question and answer will be removed. Your books stay in your library. This cannot be undone.</p>
        </ConfirmDialog>
      )}
    </section>
  );
}
