// @vitest-environment jsdom
import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import Answer from './Answer';

afterEach(cleanup);
const show = (result) => render(<MemoryRouter><Answer result={result} /></MemoryRouter>);
const source = { index: 1, doc_id: 7, filename: 'Intro_to_IR.pdf', page: 4, excerpt: 'An inverted index maps terms.', score: 0.9 };

describe('Answer', () => {
  it('links each citation to the page it came from', () => {
    show({ answer: 'The **index [1]** maps terms [1].', refused: false, mode: 'llm', sources: [source] });
    const cites = screen.getAllByRole('link', { name: 'Source 1: Intro to IR, page 4' });
    expect(cites).toHaveLength(2);
    expect(cites[0].getAttribute('href')).toBe('/read/7?page=4');
    expect(screen.getByRole('link', { name: '[1] Intro to IR, page 4' }).getAttribute('href')).toBe('/read/7?page=4');
    expect(screen.queryByText(/direct quotes/)).toBeNull();
  });

  it('does not turn an unknown citation number into a link', () => {
    show({ answer: 'A claim [3].', refused: false, mode: 'llm', sources: [source] });
    expect(screen.queryByRole('link', { name: /Source 3/ })).toBeNull();
    expect(screen.getByText(/A claim \[3\]\./)).toBeTruthy();
  });

  it('shows sources of older saved chats as plain text', () => {
    const old = { ...source, doc_id: null, score: null };
    const { container } = show({ answer: 'A claim [1].', refused: false, mode: null, sources: [old, { ...old, index: 2, page: null }] });
    expect(screen.getByText('[1] Intro to IR, page 4')).toBeTruthy();
    expect(screen.getByText('[2] Intro to IR')).toBeTruthy();
    expect(screen.queryByRole('link')).toBeNull();
    expect(container.textContent).not.toMatch(/null|NaN|undefined|%/);
  });

  it('shows markup in an answer as text', () => {
    const { container } = show({ answer: '<img src=x onerror=alert(1)>', refused: false, mode: 'llm', sources: [] });
    expect(container.querySelector('img')).toBeNull();
  });

  it('says when an answer is only quotes', () => {
    show({ answer: 'Quote [1]', refused: false, mode: 'extractive', sources: [source] });
    expect(screen.getByText(/direct quotes from your books/)).toBeTruthy();
  });

  it.each([
    ['not_found', 'Add a book', '/upload'],
    ['empty_library', 'Add a book', '/upload'],
    ['out_of_scope', 'Research settings', '/settings'],
  ])('offers a next step for %s', (reason, link, href) => {
    show({ answer: 'I could not find this in your library.', refused: true, refusal_reason: reason, mode: 'llm', sources: [] });
    expect(screen.getByText('I could not find this in your library.')).toBeTruthy();
    expect(screen.getByRole('link', { name: link }).getAttribute('href')).toBe(href);
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('answers an injection attempt calmly', () => {
    show({ answer: 'I only answer from your books.', refused: true, refusal_reason: 'injection', mode: 'llm', sources: [] });
    expect(screen.queryByRole('link')).toBeNull();
    expect(screen.queryByRole('alert')).toBeNull();
  });
});
