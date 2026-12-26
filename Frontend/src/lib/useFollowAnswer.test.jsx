// @vitest-environment jsdom
import { useRef } from 'react';
import { cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { useFollowAnswer } from './useFollowAnswer';

/* A fake page 100px per message: jsdom has no layout. */
let scrolled;
let itself;

function Chat({ messages, pending }) {
  const log = useRef(null);
  useFollowAnswer(log, messages, pending);
  return (
    <div>
      <div ref={log} data-log style={{ overflowY: itself ? 'auto' : 'visible' }}>
        {messages.map((role, i) => <p key={i} className={`message from-${role}`} />)}
        {pending && <p className="message from-ustad" />}
      </div>
    </div>
  );
}

const scrollBy = vi.fn(({ top }) => { scrolled += top; });
const questionTop = () => [...document.querySelectorAll('.from-user')].at(-1).getBoundingClientRect().top;

beforeEach(() => {
  scrolled = 0;
  itself = false;
  scrollBy.mockClear();
  window.scrollBy = scrollBy;
  Element.prototype.scrollBy = scrollBy;
  Element.prototype.getBoundingClientRect = function rect() {
    if (this.dataset.log !== undefined) return { top: itself ? 200 : 200 - scrolled, height: 400 };
    return { top: 200 + 1000 * [...this.parentElement.children].indexOf(this) - scrolled, height: 100 };
  };
});
afterEach(cleanup);

it.each([['the page', false, 20], ['the conversation panel', true, 220]])('scrolls %s to a new question', (_, inside, top) => {
  itself = inside;
  const { rerender } = render(<Chat messages={['user', 'ustad']} />);
  rerender(<Chat messages={['user', 'ustad', 'user']} pending />);
  // The fake reply is 1000px below its question, so the reply wins and is placed half way down.
  const reply = [...document.querySelectorAll('.from-ustad')].at(-1).getBoundingClientRect().top;
  expect(reply).toBe(inside ? 400 : window.innerHeight / 2);
  expect(questionTop()).toBeLessThan(top);
});

it('leaves a reader who scrolled away where they are when the answer comes', () => {
  const { rerender } = render(<Chat messages={['user']} pending />);
  const placed = scrollBy.mock.calls.length;
  scrolled -= 300;
  fireEvent.scroll(window);
  rerender(<Chat messages={['user', 'ustad']} />);
  expect(scrollBy).toHaveBeenCalledTimes(placed);
  rerender(<Chat messages={['user', 'ustad', 'user']} pending />);
  expect(scrollBy).toHaveBeenCalledTimes(placed + 1);
});

it('holds that reader in place when something appears above the conversation', () => {
  const { rerender } = render(<Chat messages={['user']} pending />);
  scrolled -= 300;
  fireEvent.scroll(window);
  const before = questionTop();
  scrolled -= 378;
  rerender(<Chat messages={['user', 'ustad']} />);
  expect(questionTop()).toBe(before);
});

it('follows again when the answer comes to a reader who stayed', () => {
  const { rerender } = render(<Chat messages={['user']} pending />);
  const placed = scrollBy.mock.calls.length;
  rerender(<Chat messages={['user', 'ustad']} />);
  expect(scrollBy).toHaveBeenCalledTimes(placed + 1);
});
