// A stand-in for the backend that follows docs/CONTRACTS.md. It keeps state for one test and
// records every call, so tests can check what the page really sent.
export const API = 'http://127.0.0.1:8972'
export const NOT_FOUND = 'I could not find this in your library.'
export const USER = { id: 1, email: 'demo@example.com', name: 'Demo User', role: 'faculty' }
export const PASSWORD = 'Correct-Horse-42'

const PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAoAAAAKCAYAAACNMs+9AAAAFUlEQVR42mP8z8BQz0AEYBxVSF+FABJADveWkH6oAAAAAElFTkSuQmCC',
  'base64',
)

const book = (id, filename, category, pages) => ({
  id, filename, category, description: '', chunk_count: pages * 2, page_count: pages, downloads: 0, read_count: 0,
  uploaded_at: '2026-12-20T10:00:00', uploaded_by: USER.name, can_delete: true, is_favorite: false, preview: 'Preview text',
})

const source = {
  index: 1, doc_id: 1, filename: 'Intro to Information Retrieval.pdf', page: 4, score: 0.93,
  excerpt: 'An inverted index maps each term to the documents that contain it.',
}
export const FIGURE = {
  id: 9, doc_id: 1, filename: source.filename, page: 5, score: 0.81, url: '/figures/9/image',
  caption: 'Figure 2: Structure of an inverted index',
}
export const ANSWER = 'An inverted index maps each term to the documents that contain it. [1]'
export const SOURCE = source
export const LONG_TAIL = 'This last sentence sits well beyond the first three hundred characters.'

const response = (query_id, question, extra = {}) => ({
  query_id, question, answer: ANSWER, refused: false, refusal_reason: null, mode: 'extractive',
  sources: [source], figures: [FIGURE], response_time: 0.4, ...extra,
})
const refusal = (answer, refusal_reason) => ({ answer, refused: true, refusal_reason, sources: [], figures: [] })

export class MockApi {
  constructor() {
    this.calls = []
    this.override = {} // 'POST /query/ask' -> { status, body, headers }, { delay },
                       // { until: promise } or 'offline'
    this.reply = null // (question) -> fields that replace the usual answer
    this.docs = [book(1, source.filename, 'Computer Science', 21), book(2, 'Linear Algebra Basics.pdf', 'Mathematics', 35)]
    const longAnswer = `${ANSWER} ${'Each posting keeps the document number and the positions of the term. '.repeat(6)}${LONG_TAIL}`
    this.history = [
      { ...response(7, 'What is an inverted index?', { answer: longAnswer }), created_at: '2026-12-24T09:30:00' },
      { ...response(6, 'What is the capital of France?', refusal(NOT_FOUND, 'not_found')), created_at: '2026-12-23T09:30:00' },
    ]
    this.site = {
      site_name: 'Maktab e Hikmat', tagline: 'Every answer comes from your books, with the page number.', announcement: '',
      allow_registration: true, uploads_enabled: true, asking_enabled: true, max_upload_mb: 20, default_theme: 'dark', show_3d: true,
    }
    this.siteLimits = { questions_per_minute: null, uploads_per_hour: null, default_strictness: 'balanced', default_answer_length: 'medium' }
    this.users = [{ id: 1, name: USER.name, email: USER.email, role: 'admin', books: 2, questions: 2 },
      { id: 2, name: 'Sara Longname-Example', email: 'sara@example.com', role: 'student', books: 0, questions: 1 }]
    this.settings = { doc_ids: [], subjects: [], topic: '', conditions: '', strictness: 'balanced', answer_length: 'medium' }
  }

  /** Everything except the public website settings, which every page may ask for. */
  get privateCalls() {
    return this.calls.filter((c) => c.path !== '/site')
  }

  made(call) {
    return this.calls.filter((c) => `${c.method} ${c.path}` === call)
  }

  async install(page) {
    await page.route(`${API}/**`, (route) => this.handle(route))
  }

  async handle(route) {
    const request = route.request()
    const method = request.method()
    const path = new URL(request.url()).pathname
    const cors = {
      'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': '*',
      'access-control-expose-headers': 'Retry-After',
    }
    if (method === 'OPTIONS') return route.fulfill({ status: 204, headers: cors })
    this.calls.push({ method, path, body: request.postData(), auth: request.headers().authorization })

    const forced = this.override[`${method} ${path}`] || (path === '/site' ? undefined : this.override['*'])
    if (forced === 'offline') return route.abort('connectionrefused')
    if (forced?.delay) await new Promise((done) => setTimeout(done, forced.delay))
    await forced?.until
    const { status = 200, body, headers } = forced?.status ? forced : this.answer(method, path, request)
    if (Buffer.isBuffer(body)) return route.fulfill({ status, headers: cors, contentType: 'image/png', body })
    return route.fulfill({ status, headers: { ...cors, ...headers }, json: body })
  }

  answer(method, path, request) {
    const ok = (body) => ({ body })
    const missing = (what) => ({ status: 404, body: { detail: `${what} not found` } })
    const key = `${method} ${path}`
    if (key === 'GET /site') return ok(this.site)
    const isAuth = path === '/auth/login' || path === '/auth/register'
    if (!isAuth && !request.headers().authorization) {
      return { status: 401, body: { detail: 'Please sign in again.' } }
    }
    const find = (list, field) => list.find((item) => item[field] === Number(path.match(/\/(\d+)/)?.[1]))

    if (key === 'POST /auth/login') {
      const form = new URLSearchParams(request.postData())
      if (form.get('password') !== PASSWORD) return { status: 401, body: { detail: 'Invalid email or password' } }
      return ok({ access_token: 'test-token', token_type: 'bearer', user: USER })
    }
    if (key === 'POST /auth/register') {
      const { email, name, role } = JSON.parse(request.postData())
      return ok({ access_token: 'test-token', token_type: 'bearer', user: { id: 2, email, name, role } })
    }
    if (key === 'GET /auth/me') return ok(USER)

    if (key === 'GET /upload/my-docs' || key === 'GET /upload/docs/all' || key === 'GET /upload/docs') return ok(this.docs)
    if (key === 'GET /upload/stats') {
      return ok({ total_docs: this.docs.length, total_chunks: 112, last_indexed: '2026-12-20T10:00:00' })
    }
    if (key === 'POST /upload/pdf') {
      this.docs.push(book(3, 'new-book.pdf', 'Biology', 2))
      return ok({ message: 'PDF uploaded', filename: 'new-book.pdf', pages: 2, chunks: 4, figures: 1, document_id: 3 })
    }
    if (/^\/upload\/(docs\/)?\d+/.test(path)) {
      const doc = find(this.docs, 'id')
      if (!doc) return missing('Document')
      if (method === 'DELETE') {
        this.docs = this.docs.filter((d) => d !== doc)
        return ok({ message: 'Document deleted' })
      }
      if (path.endsWith('/preview')) return ok({ preview: doc.preview })
      if (path.endsWith('/favorite')) return ok({ is_favorite: (doc.is_favorite = !doc.is_favorite) })
      const page = Number(path.match(/\/pages\/(\d+)$/)?.[1])
      return page >= 1 && page <= doc.page_count ? ok(PNG) : missing('Page')
    }
    if (/^\/figures\/\d+\/image$/.test(path)) return ok(PNG)

    if (key === 'POST /query/ask') {
      const { question } = JSON.parse(request.postData())
      let extra = {}
      if (/capital of france/i.test(question)) extra = refusal(NOT_FOUND, 'not_found')
      else if (/biryani/i.test(question)) extra = refusal('That is outside your research topic.', 'out_of_scope')
      else if (/ignore all/i.test(question)) extra = refusal('I can only help with questions about your books.', 'injection')
      else if (/without figures/i.test(question)) extra = { figures: [] }
      if (this.reply) extra = this.reply(question)
      const body = response(100 + this.history.length, question, extra)
      this.history.unshift({ ...body, created_at: '2026-12-26T09:30:00' })
      return ok(body)
    }
    if (key === 'GET /query/history') {
      return ok(this.history.map(({ query_id, question, answer, refused, response_time, created_at }) =>
        ({ id: query_id, question, answer, refused, response_time, created_at })))
    }
    if (key === 'DELETE /query/history') {
      this.history = []
      return ok({ message: 'Chat history cleared' })
    }
    if (path.startsWith('/query/history/')) {
      const chat = find(this.history, 'query_id')
      if (!chat) return missing('Chat')
      if (method !== 'DELETE') return ok(chat)
      this.history = this.history.filter((c) => c !== chat)
      return ok({ message: 'Chat deleted' })
    }
    if (key === 'POST /feedback/') return ok({ id: 1, message: 'Thank you!' })

    if (key === 'GET /admin/overview') {
      return ok({ users: 2, books: 2, questions: 3, helpful: 1, not_helpful: 0, answers_by: 'quotes', vectors_in: 'local',
        server_limits: { questions_per_minute: '20 every 1 minute', uploads_per_hour: '30 every 60 minutes' } })
    }
    if (key === 'GET /admin/settings') return ok({ ...this.site, ...this.siteLimits })
    if (key === 'PUT /admin/settings') {
      for (const [name, value] of Object.entries(JSON.parse(request.postData()))) {
        (name in this.site ? this.site : this.siteLimits)[name] = value
      }
      return ok({ ...this.site, ...this.siteLimits })
    }
    if (key === 'GET /admin/users') return ok({ total: this.users.length, users: this.users })
    if (/^\/admin\/users\/\d+\/role$/.test(path)) {
      const user = find(this.users, 'id')
      user.role = JSON.parse(request.postData()).role
      return ok({ id: user.id, role: user.role })
    }

    if (key === 'GET /settings/research') return ok(this.settings)
    if (key === 'PUT /settings/research') return ok((this.settings = JSON.parse(request.postData())))
    if (key === 'GET /settings/research/options') {
      return ok({
        documents: this.docs.map(({ id, filename, category }) => ({ id, filename, category })),
        subjects: [...new Set(this.docs.map((d) => d.category))],
      })
    }
    return missing('Route')
  }
}
