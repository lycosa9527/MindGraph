import { authFetch } from '@/utils/api'
import { parseApiErrorDetail } from '@/utils/apiClient'

export interface Thread {
  id: string
  title: string
  subject: string
  updated_at: string
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
}

export interface Memory {
  id: string
  subject: string
  content: string
}

export interface Source {
  id: string
  title: string
  subject: string
  shared: boolean
  owned: boolean
}

export type Collection = 'threads' | 'memories' | 'sources'
export const limits = { message: 8000, subject: 80, title: 120, memories: 1000, sources: 50000 }

class AgentError extends Error {}

export function errorText(error: unknown, fallback: string): string {
  return error instanceof AgentError && error.message ? error.message : fallback
}

async function request(
  path: string,
  signal: AbortSignal,
  body?: object,
  method = body ? 'POST' : 'GET'
) {
  const response = await authFetch(`/api/mindagent/${path}`, {
    method,
    signal,
    ...(body && {
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  })
  if (!response.ok) {
    const detail = await response.json().catch(() => null)
    throw new AgentError(parseApiErrorDetail(detail, ''))
  }
  return response
}

export async function list<T>(path: Collection, signal: AbortSignal): Promise<T[]> {
  return (await request(path, signal)).json()
}

export async function remove(path: Collection, id: string, signal: AbortSignal): Promise<void> {
  await request(`${path}/${encodeURIComponent(id)}`, signal, undefined, 'DELETE')
}

export async function addContext(
  path: 'memories' | 'sources',
  body: Omit<Memory, 'id'> & { title?: string; shared?: boolean },
  signal: AbortSignal
): Promise<void> {
  await request(path, signal, body)
}

export async function createThread(
  title: string,
  subject: string,
  signal: AbortSignal
): Promise<Thread> {
  return (await request('threads', signal, { title, subject })).json()
}

export async function getMessages(id: string, signal: AbortSignal): Promise<ChatMessage[]> {
  return (await request(`threads/${encodeURIComponent(id)}/messages`, signal)).json()
}

interface Turn {
  message: string
  language: string
  diagram?: true
  use_memory?: boolean
}

type Update = { event: 'delta'; text: string } | { event: 'proposal' }

export async function sendTurn(
  id: string,
  turn: Turn,
  signal: AbortSignal,
  update: (event: Update) => void
): Promise<void> {
  const response = await request(`threads/${encodeURIComponent(id)}/turns`, signal, turn)
  if (!response.body) throw new AgentError()
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    while (!signal.aborted) {
      const { done, value } = await reader.read()
      if (signal.aborted) return
      buffer += decoder.decode(value, { stream: !done })
      // Keep incomplete events (including split CRLFs and UTF-8 characters) for the next read.
      const frames = buffer.split(/\r?\n\r?\n/)
      buffer = done ? '' : (frames.pop() ?? '')
      for (const frame of frames) {
        const data = frame
          .split(/\r?\n/)
          .filter((line) => line.startsWith('data:'))
          .map((line) => line.slice(5).trimStart())
          .join('\n')
        if (!data) continue
        const event = JSON.parse(data)
        if (event.event === 'done') return
        if (event.event === 'error') throw new AgentError(event.message)
        if (
          event.event === 'proposal' ||
          (event.event === 'delta' && typeof event.text === 'string')
        ) {
          update(event)
        }
      }
      if (done) throw new AgentError()
    }
  } finally {
    void reader.cancel().catch(() => undefined)
    reader.releaseLock()
  }
}
