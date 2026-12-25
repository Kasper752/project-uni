import type { Analysis, ArgumentGraph } from './types'

async function post<T>(url: string, body: unknown): Promise<T> {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    const data = await res.json().catch(() => null)
    // FastAPI sends a string for our own errors and a list of {msg} for request validation errors.
    const first = Array.isArray(data?.detail) ? data.detail[0]?.msg : null
    const detail =
      typeof data?.detail === 'string'
        ? data.detail
        : typeof first === 'string'
          ? first.replace(/^Value error, /, '')
          : `Ошибка сервера (${res.status})`
    throw new Error(detail)
  }
  return res.json() as Promise<T>
}

export const analyze = (text: string, demo: boolean, accessCode: string) =>
  post<Analysis>('/api/analyze', { text, demo, access_code: demo ? null : accessCode || null })

export interface ServerConfig {
  llm: boolean
  code_required: boolean
}

export async function fetchConfig(): Promise<ServerConfig> {
  const res = await fetch('/api/config')
  if (!res.ok) throw new Error('Бэкенд недоступен')
  return (await res.json()) as ServerConfig
}

export const rescore = (graph: ArgumentGraph) => post<Analysis>('/api/score', graph)

export async function fetchDemoText(): Promise<string> {
  const res = await fetch('/api/demo-text')
  if (!res.ok) throw new Error('Бэкенд недоступен')
  return ((await res.json()) as { text: string }).text
}
