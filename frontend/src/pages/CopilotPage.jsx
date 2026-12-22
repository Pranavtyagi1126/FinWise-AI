import { useEffect, useRef, useState } from 'react'
import { Sparkles, Send, Trash2, Bot, User, Wand2 } from 'lucide-react'
import { copilotAPI } from '../services/api'
import AlertBanner from '../components/AlertBanner'
import Spinner from '../components/Spinner'
import { PageHeader, Badge, MethodologyNote } from '../components/ui'

export default function CopilotPage() {
  const [messages, setMessages] = useState([])
  const [suggestions, setSuggestions] = useState([])
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const endRef = useRef(null)

  useEffect(() => {
    Promise.all([copilotAPI.history(), copilotAPI.suggestions()])
      .then(([hist, sugg]) => {
        setMessages(hist)
        setSuggestions(sugg.suggestions || [])
      })
      .catch(e => setError(e.message))
  }, [])

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages, sending])

  const send = async (text) => {
    const question = (text ?? input).trim()
    if (!question || sending) return
    setError('')
    setInput('')
    setMessages(m => [...m, { role: 'user', content: question, created_at: new Date().toISOString() }])
    setSending(true)
    try {
      const res = await copilotAPI.chat(question)
      setMessages(m => [...m, {
        role: 'assistant', content: res.reply,
        is_ai_generated: res.is_ai_generated,
        created_at: new Date().toISOString(),
      }])
    } catch (e) {
      setError(e.message || 'The Copilot could not answer right now.')
    } finally {
      setSending(false)
    }
  }

  const clearHistory = async () => {
    try {
      await copilotAPI.clearHistory()
      setMessages([])
      setNotice('Conversation history cleared.')
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Copilot"
        subtitle="Context-aware financial guidance built on your real calculation results"
        icon={Sparkles}
        actions={
          <button onClick={clearHistory} className="btn-secondary text-sm flex items-center gap-2">
            <Trash2 className="w-4 h-4" /> Clear history
          </button>
        }
      />

      <AlertBanner type="error" message={error} onDismiss={() => setError('')} />
      <AlertBanner type="success" message={notice} onDismiss={() => setNotice('')} />

      <div className="grid lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 card flex flex-col" style={{ height: 560 }}>
          <div className="flex-1 overflow-y-auto p-5 space-y-4">
            {messages.length === 0 && (
              <div className="h-full flex flex-col items-center justify-center text-center">
                <div className="w-14 h-14 rounded-2xl bg-gradient-to-br from-accent-violet/40 to-accent-blue/40 flex items-center justify-center mb-4">
                  <Bot className="w-7 h-7 text-accent-cyan" />
                </div>
                <h3 className="text-white font-semibold">Ask your financial Copilot</h3>
                <p className="text-white/40 text-sm mt-1 max-w-sm">
                  It answers using your stored profile, health score and risk indicators — numbers come from
                  the calculation engine, never from the model.
                </p>
              </div>
            )}
            {messages.map((m, i) => (
              <div key={i} className={`flex gap-3 ${m.role === 'user' ? 'justify-end' : ''}`}>
                {m.role === 'assistant' && (
                  <div className="w-8 h-8 rounded-lg bg-accent-violet/25 flex items-center justify-center flex-shrink-0">
                    <Bot className="w-4 h-4 text-accent-violet" />
                  </div>
                )}
                <div className={`max-w-[75%] rounded-2xl px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap ${
                  m.role === 'user'
                    ? 'bg-gradient-to-r from-accent-blue/30 to-accent-cyan/20 text-white'
                    : 'bg-white/5 text-white/85'
                }`}>
                  {m.content}
                  {m.role === 'assistant' && (
                    <div className="mt-2">
                      <Badge kind={m.is_ai_generated ? 'ok' : 'info'}>
                        {m.is_ai_generated ? 'Groq LLM explanation' : 'Offline engine answer'}
                      </Badge>
                    </div>
                  )}
                </div>
                {m.role === 'user' && (
                  <div className="w-8 h-8 rounded-lg bg-white/10 flex items-center justify-center flex-shrink-0">
                    <User className="w-4 h-4 text-white/70" />
                  </div>
                )}
              </div>
            ))}
            {sending && (
              <div className="flex gap-3">
                <div className="w-8 h-8 rounded-lg bg-accent-violet/25 flex items-center justify-center">
                  <Bot className="w-4 h-4 text-accent-violet" />
                </div>
                <div className="bg-white/5 rounded-2xl px-4 py-3 flex items-center gap-2 text-sm text-white/50">
                  <Spinner size="sm" /> Analysing your financial context…
                </div>
              </div>
            )}
            <div ref={endRef} />
          </div>
          <form
            className="p-4 border-t border-white/10 flex gap-3"
            onSubmit={e => { e.preventDefault(); send() }}
          >
            <input
              className="input-field"
              placeholder="e.g. Can I afford a ₹40,000 purchase this month?"
              value={input}
              onChange={e => setInput(e.target.value)}
              maxLength={2000}
            />
            <button type="submit" disabled={sending || !input.trim()} className="btn-primary !px-4 flex items-center gap-2">
              <Send className="w-4 h-4" />
            </button>
          </form>
        </div>

        <div className="space-y-6">
          <div className="card p-5">
            <div className="flex items-center gap-2 mb-3">
              <Wand2 className="w-4 h-4 text-accent-cyan" />
              <h3 className="font-semibold text-white text-sm">Suggested questions</h3>
            </div>
            {suggestions.length === 0 ? (
              <p className="text-xs text-white/40">Suggestions appear once your profile is set up.</p>
            ) : (
              <div className="space-y-2">
                {suggestions.map((s, i) => (
                  <button key={i} onClick={() => send(s)}
                    className="w-full text-left text-sm rounded-xl bg-white/5 hover:bg-white/10 px-3 py-2.5 text-white/75 transition-colors">
                    {s}
                  </button>
                ))}
              </div>
            )}
          </div>

          <MethodologyNote title="How the Copilot stays accurate">
            Your data flows through the deterministic calculation engines first (surplus, health score,
            risk rules, goal math). Only those validated results are passed to the Groq LLM, which is
            instructed to explain them without inventing figures. If the LLM is unavailable, a
            deterministic offline answer computed from the same numbers is shown instead — the badge on
            each reply tells you which path produced it.
          </MethodologyNote>
        </div>
      </div>
    </div>
  )
}
