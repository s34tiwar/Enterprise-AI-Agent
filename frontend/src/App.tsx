import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ArrowDown, ArrowRight, ArrowUp, BookOpen, ChevronDown, CircleAlert, Clock,
  Database, FileText, Layers, LogOut, MessagesSquare, RotateCw, ShieldCheck } from 'lucide-react'
import { ApiError, ask, login, type Answer, type Session } from './api'
import { accounts, demos, roleName } from './demo'

function Brand() {
  return <div className="brand"><span className="logo"><Layers size={22} /></span>Atlas <span className="divider" /> <span className="product">Knowledge agent</span></div>
}

function SignIn({ onLogin, notice }: { onLogin: (s: Session) => void; notice: string }) {
  const [account, setAccount] = useState(accounts[0])
  const [error, setError] = useState(notice)
  const [loading, setLoading] = useState(false)
  const pending = useRef<AbortController | null>(null)
  useEffect(() => () => pending.current?.abort(), [])
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (pending.current) return
    const form = event.currentTarget
    const controller = pending.current = new AbortController()
    setError('')
    setLoading(true)
    try {
      const session = await login(account, String(new FormData(form).get('password')), controller.signal)
      if (!controller.signal.aborted) onLogin(session)
    } catch (err) {
      if (!controller.signal.aborted) setError((err as Error).message)
    } finally {
      const password = form.elements.namedItem('password') as HTMLInputElement
      password.value = ''
      pending.current = null
      setLoading(false)
    }
  }

  return <div className="login">
    <header><Brand /><div className="badge"><i />Local demo</div></header>
    <main className="login-body">
      <form onSubmit={submit} className="login-card">
        <span className="eyebrow">Synthetic workspace</span>
        <h1>Sign in to Atlas</h1>
        <p>Select a demo account to explore claims and internal procedures.</p>
        <label htmlFor="account">Demo account</label>
        <div className="select"><select id="account" disabled={loading} value={account.username}
          onChange={e => { setAccount(accounts.find(a => a.username === e.target.value)!); setError('') }}>
          {accounts.map(a => <option key={a.username} value={a.username}>{a.username} · {roleName(a.role)}</option>)}
        </select><ChevronDown size={16} /></div>
        <div className="scope"><ShieldCheck size={16} />{account.tenant_id} · {roleName(account.role)}</div>
        <label htmlFor="password">Password</label>
        <input id="password" name="password" placeholder="Enter demo password" type="password" autoComplete="off" required disabled={loading} />
        {error && <p role="alert">{error}</p>}
        <button className="primary" disabled={loading}>{loading ? 'Signing in…' : 'Sign in'} <ArrowRight size={18} /></button>
        <small>Use the demo credentials in the project guide.</small>
      </form>
    </main>
  </div>
}

function Details({ answer }: { answer: Answer }) {
  const { citations, steps, input, output, modelCalls, calls, latency, route, mode } = answer
  return <>
    <div className="metrics">
      {route && <span>{route}</span>}
      {mode && <span>{mode}</span>}
      {latency != null && <span><Clock size={13} />{latency < 1000 ? Math.round(latency) + ' ms' : (latency / 1000).toFixed(2) + ' s'}</span>}
      {calls != null && <span>{calls} tool {calls === 1 ? 'call' : 'calls'}</span>}
      {modelCalls != null && <span>{modelCalls} model {modelCalls === 1 ? 'call' : 'calls'}</span>}
      {input != null && output != null && <span>{input} in / {output} out tokens</span>}
    </div>
    {citations.length > 0 ? <details className="sources">
      <summary><BookOpen size={16} />Sources {citations.map(c => <b key={c.id}>{c.id}</b>)}<ChevronDown size={15} /></summary>
      {citations.map(c => <article key={c.id}>
        <div className="source-label">{c.type === 'crm' ? <Database size={15} /> : <FileText size={15} />}
          {c.id} · {c.type === 'crm' ? 'CRM' : 'Document'} · {c.source}</div>
        <strong>{c.title}</strong>
        {(c.section || c.page) && <div>{[c.section, c.page && 'Page ' + c.page].filter(Boolean).join(' · ')}</div>}
        {c.excerpt && <blockquote>{c.excerpt}</blockquote>}
      </article>)}
    </details> : !answer.abstained && <p className="warning">No valid citations were returned.</p>}
    {steps.length > 0 && <details>
      <summary>Agent steps <ChevronDown size={15} /></summary>
      <ol>{steps.map((s, i) => <li key={i}>{s.tool} · {s.status}
        {s.count != null && ' · ' + s.count + ' items'}{s.ms != null && ' · ' + Math.round(s.ms) + ' ms'}</li>)}</ol>
    </details>}
  </>
}

type Turn = { question: string; answer?: Answer; error?: ApiError }
function Chat({ session, logout }: { session: Session; logout: (notice?: string) => void }) {
  const [draft, setDraft] = useState('')
  const [turns, setTurns] = useState<Turn[]>([])
  const pending = useRef<AbortController | null>(null)
  const input = useRef<HTMLTextAreaElement>(null)
  const history = useRef<HTMLDivElement>(null)
  const busy = turns.length > 0 && !turns.at(-1)?.answer && !turns.at(-1)?.error
  useEffect(() => {
    const timer = setTimeout(() => logout('Session expired. Sign in again.'), session.expires - Date.now())
    return () => { clearTimeout(timer); pending.current?.abort() }
  }, [session, logout])
  useEffect(() => {
    const panel = history.current
    if (panel) {
      const last = panel.lastElementChild as HTMLElement | null
      panel.scrollTop = last && last.offsetHeight > panel.clientHeight ? last.offsetTop : panel.scrollHeight
    }
  }, [turns])

  async function send(question: string, retry = false) {
    if (pending.current || !question.trim()) return
    const controller = pending.current = new AbortController()
    setDraft('')
    setTurns(prev => [...(retry ? prev.slice(0, -1) : prev), { question }])
    try {
      const answer = await ask(session, question, controller.signal)
      if (!controller.signal.aborted) setTurns(prev => [...prev.slice(0, -1), { question, answer }])
    } catch (err) {
      if (controller.signal.aborted) return
      const error = err as ApiError
      if (error.status === 401) logout(error.message)
      else setTurns(prev => [...prev.slice(0, -1), { question, error }])
    } finally { pending.current = null }
  }

  function choose(question: string) {
    setDraft(question)
    input.current?.focus()
  }
  const { account } = session
  return <div className="workspace">
    <header><Brand />
      <div className="user"><span className="avatar">{account.username[0].toUpperCase()}</span>
        <div><strong>{account.username}</strong><small>{roleName(account.role)} · {account.tenant_id}</small></div>
        <button className="logout" aria-label="Sign out" title="Sign out" onClick={() => logout()}><LogOut size={18} /></button>
      </div>
    </header>
    <main className="layout">
      <aside>
        <div className="eyebrow">Demo questions</div>
        <div className="suggestions">{demos.map(({ title, icon: Icon, question }) =>
          <button key={title} disabled={busy} onClick={() => choose(question)} title={question}>
            <Icon size={18} />{title}<ArrowRight size={15} />
          </button>)}</div>
        <div className="scope-note"><ShieldCheck size={20} /><div><strong>Access scope</strong>
          <p>Answers use records and documents available to your account.</p></div></div>
      </aside>
      <section className="chat" aria-label="Agent conversation">
        <div className="bar"><h2><MessagesSquare size={19} />Conversation</h2>
          <button disabled={!turns.length || busy} onClick={() => { setTurns([]); setDraft(''); input.current?.focus() }}>Clear chat</button>
        </div>
        <div className="history" ref={history} role="log" aria-label="Messages">
          {!turns.length && <div className="empty">
            <div className="emblem"><Layers size={33} strokeWidth={1.6} /></div>
            <h1>What can I help you find?</h1>
            <p>Ask about a claim, look up a procedure, or connect a CRM record to the policy that applies.</p>
            <button onClick={() => choose(demos[2].question)}>Try a combined question <ArrowDown size={15} /></button>
          </div>}
          {turns.map(({ question, answer, error }, i) => <div className="turn" key={i}>
            <div className="question">{question}</div>
            <div className="response">
              <span className="logo"><Layers size={17} /></span>
              <div className="body">
                <strong>Atlas</strong>
                {answer ? <>
                  {answer.abstained && <div className="warning"><CircleAlert size={15} />Insufficient evidence</div>}
                  {answer.partial && <div className="warning"><CircleAlert size={15} />Some sources were unavailable</div>}
                  <p>{answer.text}</p><Details answer={answer} />
                </> : error ? <>
                  <p role="alert">{error.message}</p>
                  {error.retryable && i === turns.length - 1 && <button onClick={() => send(question, true)}><RotateCw size={15} />Retry</button>}
                </> : <div className="pending" role="status"><span />Waiting for the local agent…</div>}
              </div>
            </div>
          </div>)}
        </div>
        <form className="composer" onSubmit={e => { e.preventDefault(); send(draft.trim()) }}>
          <div className="input">
            <textarea ref={input} aria-label="Question" placeholder="Ask about a claim or policy…" value={draft} maxLength={4000}
              disabled={busy} onChange={e => setDraft(e.target.value)}
              onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault(); e.currentTarget.form?.requestSubmit()
              } }} />
            <button type="submit" className="primary" aria-label="Send question" disabled={busy || !draft.trim()}><ArrowUp size={20} /></button>
          </div>
          <small>Enter to send · Shift + Enter for a new line</small>
        </form>
      </section>
    </main>
  </div>
}

export function App() {
  const [session, setSession] = useState<Session | null>(null)
  const [notice, setNotice] = useState('')
  const logout = useRef((message = '') => { setSession(null); setNotice(message) }).current
  return session ? <Chat session={session} logout={logout} /> : <SignIn onLogin={setSession} notice={notice} />
}
