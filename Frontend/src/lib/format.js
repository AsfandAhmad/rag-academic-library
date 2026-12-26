/* "intro_to_retrieval.pdf" -> "intro to retrieval" */
export const bookTitle = (filename = '') =>
  filename.replace(/\.pdf$/i, '').replace(/_+/g, ' ').trim() || 'Untitled book';

export const subjectOf = (doc) => doc.category?.trim() || 'No subject';

export const plural = (count, word) => `${count} ${word}${count === 1 ? '' : 's'}`;

/* API times are UTC without a zone marker. */
export function shortDate(iso) {
  if (!iso) return '';
  const date = new Date(/(Z|[+-]\d\d:\d\d)$/.test(iso) ? iso : `${iso}Z`);
  if (Number.isNaN(date.getTime())) return '';
  const sameYear = date.getFullYear() === new Date().getFullYear();
  return date.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', ...(sameYear ? {} : { year: 'numeric' }) });
}

export const sourceLabel = (source) => `${bookTitle(source.filename)}${source.page ? `, page ${source.page}` : ''}`;

export const readPath = (docId, page) => `/read/${docId}${page ? `?page=${page}` : ''}`;

/* One plain sentence for any failed request. */
export function errorMessage(error, fallback = 'Something went wrong. Please try again.') {
  const detail = error?.response?.data?.detail;
  if (typeof detail === 'string' && detail) return detail;
  if (Array.isArray(detail) && detail.length) {
    return detail.map((item) => String(item.msg || '').replace(/^Value error, /, '')).filter(Boolean).join('. ') || fallback;
  }
  if (error?.code === 'ECONNABORTED') return 'This took too long. Please try again.';
  if (error && !error.response && error.isAxiosError) {
    return 'We could not reach the library. Check your connection and try again.';
  }
  return fallback;
}
