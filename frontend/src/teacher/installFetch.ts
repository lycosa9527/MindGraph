/**
 * Keep every `/api` call inside this page. Diagram library routes read and
 * write IndexedDB. Anything else returns 404 so a missing server cannot hang
 * the canvas.
 */
import { handleTeacherLocalApi } from './localApi'

function offlineMiss(): Response {
  return new Response(JSON.stringify({ detail: 'teacher-offline' }), {
    status: 404,
    headers: { 'Content-Type': 'application/json' },
  })
}

function requestUrl(input: RequestInfo | URL): string {
  if (typeof input === 'string') {
    return input
  }
  if (input instanceof URL) {
    return input.href
  }
  return input.url
}

function isApiUrl(raw: string): boolean {
  if (raw.startsWith('/api/') || raw.startsWith('/api?')) {
    return true
  }
  try {
    const url = new URL(raw, 'http://teacher.local')
    return url.pathname === '/api' || url.pathname.startsWith('/api/')
  } catch {
    return false
  }
}

export function installTeacherFetch(): void {
  const nativeFetch = window.fetch.bind(window)
  window.fetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const raw = requestUrl(input)
    if (!isApiUrl(raw)) {
      return nativeFetch(input, init)
    }
    const method = init?.method || (input instanceof Request ? input.method : 'GET')
    const body = init?.body ?? (input instanceof Request ? await input.clone().text() : undefined)
    const local = await handleTeacherLocalApi(raw, { ...init, method, body })
    return local ?? offlineMiss()
  }
}
