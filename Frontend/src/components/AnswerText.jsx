import { Link } from 'react-router-dom';
import { bookTitle, readPath } from '../lib/format';

const TOKEN = /(\*\*[^*\n]+\*\*|\[\d+\](?!\())/g;

function inline(text, sources) {
  return text.split(TOKEN).map((part, i) => {
    const cite = /^\[(\d+)\]$/.exec(part);
    if (cite) {
      const source = sources.find((s) => s.index === Number(cite[1]));
      if (!source) return part;
      return (
        <Link
          key={i} className="cite" to={readPath(source.doc_id, source.page)}
          aria-label={`Source ${source.index}: ${bookTitle(source.filename)}, page ${source.page}`}
          title={`${bookTitle(source.filename)}, page ${source.page}`}
        >
          [{source.index}]
        </Link>
      );
    }
    if (part.length > 4 && part.startsWith('**') && part.endsWith('**')) {
      return <strong key={i}>{inline(part.slice(2, -2), sources)}</strong>;
    }
    return part;
  });
}

const BULLET = /^\s*[-*•]\s+/;
const NUMBER = /^\s*\d+[.)]\s+/;

/* Renders the small amount of formatting answers use: paragraphs, lists, bold and [n] citations. */
export default function AnswerText({ text, sources = [] }) {
  const blocks = [];
  (text || '').split('\n').forEach((line) => {
    const kind = BULLET.test(line) ? 'ul' : NUMBER.test(line) ? 'ol' : 'p';
    const last = blocks.at(-1);
    if (!line.trim()) {
      blocks.push(null);
    } else if (kind !== 'p') {
      const item = line.replace(kind === 'ul' ? BULLET : NUMBER, '');
      if (last?.kind === kind) last.lines.push(item);
      else blocks.push({ kind, lines: [item], start: kind === 'ol' ? parseInt(line, 10) : undefined });
    } else {
      const clean = line.replace(/^#{1,6}\s+/, '');
      if (last?.kind === 'p') last.lines.push(clean);
      else blocks.push({ kind, lines: [clean] });
    }
  });

  return (
    <div className="answer-text">
      {blocks.filter(Boolean).map((block, i) => {
        if (block.kind === 'p') {
          return <p key={i}>{block.lines.map((line, j) => <span key={j}>{j > 0 && <br />}{inline(line, sources)}</span>)}</p>;
        }
        const List = block.kind;
        return <List key={i} start={block.start}>{block.lines.map((line, j) => <li key={j}>{inline(line, sources)}</li>)}</List>;
      })}
    </div>
  );
}
