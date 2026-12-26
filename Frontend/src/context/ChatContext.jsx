import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { askQuestion } from '../apis/axios';
import { errorMessage } from '../lib/format';
import { useAuth } from './AuthContext';

const ChatContext = createContext();
export const useChat = () => useContext(ChatContext);

const STORE = 'mkChat';
const load = (userId) => {
  try {
    const saved = JSON.parse(sessionStorage.getItem(STORE));
    return saved && saved.userId === userId ? saved.messages : [];
  } catch {
    return [];
  }
};

/* Lives above the pages, so an answer still arrives if the reader leaves the chat to check a book. */
export function ChatProvider({ children }) {
  const { signedIn, user } = useAuth();
  const userId = user?.id ?? null;
  const [messages, setMessages] = useState(() => load(userId));
  const [pending, setPending] = useState(false);
  const [docIds, setDocIds] = useState([]);
  const run = useRef(0);
  const owner = useRef(userId);

  const reset = useCallback(() => {
    run.current += 1;
    sessionStorage.removeItem(STORE);
    setMessages([]);
    setPending(false);
  }, []);

  useEffect(() => {
    if (owner.current === userId) return;
    // The name can arrive after the token; only a real change of reader clears the chat.
    if (owner.current !== null || !signedIn) {
      reset();
      setDocIds([]);
    } else {
      setMessages((now) => (now.length ? now : load(userId)));
    }
    owner.current = userId;
  }, [userId, signedIn, reset]);

  useEffect(() => {
    try {
      if (!signedIn) sessionStorage.removeItem(STORE);
      else if (messages.length) sessionStorage.setItem(STORE, JSON.stringify({ userId, messages }));
    } catch { /* storage full or blocked: the chat still works until the page is reloaded */ }
  }, [messages, signedIn, userId]);

  const ask = useCallback(async (text) => {
    const question = text.trim();
    if (!question) return;
    const mine = ++run.current;
    const id = `${Date.now()}-${mine}`;
    setPending(true);
    setMessages((now) => [...now.filter((m) => m.role !== 'error'), { id: `q${id}`, role: 'user', text: question }]);
    try {
      const { data } = await askQuestion(question, docIds);
      if (mine !== run.current) return;
      setMessages((now) => [...now, { id: `a${id}`, role: 'ustad', result: data }]);
    } catch (error) {
      if (mine !== run.current) return;
      setMessages((now) => [...now, {
        id: `e${id}`, role: 'error', question,
        text: errorMessage(error, 'Ustad Kamil could not answer just now. Please try again.'),
      }]);
    }
    setPending(false);
  }, [docIds]);

  const retry = useCallback((question) => {
    // Drop the failed pair so the question is not shown twice.
    setMessages((now) => {
      const kept = now.filter((m) => m.role !== 'error');
      return kept.at(-1)?.role === 'user' ? kept.slice(0, -1) : kept;
    });
    ask(question);
  }, [ask]);

  const value = useMemo(
    () => ({ messages, pending, ask, retry, reset, docIds, setDocIds }),
    [messages, pending, ask, retry, reset, docIds],
  );
  return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>;
}
