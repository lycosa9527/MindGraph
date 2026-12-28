import { apiRequest, apiRequestJson, parseApiErrorDetail } from '@/utils/apiClient'

import type { Cluster, Comparison, PromptNode, Release, Run, RunEvent } from './model'

const root = '/api/mindagent/ops'
const runPath = (id: string) => `${root}/runs/${encodeURIComponent(id)}`

export const getCluster = (signal: AbortSignal) =>
  apiRequestJson<Cluster>(`${root}/cluster`, { signal })
export const getRuns = (signal: AbortSignal) => apiRequestJson<Run[]>(`${root}/runs`, { signal })
export const getEvents = (id: string, signal: AbortSignal) =>
  apiRequestJson<RunEvent[]>(`${runPath(id)}/events`, { signal })
export const getReleases = (signal: AbortSignal) =>
  apiRequestJson<Release[]>(`${root}/releases`, { signal })

export function testPrompt(
  node: PromptNode,
  template: string,
  sample: string,
  signal: AbortSignal,
  focus?: string
) {
  return apiRequestJson<Comparison>(`${root}/test`, {
    method: 'POST',
    body: JSON.stringify({ node, template, case: sample, focus }),
    signal,
  })
}

export class ReleaseConflict extends Error {}

export async function publish(
  base: number,
  templates: Release['templates'],
  reason: string,
  signal: AbortSignal
): Promise<Release> {
  const response = await apiRequest(`${root}/publish`, {
    method: 'POST',
    body: JSON.stringify({ base_version: base, templates, reason }),
    signal,
  })
  if (response.status === 409) throw new ReleaseConflict()
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw new Error(parseApiErrorDetail(data, response.statusText))
  }
  return response.json()
}

export async function streamRun(
  id: string,
  signal: AbortSignal,
  receive: (event: RunEvent) => void
) {
  const response = await apiRequest(`${runPath(id)}/stream?after=0`, {
    headers: { Accept: 'text/event-stream' },
    signal,
  })
  if (!response.ok || !response.body) throw new Error(response.statusText)
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let pending = ''
  try {
    while (!signal.aborted) {
      const { value, done } = await reader.read()
      if (signal.aborted) break
      pending += decoder.decode(value, { stream: !done })
      const lines = pending.split(/\r?\n/)
      pending = done ? '' : (lines.pop() ?? '')
      for (const line of lines) {
        if (!line.startsWith('data:')) continue
        const data = line.slice(5).trim()
        if (data) receive(JSON.parse(data) as RunEvent)
      }
      if (done) break
    }
  } finally {
    await reader.cancel().catch(() => undefined)
    reader.releaseLock()
  }
}
