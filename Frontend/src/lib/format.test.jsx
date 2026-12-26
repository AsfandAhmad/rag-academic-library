// @vitest-environment jsdom
import { describe, expect, it } from 'vitest';
import { bookTitle, errorMessage, readPath, shortDate } from './format';

describe('format', () => {
  it('turns file names into titles', () => {
    expect(bookTitle('Intro_to_IR.PDF')).toBe('Intro to IR');
    expect(bookTitle('')).toBe('Untitled book');
  });

  it('builds reader links', () => {
    expect(readPath(3)).toBe('/read/3');
    expect(readPath(3, 12)).toBe('/read/3?page=12');
  });

  it('survives missing or broken dates', () => {
    expect(shortDate(null)).toBe('');
    expect(shortDate('nonsense')).toBe('');
    expect(shortDate('2020-12-26T10:00:00')).toBe('26 Dec 2020');
  });

  it('always gives one plain sentence for an error', () => {
    expect(errorMessage({ response: { data: { detail: 'Too large.' } } })).toBe('Too large.');
    expect(errorMessage({ response: { data: { detail: [{ msg: 'Value error, Pick a role' }] } } })).toBe('Pick a role');
    expect(errorMessage({ isAxiosError: true, message: 'Network Error' })).toMatch(/could not reach the library/);
    expect(errorMessage({ response: { status: 500, data: '<html>' } }, 'Try later.')).toBe('Try later.');
  });
});
