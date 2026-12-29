// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';

const api = vi.hoisted(() => ({}));
vi.mock('./apis/axios', () => {
  const names = ['getMe', 'getMyDocs', 'getHistory', 'getHistoryItem', 'askQuestion', 'loginUser', 'registerUser', 'deleteDoc',
    'toggleFavorite', 'uploadPDFWithProgress', 'deleteHistoryItem', 'clearHistory', 'submitFeedback',
    'getSite', 'getSiteSettings', 'saveSiteSettings', 'getOverview', 'getUsers', 'setUserRole'];
  names.forEach((name) => { api[name] = vi.fn(); });
  api.client = { interceptors: { response: { use: vi.fn() } }, get: vi.fn() };
  return { ...api, default: api.client };
});
vi.mock('./three', () => ({
  SceneBackground: () => null,
  DragonLamp: () => null,
  UstadKamil: ({ state }) => <div data-testid="ustad" data-state={state} />,
}));

const { default: App } = await import('../App');
await import('./lib/session');
const onApiError = api.client.interceptors.response.use.mock.calls[0][1];

const USER = { id: 1, name: 'Demo User', email: 'demo@example.com', role: 'faculty' };
const DOCS = [
  { id: 1, filename: 'Intro_to_IR.pdf', category: 'Computer Science', page_count: 42, uploaded_at: '2026-01-02T00:00:00' },
  { id: 2, filename: 'Linear_Algebra.pdf', category: 'Mathematics', page_count: 35, uploaded_at: '2026-01-01T00:00:00' },
];
const REPLY = {
  query_id: 5, question: 'q', answer: 'An index maps terms [1].', refused: false, refusal_reason: null, mode: 'llm', figures: [],
  sources: [{ index: 1, doc_id: 1, filename: 'Intro_to_IR.pdf', page: 4, excerpt: 'x', score: 0.9 }],
};

function open(path, signedIn = true) {
  if (signedIn) {
    localStorage.setItem('token', 't');
    localStorage.setItem('user', JSON.stringify(USER));
  }
  window.history.pushState({}, '', path);
  return render(<App />);
}

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  Object.values(api).forEach((fn) => fn.mockReset?.());
  api.getMe.mockResolvedValue({ data: USER });
  api.getSite.mockResolvedValue({ data: {} });
  api.getMyDocs.mockResolvedValue({ data: DOCS });
  api.getHistory.mockResolvedValue({ data: [{ id: 3, question: 'What is an index?', answer: '', refused: false, created_at: '2026-01-02T00:00:00' }] });
  api.askQuestion.mockResolvedValue({ data: REPLY });
  window.scrollTo = () => {};
  window.scrollBy = () => {};
});
afterEach(cleanup);

describe('website settings', () => {
  const SITE = {
    site_name: 'Dar ul Kutub', tagline: 'Read more', announcement: 'Closed on Friday', allow_registration: false,
    uploads_enabled: false, asking_enabled: true, max_upload_mb: 5, default_theme: 'light', show_3d: true,
  };
  const ADMIN_ONLY = { questions_per_minute: null, uploads_per_hour: null, default_strictness: 'balanced', default_answer_length: 'medium' };
  const ACCOUNTS = [{ id: 1, name: 'Boss', email: 'boss@example.com', role: 'admin', books: 1, questions: 2 },
    { id: 2, name: 'Sara', email: 'sara@example.com', role: 'student', books: 0, questions: 1 }];

  function openAdmin(role = 'admin') {
    api.getSiteSettings.mockResolvedValue({ data: { ...SITE, ...ADMIN_ONLY } });
    api.getOverview.mockResolvedValue({ data: { users: 2, books: 1, questions: 3, helpful: 0, not_helpful: 0, answers_by: 'quotes',
      vectors_in: 'local', server_limits: { questions_per_minute: '20 every 1 minute', uploads_per_hour: '30 every 60 minutes' } } });
    api.getUsers.mockResolvedValue({ data: { total: 2, users: ACCOUNTS } });
    api.saveSiteSettings.mockImplementation(async (data) => ({ data: { ...SITE, ...ADMIN_ONLY, ...data } }));
    localStorage.setItem('token', 't');
    localStorage.setItem('user', JSON.stringify({ ...USER, role }));
    window.history.pushState({}, '', '/admin');
    render(<App />);
  }

  it('changes the name, theme, announcement and sign-up link', async () => {
    api.getSite.mockResolvedValue({ data: SITE });
    open('/login', false);
    expect(await screen.findByRole('heading', { name: 'Dar ul Kutub' })).toBeTruthy();
    expect(screen.getByRole('note').textContent).toBe('Closed on Friday');
    await waitFor(() => expect(document.title).toBe('Sign in | Dar ul Kutub'));
    expect(document.documentElement.classList.contains('light')).toBe(true);
    expect(localStorage.getItem('mkTheme')).toBeNull();
    expect(screen.queryByRole('button', { name: /create an account/i })).toBeNull();
  });

  it('lets a reader keep a theme of their own', async () => {
    localStorage.setItem('mkTheme', 'dark');
    api.getSite.mockResolvedValue({ data: SITE });
    open('/login', false);
    await screen.findByRole('note');
    expect(document.documentElement.classList.contains('light')).toBe(false);
  });

  it('replaces the upload form when uploads are off', async () => {
    api.getSite.mockResolvedValue({ data: SITE });
    open('/upload');
    expect(await screen.findByText(/adding books is turned off/i)).toBeTruthy();
  });

  it('hides the admin page and link from everyone else', async () => {
    openAdmin('faculty');
    expect(await screen.findByRole('heading', { name: /not|find/i })).toBeTruthy();
    expect(screen.queryByRole('link', { name: 'Admin' })).toBeNull();
    expect(api.getSiteSettings).not.toHaveBeenCalled();
  });

  it('saves only what changed and updates the website at once', async () => {
    openAdmin();
    fireEvent.change(await screen.findByLabelText('Website name'), { target: { value: 'New Name' } });
    fireEvent.change(screen.getByLabelText('Questions per minute'), { target: { value: '5' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save website settings' }));
    expect(await screen.findByText(/^Saved/)).toBeTruthy();
    expect(api.saveSiteSettings).toHaveBeenCalledWith({ site_name: 'New Name', questions_per_minute: 5 });
    await waitFor(() => expect(document.title).toBe('Admin | New Name'));
  });

  it('explains a failed save and keeps what was typed', async () => {
    openAdmin();
    api.saveSiteSettings.mockRejectedValue({ response: { status: 422, data: { detail: 'The name is wrong.' } } });
    fireEvent.change(await screen.findByLabelText('Website name'), { target: { value: 'New Name' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save website settings' }));
    expect((await screen.findByRole('alert')).textContent).toBe('The name is wrong.');
    expect(screen.getByLabelText('Website name').value).toBe('New Name');
  });

  it('changes a role, but not your own', async () => {
    openAdmin();
    api.setUserRole.mockResolvedValue({ data: {} });
    fireEvent.change(await screen.findByLabelText('Role of Sara'), { target: { value: 'faculty' } });
    expect(await screen.findByText('Sara is now: Faculty.')).toBeTruthy();
    expect(api.setUserRole).toHaveBeenCalledWith(2, 'faculty');
    expect(screen.getByLabelText('Role of Boss').disabled).toBe(true);
  });
});

describe('signing in', () => {
  it('sends a signed-out reader to sign in', async () => {
    open('/library', false);
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeTruthy();
    expect(document.title).toBe('Sign in | Maktab e Hikmat');
  });

  it('shows why a sign-in failed', async () => {
    api.loginUser.mockRejectedValue({ response: { status: 401, data: { detail: 'Invalid email or password' } } });
    open('/login', false);
    fireEvent.change(screen.getByLabelText('Email address'), { target: { value: 'a@b.co' } });
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'nope' } });
    fireEvent.click(screen.getByRole('button', { name: 'Enter the library' }));
    expect((await screen.findByRole('alert')).textContent).toBe('Invalid email or password');
  });

  it('explains an expired session and returns to the same page', async () => {
    window.history.pushState({}, '', '/library');
    await expect(onApiError({ response: { status: 401 } })).rejects.toBeTruthy();
    api.loginUser.mockResolvedValue({ data: { access_token: 'new', user: USER } });
    open('/login', false);
    expect(screen.getByText(/Your session has ended/)).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Enter the library' }));
    fireEvent.submit(screen.getByRole('button', { name: /Enter the library|One moment/ }).closest('form'));
    expect(await screen.findByRole('heading', { name: 'My library' })).toBeTruthy();
    expect(sessionStorage.getItem('mkSignInReason')).toBeNull();
  });

  it('checks that the two new passwords match', async () => {
    open('/login', false);
    fireEvent.click(screen.getByRole('button', { name: /Create an account/ }));
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'one' } });
    fireEvent.change(screen.getByLabelText('Confirm password'), { target: { value: 'two' } });
    fireEvent.submit(screen.getByRole('button', { name: 'Create account' }).closest('form'));
    expect((await screen.findByRole('alert')).textContent).toMatch(/do not match/);
    expect(api.registerUser).not.toHaveBeenCalled();
  });
});

describe('asking', () => {
  it('carries the question from Home into the chat and asks it once', async () => {
    open('/dashboard');
    fireEvent.change(await screen.findByLabelText('Type your question here'), { target: { value: 'What is an index?' } });
    fireEvent.click(screen.getByRole('button', { name: 'Ask' }));
    expect(await screen.findByRole('heading', { name: 'Research chat' })).toBeTruthy();
    expect(await screen.findByRole('link', { name: 'Source 1: Intro to IR, page 4' })).toBeTruthy();
    expect(api.askQuestion).toHaveBeenCalledTimes(1);
    expect(api.askQuestion).toHaveBeenCalledWith('What is an index?', []);
  });

  it('listens, thinks, then speaks', async () => {
    let answer;
    api.askQuestion.mockReturnValue(new Promise((resolve) => { answer = resolve; }));
    open('/chat');
    const box = await screen.findByLabelText('Tell Ustad your research topic');
    const state = () => screen.getByTestId('ustad').dataset.state;
    expect(state()).toBe('idle');
    fireEvent.change(box, { target: { value: 'index' } });
    expect(state()).toBe('listening');
    fireEvent.click(screen.getByRole('button', { name: 'Find' }));
    expect(state()).toBe('thinking');
    answer({ data: REPLY });
    await waitFor(() => expect(state()).toBe('speaking'));
  });

  it('stays calm while a first answer is slow', async () => {
    api.askQuestion.mockReturnValue(new Promise(() => {}));
    open('/chat');
    const box = await screen.findByLabelText('Tell Ustad your research topic');
    vi.useFakeTimers();
    try {
      fireEvent.change(box, { target: { value: 'index' } });
      fireEvent.click(screen.getByRole('button', { name: 'Find' }));
      expect(screen.queryByText(/Still reading/)).toBeNull();
      act(() => { vi.advanceTimersByTime(60000); });
      expect(screen.getByText(/Still reading/)).toBeTruthy();
      expect(screen.queryByRole('alert')).toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });

  it('searches only the chosen books', async () => {
    open('/chat');
    fireEvent.click(await screen.findByRole('button', { name: /All my books/ }));
    fireEvent.click(screen.getByRole('checkbox', { name: /Linear Algebra/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Done' }));
    fireEvent.change(screen.getByLabelText('Tell Ustad your research topic'), { target: { value: 'matrices' } });
    fireEvent.click(screen.getByRole('button', { name: 'Find' }));
    await waitFor(() => expect(api.askQuestion).toHaveBeenCalledWith('matrices', [2]));
  });

  it('keeps the question and offers a retry when the request fails', async () => {
    api.askQuestion.mockRejectedValueOnce({ response: { status: 429, data: { detail: 'Please wait a minute.' } } });
    open('/chat');
    fireEvent.change(await screen.findByLabelText('Tell Ustad your research topic'), { target: { value: 'index' } });
    fireEvent.click(screen.getByRole('button', { name: 'Find' }));
    expect((await screen.findByRole('alert')).textContent).toMatch('Please wait a minute.');
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByRole('link', { name: /Source 1/ })).toBeTruthy();
    expect(screen.getAllByText('index')).toHaveLength(1);
  });
});

describe('library, upload and saved chats', () => {
  it('filters books and deletes one only after confirmation', async () => {
    api.deleteDoc.mockResolvedValue({ data: {} });
    open('/library');
    await screen.findByText('Linear Algebra');
    fireEvent.change(screen.getByLabelText('Subject'), { target: { value: 'Mathematics' } });
    expect(screen.queryByText('Intro to IR')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Delete Linear Algebra' }));
    expect(api.deleteDoc).not.toHaveBeenCalled();
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete book' }));
    await waitFor(() => expect(screen.queryByText('Linear Algebra')).toBeNull());
    expect(api.deleteDoc).toHaveBeenCalledWith(2);
  });

  it('refuses a file that is not a PDF, then uploads one', async () => {
    api.uploadPDFWithProgress.mockResolvedValue({ data: { filename: 'My_Book.pdf', pages: 3, chunks: 4, figures: 1, document_id: 8 } });
    open('/upload');
    const picker = await screen.findByLabelText('PDF file');
    fireEvent.change(picker, { target: { files: [new File(['x'], 'notes.txt')] } });
    expect(screen.getByRole('alert').textContent).toMatch(/not a PDF/);
    fireEvent.change(picker, { target: { files: [new File(['%PDF'], 'My_Book.pdf', { type: 'application/pdf' })] } });
    expect(screen.queryByRole('alert')).toBeNull();
    fireEvent.change(screen.getByLabelText('Subject (optional)'), { target: { value: 'History' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add to my library' }));
    expect(await screen.findByText('My Book was added to your library')).toBeTruthy();
    expect(api.uploadPDFWithProgress.mock.calls[0][2]).toBe('History');
    expect(screen.getByRole('link', { name: 'Open the book' }).getAttribute('href')).toBe('/read/8');
  });

  it('opens a saved chat with its full answer', async () => {
    api.getHistoryItem.mockResolvedValue({ data: { ...REPLY, question: 'What is an index?', created_at: '2026-01-02T00:00:00' } });
    open('/saved');
    fireEvent.click(await screen.findByRole('link', { name: 'View What is an index?' }));
    expect(await screen.findByRole('link', { name: 'Source 1: Intro to IR, page 4' })).toBeTruthy();
    expect(api.getHistoryItem).toHaveBeenCalledWith('3');
  });

  it('shows a load error with a way to retry', async () => {
    api.getMyDocs.mockRejectedValueOnce({ response: { status: 500, data: {} } });
    open('/library');
    fireEvent.click(await screen.findByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('Intro to IR')).toBeTruthy();
  });
});

describe('settings and navigation', () => {
  it('changes theme, contrast and text size and remembers them', async () => {
    open('/settings');
    fireEvent.click(await screen.findByRole('radio', { name: 'Day' }));
    fireEvent.click(screen.getByRole('radio', { name: 'High' }));
    fireEvent.click(screen.getByRole('radio', { name: 'Largest' }));
    const root = document.documentElement;
    expect(root.classList.contains('light')).toBe(true);
    expect(root.classList.contains('high-contrast')).toBe(true);
    expect(root.style.getPropertyValue('--mk-text-zoom')).toBe('1.25');
    expect(localStorage.getItem('mkTheme')).toBe('light');
  });

  it('forgets the chat on sign out', async () => {
    open('/chat');
    fireEvent.change(await screen.findByLabelText('Tell Ustad your research topic'), { target: { value: 'index' } });
    fireEvent.click(screen.getByRole('button', { name: 'Find' }));
    await screen.findByRole('link', { name: /Source 1/ });
    expect(sessionStorage.getItem('mkChat')).toContain('index');
    fireEvent.click(screen.getByRole('button', { name: 'Sign out' }));
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeTruthy();
    expect(sessionStorage.getItem('mkChat')).toBeNull();
    expect(localStorage.getItem('token')).toBeNull();
  });

  it('has a page for unknown addresses', async () => {
    open('/nowhere');
    expect(await screen.findByRole('heading', { name: /not on our shelves/ })).toBeTruthy();
  });
});
