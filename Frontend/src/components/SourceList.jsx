import { Link } from 'react-router-dom';
import { readPath, sourceLabel } from '../lib/format';

export default function SourceList({ sources }) {
  if (!sources?.length) return null;
  return (
    <section className="sources" aria-label="Sources">
      <h2>Sources</h2>
      <ol>
        {sources.map((source, i) => (
          <li key={i}>
            {/* Chats saved by older versions do not know which book a source was. */}
            {source.doc_id
              ? <Link to={readPath(source.doc_id, source.page)}>[{source.index}] {sourceLabel(source)}</Link>
              : <span>{source.index ? `[${source.index}] ` : ''}{sourceLabel(source)}</span>}
            {source.excerpt && (
              <details>
                <summary>Show the passage</summary>
                <blockquote>{source.excerpt}</blockquote>
              </details>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}
