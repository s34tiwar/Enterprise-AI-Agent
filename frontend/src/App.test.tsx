// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, render, screen, fireEvent, act } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { App } from './App'

const token = () => Response.json({ access_token: 'fixture-token', expires_at: new Date(Date.now() + 60000) })
const answer = () => Response.json({
  answer: 'Claim pending', insufficient_evidence: false,
  citations: [
    { citation_id: 'E1', source_type: 'crm', record_id: 'CLM-1001', source_title: 'Claim', chunk_id: 'a' },
    { citation_id: 'E2', source_type: 'document', source_document_id: 'DOC-1001', source_title: 'Procedure',
      chunk_id: 'b', section_path: ['Reminders'], page_number: 2, excerpt: 'Synthetic excerpt' },
  ],
  trace: [{ tool: 'get_claim', status: 'succeeded', error_type: 'internal-only' }],
  metrics: { end_to_end_ms: 1234, tool_calls: 1, llm: { model_calls: 1, input_tokens: 10, output_tokens: 4 } },
})
const button = (name: string) => screen.getByRole('button', { name })
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals() })

async function signIn(fetch: ReturnType<typeof vi.fn>, account = 'alice') {
  vi.stubGlobal('fetch', fetch)
  const user = userEvent.setup()
  render(<App />)
  await user.selectOptions(screen.getByLabelText('Demo account'), account)
  await user.type(screen.getByLabelText('Password'), 'fixture')
  await user.click(button('Sign in'))
  await screen.findByRole('textbox', { name: 'Question' })
  return user
}

it('signs in with the selected scope and renders only returned evidence and metrics', async () => {
  const fetch = vi.fn().mockResolvedValueOnce(token()).mockResolvedValueOnce(answer())
  const user = await signIn(fetch, 'casey')
  expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({
    username: 'casey', tenant_id: 'TENANT-001', role: 'customer_service', password: 'fixture',
  })
  await user.click(button('Claim + policy'))
  await user.click(button('Send question'))
  await screen.findByText('Claim pending')
  expect(fetch.mock.calls[1][1].headers.Authorization).toBe('Bearer fixture-token')
  expect(Object.keys(JSON.parse(fetch.mock.calls[1][1].body))).toEqual(['question'])
  await user.click(screen.getByText('Sources'))
  await user.click(screen.getByText('Agent steps'))
  for (const text of ['E1', 'E2', 'Synthetic excerpt', 'Reminders · Page 2', '1.23 s', '10 in / 4 out tokens']) {
    expect(screen.getByText(text)).toBeTruthy()
  }
  expect(screen.queryByText(/internal-only/)).toBeNull()
  expect(fetch).toHaveBeenCalledTimes(2)
  await user.click(button('Sign out'))
  expect(screen.queryByText('Claim pending')).toBeNull()
  expect(window.sessionStorage.length).toBe(0)
})

it('prevents duplicate submissions, retries one failed turn and shows abstention', async () => {
  let finish!: (r: Response) => void
  const fetch = vi.fn().mockResolvedValueOnce(token())
    .mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
    .mockResolvedValueOnce(Response.json({ answer: 'No evidence', insufficient_evidence: true }))
  const user = await signIn(fetch)
  await user.click(button('Access boundary'))
  const form = button('Send question').closest('form')!
  fireEvent.submit(form)
  fireEvent.submit(form)
  expect(fetch).toHaveBeenCalledTimes(2)
  expect(screen.getByRole('status')).toBeTruthy()
  finish(new Response(null, { status: 429 }))
  await user.click(await screen.findByRole('button', { name: 'Retry' }))
  await screen.findByText('Insufficient evidence')
  expect(screen.getAllByText('What is the status of CLM-2002?')).toHaveLength(1)
  expect(screen.queryByText('Sources')).toBeNull()
})

it('clears the conversation on unauthorized response', async () => {
  const user = await signIn(vi.fn().mockResolvedValueOnce(token()).mockResolvedValueOnce(new Response(null, { status: 401 })))
  await user.click(button('Claim status'))
  await user.click(button('Send question'))
  await screen.findByText(/session has expired/)
  expect(screen.queryByRole('log')).toBeNull()
})

it('keeps a forbidden request in the current session without a retry button', async () => {
  const user = await signIn(vi.fn().mockResolvedValueOnce(token()).mockResolvedValueOnce(new Response(null, { status: 403 })))
  await user.click(button('Claim status'))
  await user.click(button('Send question'))
  await screen.findByText(/does not have permission/)
  expect(screen.queryByText('Retry')).toBeNull()
  expect(screen.getByRole('log')).toBeTruthy()
})

it('does not display a late answer after logout', async () => {
  let finish!: (r: Response) => void
  const fetch = vi.fn().mockResolvedValueOnce(token()).mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
  const user = await signIn(fetch)
  await user.click(button('Claim status'))
  await user.click(button('Send question'))
  await user.click(button('Sign out'))
  expect(fetch.mock.calls[1][1].signal.aborted).toBe(true)
  await act(async () => finish(answer()))
  expect(screen.queryByText('Claim pending')).toBeNull()
})

it('expires a session even while idle', async () => {
  const timeout = vi.spyOn(window, 'setTimeout')
  await signIn(vi.fn().mockResolvedValueOnce(token()))
  const expiry = timeout.mock.calls.find(([, delay]) => Number(delay) > 59000 && Number(delay) <= 60000)
  expect(expiry).toBeTruthy()
  act(() => (expiry![0] as () => void)())
  expect(screen.getByText(/Session expired/)).toBeTruthy()
  timeout.mockRestore()
})
