export type Account = { username: string; tenant_id: string; role: string }
export type Session = { token: string; expires: number; account: Account }
export type Citation = {
  id: string; type: 'crm' | 'document'; title: string; source: string
  section: string; page?: number; excerpt?: string
}
export type Step = { tool: string; status: string; ms?: number; count?: number }
export type Answer = {
  text: string; abstained: boolean; partial: boolean; citations: Citation[]
  steps: Step[]; route?: string; mode?: string; latency?: number; calls?: number
  input?: number; output?: number; modelCalls?: number
}
export class ApiError extends Error {
  constructor(message: string, readonly retryable = false, readonly status = 0) { super(message) }
}

const errors: Record<number, [string, boolean]> = {
  401: ['Your session has expired. Sign in again.', false],
  403: ['This account does not have permission for this request.', false],
  422: ['Check the question and try a more specific request.', false],
  429: ['The local model is busy. Wait a moment and retry.', true],
  502: ['The model could not produce a verified response. Try again.', true],
  503: ['The local service is unavailable. Check the backend and Ollama.', true],
  504: ['The model timed out. Try again or shorten the question.', true],
}

async function post(path: string, body: object, signal: AbortSignal, token?: string) {
  const timer = new AbortController()
  const timeout = setTimeout(() => timer.abort(), token ? 120_000 : 15_000)
  try {
    const res = await fetch('/api/v1/' + path, {
      method: 'POST', cache: 'no-store', credentials: 'omit', redirect: 'error',
      headers: { 'Content-Type': 'application/json', ...(token && { Authorization: 'Bearer ' + token }) },
      body: JSON.stringify(body), signal: AbortSignal.any([signal, timer.signal]),
    })
    if (!res.ok) {
      if (res.status === 401 && !token) throw new ApiError('Check the demo account and password.', false, 401)
      const [message, retry] = errors[res.status] ?? ['The service could not complete this request.', res.status >= 500]
      throw new ApiError(message, retry, res.status)
    }
    return await res.json()
  } catch (error) {
    if (error instanceof ApiError || signal.aborted) throw error
    if (timer.signal.aborted) throw new ApiError('The request timed out. Try again.', true)
    if (error instanceof SyntaxError) throw new ApiError('The service returned an invalid response.', true)
    throw new ApiError('Cannot reach the local service. Check the connection and retry.', true)
  } finally { clearTimeout(timeout) }
}

export async function login(account: Account, password: string, signal: AbortSignal): Promise<Session> {
  const data = await post('auth/token', { ...account, password }, signal)
  const expires = Date.parse(data?.expires_at)
  if (typeof data?.access_token !== 'string' || !data.access_token || !Number.isFinite(expires) || expires <= Date.now()) {
    throw new ApiError('The server did not issue a valid session.')
  }
  return { token: data.access_token, expires, account }
}

const number = (n: unknown) => typeof n === 'number' && Number.isFinite(n) && n >= 0 ? n : undefined
const label = (s: unknown) => typeof s === 'string' && s.trim() ? s.trim() : undefined
const routes: Record<string, string> = { crm_only: 'CRM', knowledge_only: 'Knowledge base', combined: 'CRM + knowledge', no_retrieval: 'No retrieval' }
const tools: Record<string, string> = { get_claim: 'Read claim', get_customer: 'Read customer', get_case: 'Read case', search_knowledge: 'Search knowledge', no_retrieval: 'No retrieval' }
const modes: Record<string, string> = { hybrid: 'Hybrid', hybrid_rerank: 'Hybrid + reranking', semantic: 'Semantic', keyword: 'Keyword' }

export function parseAnswer(data: unknown): Answer {
  const d = data as Record<string, any> | null
  if (!label(d?.answer) || typeof d?.insufficient_evidence !== 'boolean') {
    throw new ApiError('The agent returned an incomplete answer.', true)
  }
  const citations: Citation[] = []
  const seen = new Set<string>()
  for (const c of Array.isArray(d.citations) ? d.citations : []) {
    const id = label(c?.citation_id)
    const type = c?.source_type
    const title = label(c?.source_title)
    const source = label(type === 'crm' ? c.record_id : c?.source_document_id)
    if (!id || !/^E[1-9]\d*$/.test(id) || seen.has(id) || !title || !source ||
        !label(c.chunk_id) || !['document', 'crm'].includes(type)) continue
    seen.add(id)
    citations.push({ id, title, type, source, page: Number.isInteger(c.page_number) && c.page_number >= 1 ? c.page_number : undefined,
      section: Array.isArray(c.section_path) ? c.section_path.filter(label).join(' / ') : '',
      excerpt: label(c.excerpt) })
  }
  const steps: Step[] = []
  for (const t of Array.isArray(d.trace) ? d.trace : []) {
    if (!Object.hasOwn(tools, t?.tool) || !['planned','succeeded','failed','skipped'].includes(t.status)) continue
    steps.push({ tool: tools[t.tool], status: t.status, ms: number(t.duration_ms), count: number(t.evidence_count) })
  }
  const m = d.metrics
  const mode = m?.retrieval_mode ?? d.retrieval_mode
  return { text: d.answer, abstained: d.insufficient_evidence, partial: m?.partial_failure === true,
    citations, steps, route: Object.hasOwn(routes, d.plan?.route) ? routes[d.plan.route] : undefined,
    mode: Object.hasOwn(modes, mode) ? modes[mode] : undefined,
    latency: number(m?.end_to_end_ms), calls: number(m?.tool_calls), input: number(m?.llm?.input_tokens),
    output: number(m?.llm?.output_tokens), modelCalls: number(m?.llm?.model_calls) }
}

export async function ask(session: Session, question: string, signal: AbortSignal) {
  if (Date.now() >= session.expires) throw new ApiError(errors[401][0], false, 401)
  return parseAnswer(await post('agentic/query', { question }, signal, session.token))
}
