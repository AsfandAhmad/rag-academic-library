import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { deleteHistoryItem, getHistoryItem } from '../apis/axios';
import Answer from '../components/Answer';
import ConfirmDialog from '../components/ConfirmDialog';
import FeedbackBtn from '../components/FeedbackBtn';
import RelatedFigures from '../components/RelatedFigures';
import { Loading, LoadError } from '../components/Status';
import { shortDate } from '../lib/format';
import { useLoad, useTitle } from '../lib/hooks';

export default function SavedChat() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { data: chat, loading, error, reload } = useLoad(() => getHistoryItem(id), 'We could not open this chat.');
  const [deleting, setDeleting] = useState(false);
  useTitle(chat?.question || 'Saved chat');

  return (
    <div className="saved-chat">
      <section className="panel tall">
        <p><Link to="/saved">Back to saved chats</Link></p>
        {loading && !chat && <><h1>Saved chat</h1><Loading>Opening the chat</Loading></>}
        {error && <><h1>Saved chat</h1><LoadError message={error} onRetry={reload} /></>}
        {chat && (
          <>
            <h1>{chat.question}</h1>
            <p className="soft">{shortDate(chat.created_at)}</p>
            <div className="bubble">
              <Answer result={chat} />
              {!chat.refused && <FeedbackBtn queryId={Number(id)} />}
            </div>
            <div className="button-row">
              <Link to="/chat" className="btn">Ask another question</Link>
              <button type="button" className="btn btn-quiet" onClick={() => setDeleting(true)}>Delete this chat</button>
            </div>
          </>
        )}
      </section>
      {chat?.figures?.length > 0 && <RelatedFigures figures={chat.figures} />}
      {deleting && (
        <ConfirmDialog
          title="Delete this chat?" confirmLabel="Delete chat" onClose={() => setDeleting(false)}
          onConfirm={async () => {
            await deleteHistoryItem(id);
            navigate('/saved', { replace: true });
          }}
        >
          <p>This question and its answer will be removed. This cannot be undone.</p>
        </ConfirmDialog>
      )}
    </div>
  );
}
