import { afterEach, describe, expect, it, vi } from 'vitest'
import { ask, login, parseAnswer } from './api'
import { accounts } from './demo'

const session = { account: accounts[0], token: 'test-token', expires: Date.now() + 60_000 }
const signal = new AbortController().signal
afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers() })

describe('agent client', () => {
  it.each([[401, false], [403, false], [429, true], [504, true], [502, true], [503, true]])(
    'maps HTTP %i without exposing server text', async (status, retryable) => {
      vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('private details', { status })))
      await expect(ask(session, 'test', signal)).rejects.toMatchObject({ status, retryable })
    })
  it('maps network failures and rejects expired sessions locally', async () => {
    const fetch = vi.fn().mockRejectedValue(new TypeError('private details'))
    vi.stubGlobal('fetch', fetch)
    await expect(ask(session, 'test', signal)).rejects.toThrow('Cannot reach')
    await expect(ask({ ...session, expires: 0 }, 'test', signal)).rejects.toMatchObject({ status: 401 })
    expect(fetch).toHaveBeenCalledTimes(1)
  })
  it('times out a stalled request', async () => {
    vi.useFakeTimers()
    vi.stubGlobal('fetch', vi.fn((_path, options) => new Promise((_, reject) => {
      options.signal.addEventListener('abort', () => reject(new Error('aborted')))
    })))
    const check = expect(ask({ ...session, expires: Date.now() + 180000 }, 'test', signal)).rejects.toThrow('timed out')
    await vi.advanceTimersByTimeAsync(120000)
    await check
  })
  it('rejects an invalid session', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ access_token: '', expires_at: 'bad' })))
    await expect(login(accounts[0], 'fixture', signal)).rejects.toThrow('valid session')
  })
  it('ignores malformed references, unrecognized tools and private trace details', () => {
    const citation = { citation_id: 'E2', source_type: 'crm', record_id: 'CLM-1', source_title: 'Record', chunk_id: 'a' }
    const result = parseAnswer({ answer: 'Found', insufficient_evidence: false,
      citations: [null, citation, citation, { ...citation, citation_id: 'bad' }, { ...citation, record_id: null }],
      trace: [{ tool: 'delete_claim', status: 'succeeded' }, { tool: 'get_case', status: 'failed', error_type: 'private' }],
      plan: { route: 'crm_only', subqueries: [{ query: 'private' }] } })
    expect(result.citations.map(c => c.id)).toEqual(['E2'])
    expect(result.steps).toHaveLength(1)
    expect(JSON.stringify(result)).not.toContain('private')
    expect(() => parseAnswer(null)).toThrow('incomplete')
  })
})
