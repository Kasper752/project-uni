import { useEffect, useState } from 'react'
import { analyze, fetchConfig, fetchDemoText, rescore, type ServerConfig } from './api'
import { GraphView } from './GraphView'
import { EVIDENCE_LABEL, KIND_LABEL, type Analysis } from './types'

const SEVERITY_LABEL = { high: 'критично', medium: 'важно', low: 'мелочь' } as const
const MAX_TEXT = 20000 // same limit as the backend (AnalyzeRequest.text)

export default function App() {
  const [text, setText] = useState('')
  const [demo, setDemo] = useState(true)
  const [config, setConfig] = useState<ServerConfig>({ llm: false, code_required: false })
  const [accessCode, setAccessCode] = useState('')
  const [analysis, setAnalysis] = useState<Analysis | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    // Until the server says otherwise only the demo is available; an outage is reported by the call below.
    fetchConfig().then(setConfig).catch(() => undefined)
    fetchDemoText()
      // The user may have typed or pasted notes before the demo text arrived: never overwrite them.
      .then((demoText) => setText((current) => current || demoText))
      .catch(() => setError('Сервер недоступен. Обновите страницу позже.'))
  }, [])

  async function run(job: () => Promise<Analysis>) {
    setLoading(true)
    setError(null)
    setSelectedId(null) // node ids (n1, n2…) repeat across graphs: an old selection would point at a stranger
    try {
      setAnalysis(await job())
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setLoading(false)
    }
  }

  function deleteNode(id: string) {
    if (!analysis) return
    const graph = {
      nodes: analysis.graph.nodes.filter((n) => n.id !== id),
      edges: analysis.graph.edges.filter((e) => e.source !== id && e.target !== id),
    }
    setSelectedId(null)
    void run(() => rescore(graph))
  }

  const tooLong = text.length > MAX_TEXT
  const selected = analysis?.graph.nodes.find((n) => n.id === selectedId) ?? null
  const selectedIssues = analysis?.issues.filter((i) => i.node_id === selectedId) ?? []

  return (
    <div className="layout">
      <aside className="panel">
        <h1>ArgMap</h1>
        <p className="muted">Вставьте сырые заметки — получите карту аргументов и её слабые места.</p>

        <label htmlFor="notes" className="label">Заметки</label>
        <textarea
          id="notes"
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={10}
          aria-describedby="notes-length"
        />
        <p id="notes-length" className={tooLong ? 'error' : 'muted'}>
          {text.length.toLocaleString('ru-RU')} / {MAX_TEXT.toLocaleString('ru-RU')} символов
          {tooLong && ' — слишком длинно, сократите заметки'}
        </p>
        <label className="checkbox">
          <input type="checkbox" checked={demo} disabled={!config.llm} onChange={(e) => setDemo(e.target.checked)} />
          {config.llm
            ? 'Демо-режим (готовый граф, без запроса к LLM)'
            : 'Демо-режим: показывается готовый пример, ваш текст не анализируется'}
        </label>
        {!demo && config.code_required && (
          <label className="label">
            Код доступа
            <input
              type="password"
              className="code"
              value={accessCode}
              maxLength={200}
              autoComplete="off"
              onChange={(e) => setAccessCode(e.target.value)}
            />
          </label>
        )}
        <button
          type="button"
          disabled={loading || !text.trim() || tooLong || (!demo && config.code_required && !accessCode)}
          onClick={() => run(() => analyze(text, demo, accessCode))}
        >
          {loading ? 'Анализ…' : 'Построить карту'}
        </button>
        {error && <p role="alert" className="error">{error}</p>}

        {analysis && (
          <>
            <section aria-label="Оценка" className="score">
              <div className="score__big">
                {analysis.score.overall}
                <span className="muted">/100</span>
              </div>
              <dl>
                <dt>Сила тезиса</dt>
                <dd>{analysis.score.thesis_strength}</dd>
                <dt>Покрытие доводов</dt>
                <dd>{analysis.score.coverage}</dd>
                <dt>Ответы на возражения</dt>
                <dd>{analysis.score.responsiveness}</dd>
              </dl>
            </section>

            {selected ? (
              <section aria-label="Выбранный узел" className="card">
                <h2>
                  {KIND_LABEL[selected.kind]}
                  {selected.evidence_type && ` · ${EVIDENCE_LABEL[selected.evidence_type]}`}
                </h2>
                <p>{selected.text}</p>
                {selected.source_quote && (
                  <blockquote className="muted">«{selected.source_quote}»</blockquote>
                )}
                <ul className="issues">
                  {selectedIssues.map((i) => (
                    <li key={i.type} className={`sev-${i.severity}`}>{i.message}</li>
                  ))}
                </ul>
                <button
                  type="button"
                  className="secondary"
                  disabled={loading}
                  onClick={() => deleteNode(selected.id)}
                >
                  Удалить узел и пересчитать
                </button>
              </section>
            ) : (
              <section aria-label="Слабые места">
                <h2>Слабые места ({analysis.issues.length})</h2>
                <ul className="issues">
                  {analysis.issues.map((i, k) => (
                    <li key={k} className={`sev-${i.severity}`}>
                      <button
                        type="button"
                        className="link"
                        disabled={!i.node_id}
                        onClick={() => setSelectedId(i.node_id)}
                      >
                        <strong>{SEVERITY_LABEL[i.severity]}</strong>{' '}
                        {i.node_id && <code>{i.node_id}</code>} {i.message}
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </>
        )}
      </aside>

      <main className="canvas">
        {analysis ? (
          <GraphView analysis={analysis} selectedId={selectedId} onSelect={setSelectedId} />
        ) : (
          <p className="empty muted">Здесь появится граф аргументов.</p>
        )}
      </main>
    </div>
  )
}
