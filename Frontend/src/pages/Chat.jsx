import { useEffect, useRef, useState } from 'react';
import { getMyDocs } from '../apis/axios';
import Answer from '../components/Answer';
import AskBox from '../components/AskBox';
import BookPicker from '../components/BookPicker';
import ErrorBoundary from '../components/ErrorBoundary';
import FeedbackBtn from '../components/FeedbackBtn';
import RelatedFigures from '../components/RelatedFigures';
import UstadFace from '../components/UstadFace';
import { useChat } from '../context/ChatContext';
import { useLoad, useTitle } from '../lib/hooks';
import { useFollowAnswer } from '../lib/useFollowAnswer';
import { UstadKamil } from '../three';

const STARTERS = [
  ['Find research on a topic', 'Find research on '],
  ['Compare two sources', 'Compare what my books say about '],
  ['Summarise a chapter', 'Summarise the chapter on '],
];
const SPEAKING_MS = 4000;
const SLOW_MS = 10000;

function Starters({ onPick }) {
  return (
    <ul className="starters" aria-label="Ways to start">
      {STARTERS.map(([label, text]) => (
        <li key={label}><button type="button" className="starter" onClick={() => onPick(text)}>{label}</button></li>
      ))}
    </ul>
  );
}

function Thinking() {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), SLOW_MS);
    return () => clearTimeout(timer);
  }, []);
  return (
    <div className="message from-ustad">
      <UstadFace />
      <div className="bubble thinking" role="status">
        <p>Searching your books<span aria-hidden="true"><i /><i /><i /></span></p>
        {slow && <p>Still reading. The first question about a book can take a minute or two.</p>}
      </div>
    </div>
  );
}

function Message({ message, onRetry, onShowFigures }) {
  if (message.role === 'user') {
    return <div className="message from-user"><div className="bubble"><span className="sr-only">You asked: </span>{message.text}</div></div>;
  }
  return (
    <div className="message from-ustad">
      <UstadFace />
      {message.role === 'error' ? (
        <div className="bubble" role="alert">
          <p>{message.text}</p>
          <button type="button" className="btn btn-small" onClick={() => onRetry(message.question)}>Try again</button>
        </div>
      ) : (
        <div className="bubble">
          <Answer result={message.result} />
          {onShowFigures && <button type="button" className="chip show-figures" onClick={onShowFigures}>See related figures</button>}
          {!message.result.refused && message.result.query_id && <FeedbackBtn queryId={message.result.query_id} />}
        </div>
      )}
    </div>
  );
}

export default function Chat() {
  const { messages, pending, ask, retry, reset, docIds, setDocIds } = useChat();
  const [draft, setDraft] = useState('');
  const [speaking, setSpeaking] = useState(false);
  const books = useLoad(getMyDocs);
  const input = useRef(null);
  const log = useRef(null);
  const figureBox = useRef(null);
  const seen = useRef(messages.length);
  const latest = messages.findLast((m) => m.role === 'ustad');
  const figures = pending ? [] : latest?.result.figures ?? [];
  useTitle(messages.length ? 'Research chat' : 'New chat');

  const state = pending ? 'thinking' : speaking ? 'speaking' : draft.trim() ? 'listening' : 'idle';

  useFollowAnswer(log, messages, pending);

  useEffect(() => {
    const isNew = messages.length > seen.current;
    seen.current = messages.length;
    if (!isNew || messages.at(-1).role !== 'ustad') return undefined;
    setSpeaking(true);
    const timer = setTimeout(() => setSpeaking(false), SPEAKING_MS);
    return () => clearTimeout(timer);
  }, [messages]);

  // Forget chosen books that have since been deleted.
  useEffect(() => {
    if (!books.data) return;
    setDocIds((now) => {
      const kept = now.filter((id) => books.data.some((doc) => doc.id === id));
      return kept.length === now.length ? now : kept;
    });
  }, [books.data, setDocIds]);

  const type = (text) => {
    setSpeaking(false);
    setDraft(text);
  };
  const pick = (text) => {
    type(text);
    input.current?.focus();
  };
  // On phones and tablets the figures are above the conversation, out of sight.
  const showFigures = () => {
    figureBox.current?.scrollIntoView({ block: 'start' });
    figureBox.current?.focus({ preventScroll: true });
  };
  const send = (text) => {
    ask(text);
    setDraft('');
  };

  return (
    <div className={`chat${messages.length ? ' is-running' : ''}`}>
      <div className="chat-side">
        <section className="panel ustad-panel" aria-label="Ustad Kamil">
          <div className="ustad-figure"><ErrorBoundary silent><UstadKamil state={state} /></ErrorBoundary></div>
          <h2>Ustad Kamil</h2>
          <p>Research librarian</p>
          {!figures.length && <Starters onPick={pick} />}
        </section>
        {figures.length > 0 && (
          <>
            <RelatedFigures figures={figures} boxRef={figureBox} />
            <section className="panel starters-panel"><Starters onPick={pick} /></section>
          </>
        )}
      </div>

      <section className="panel chat-panel">
        <div className="panel-head">
          <h1>{messages.length ? 'Research chat' : 'New chat'}</h1>
          {messages.length > 0 && <button type="button" className="chip" onClick={() => { reset(); input.current?.focus(); }}>New chat</button>}
        </div>
        <div className="chat-log" ref={log} role="log" aria-label="Conversation" tabIndex={0}>
          {messages.length === 0 && (
            <div className="message from-ustad">
              <UstadFace />
              <div className="bubble">
                <p>Assalam o alaikum! What are you researching today? I will search your books and show the page for each answer.</p>
              </div>
            </div>
          )}
          {messages.map((message) => (
            <Message
              key={message.id} message={message} onRetry={retry}
              onShowFigures={figures.length > 0 && message === latest ? showFigures : undefined}
            />
          ))}
          {pending && <Thinking />}
        </div>
        <div className="composer">
          <BookPicker docs={books.data || []} value={docIds} onChange={setDocIds} />
          <AskBox
            label="Tell Ustad your research topic" action="Find" inputRef={input}
            value={draft} onChange={type} onSubmit={send} disabled={pending}
          />
        </div>
      </section>
    </div>
  );
}
