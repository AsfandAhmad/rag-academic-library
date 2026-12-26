import { Link } from 'react-router-dom';
import { bookTitle, readPath } from '../lib/format';

export default function SourceList({ sources }) {
  if (!sources?.length) return null;
  return (
    <section className="sources" aria-label="Sources">
      <h2>Sources</h2>
      <ol>
        {sources.map((source) => (
          <li key={source.index}>
            <Link to={readPath(source.doc_id, source.page)}>
              <span className="source-number">[{source.index}]</span> {bookTitle(source.filename)}, page {source.page}
            </Link>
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
