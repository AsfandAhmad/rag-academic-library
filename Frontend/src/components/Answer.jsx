import { Link } from 'react-router-dom';
import AnswerText from './AnswerText';
import SourceList from './SourceList';

const NEXT_STEPS = {
  not_found: { text: 'Try other words, or add a book that covers this.', to: '/upload', link: 'Add a book' },
  out_of_scope: { text: 'You can widen what I search in your research settings.', to: '/settings', link: 'Research settings' },
  injection: { text: 'Ask me what your books say about a topic and I will find the page.' },
  empty_library: { text: 'Add your first book, then ask me again.', to: '/upload', link: 'Add a book' },
};

/* The body of one reply, for both the chat and a saved chat. A refusal is a normal, calm reply. */
export default function Answer({ result }) {
  if (result.refused) {
    const next = NEXT_STEPS[result.refusal_reason] || NEXT_STEPS.not_found;
    return (
      <div className="refusal">
        <AnswerText text={result.answer} />
        <p>{next.text}</p>
        {next.to && <Link className="btn btn-small" to={next.to}>{next.link}</Link>}
      </div>
    );
  }
  return (
    <>
      <AnswerText text={result.answer} sources={result.sources} />
      {result.mode === 'extractive' && (
        <p className="mode-note">These are direct quotes from your books, because no AI writer is connected.</p>
      )}
      <SourceList sources={result.sources} />
    </>
  );
}
