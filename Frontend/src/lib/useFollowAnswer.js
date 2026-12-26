import { useEffect, useRef } from 'react';

const GAP = 20;
const MOVED = 60;

/* On wide screens the conversation scrolls inside its panel; on phones and tablets the page scrolls. */
const scrollsItself = (log) => /auto|scroll/.test(getComputedStyle(log).overflowY);

/* The part of the screen where messages can be read: below the sticky menu and above the question box. */
function readingArea(log) {
  if (scrollsItself(log)) {
    const { top, height } = log.getBoundingClientRect();
    return { top, height, scroller: log };
  }
  const menu = document.querySelector('.navbar');
  const top = menu ? (parseFloat(getComputedStyle(menu).top) || 0) + menu.offsetHeight : 0;
  const box = log.parentElement.querySelector('.composer')?.offsetHeight ?? 0;
  return { top, height: window.innerHeight - top - box, scroller: window };
}

/* Puts the latest question at the top with its reply below it. A long question gives way to the reply. */
function showLatest(log) {
  const questions = log.querySelectorAll('.from-user');
  const question = questions[questions.length - 1];
  if (!question) return null;
  const area = readingArea(log);
  const reply = question.nextElementSibling;
  const start = question.getBoundingClientRect().top - GAP;
  const latestStart = reply ? reply.getBoundingClientRect().top - area.height / 2 : start;
  area.scroller.scrollBy({ top: Math.max(start, latestStart) - area.top, behavior: 'instant' });
  return question;
}

/* Keeps the newest question and the beginning of its reply in view, unless the reader has scrolled away. */
export function useFollowAnswer(logRef, messages, pending) {
  const followed = useRef({ question: null, placed: 0, now: 0 });

  useEffect(() => {
    const track = () => {
      const { question } = followed.current;
      if (question) followed.current.now = question.getBoundingClientRect().top;
    };
    const log = logRef.current;
    window.addEventListener('scroll', track, { passive: true });
    log.addEventListener('scroll', track, { passive: true });
    return () => {
      window.removeEventListener('scroll', track);
      log.removeEventListener('scroll', track);
    };
  }, [logRef]);

  useEffect(() => {
    if (!messages.length) {
      followed.current = { question: null, placed: 0, now: 0 };
      return;
    }
    const { question: before, placed, now } = followed.current;
    const readerMoved = before?.isConnected && Math.abs(now - placed) > MOVED;
    if (!pending && readerMoved) {
      // The figures above may have come or gone: hold the text the reader is on where it was.
      const shift = before.getBoundingClientRect().top - now;
      if (shift) readingArea(logRef.current).scroller.scrollBy({ top: shift, behavior: 'instant' });
      return;
    }
    const question = showLatest(logRef.current);
    const top = question?.getBoundingClientRect().top ?? 0;
    followed.current = { question, placed: top, now: top };
  }, [logRef, messages, pending]);
}
