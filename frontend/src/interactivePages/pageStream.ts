import {
  applyThinkingCoinMutation,
  extractThinkingCoinsFooter,
} from '@/composables/auth/useThinkingCoinSync'
import { eventBus } from '@/composables/core/useEventBus'
import { authFetch } from '@/utils/api'

import { PAGE_HTML_LIMIT, isPageHtml, pageTitle } from './pageHtml'
import {
  type AgentStatus,
  type AgentTool,
  agentStatuses,
  agentTools,
  type buildPlanRequest,
} from './workspaceState'

type Plan = ReturnType<typeof buildPlanRequest>
type Progress = (
  step: { tool: AgentTool } | { status: AgentStatus } | { page: number; total: number }
) => void
const endpoint = '/api/teaching-workspace/page'

function page(data: Record<string, unknown>, fallback: string) {
  if (!isPageHtml(data.html)) throw new Error('Incomplete page')
  const title = pageTitle(data.html, typeof data.title === 'string' ? data.title : fallback)
  applyThinkingCoinMutation(extractThinkingCoinsFooter(data))
  const tokens = data.tokens
  return {
    html: data.html,
    title,
    ...(typeof tokens === 'number' && Number.isSafeInteger(tokens) && tokens > 0 ? { tokens } : {}),
  }
}

export class SkillEnvRequired extends Error {
  missing: string[]
  constructor(missing: string[]) {
    super('skill_env_required')
    this.missing = missing
  }
}

function fail(errorType: unknown): never {
  if (errorType === 'thinking_coin_insufficient') {
    eventBus.emit('thinking_coins:insufficient', {})
  }
  if (
    errorType &&
    typeof errorType === 'object' &&
    'code' in errorType &&
    errorType.code === 'skill_env_required' &&
    'missing' in errorType &&
    Array.isArray(errorType.missing)
  ) {
    throw new SkillEnvRequired(errorType.missing.filter((name) => typeof name === 'string'))
  }
  throw new Error('Page generation failed')
}

async function consumePage(
  response: Response,
  signal: AbortSignal,
  title: string,
  progress: Progress
) {
  if (!response.headers.get('Content-Type')?.includes('text/event-stream')) {
    throw new Error('Page stream unavailable')
  }
  const reader = response.body?.getReader()
  if (!reader) throw new Error('Missing page stream')
  const decoder = new TextDecoder('utf-8', { fatal: true })
  let buffer = ''
  const cancel = () => void reader.cancel().catch(() => {})
  signal.addEventListener('abort', cancel, { once: true })
  try {
    while (true) {
      const { done, value } = await reader.read()
      signal.throwIfAborted()
      if (done) throw new Error('Page stream interrupted')
      buffer += decoder.decode(value, { stream: true })
      const frames = buffer.split(/\r?\n\r?\n/)
      buffer = frames.pop() ?? ''
      // Allow for JSON escaping, but don't accumulate an unbounded malformed frame.
      if (buffer.length > PAGE_HTML_LIMIT * 6 + 8192) throw new Error('Oversized frame')
      for (const frame of frames) {
        signal.throwIfAborted()
        const line = frame.split(/\r?\n/).find((part) => part.startsWith('data:'))
        if (!line) continue
        const data: Record<string, unknown> = JSON.parse(line.slice(5))
        if (data.event === 'tool') {
          const tool = agentTools.find((name) => name === data.name)
          if (tool) progress({ tool })
        } else if (data.event === 'text') {
          const status = agentStatuses.find((code) => code === data.text)
          if (status) progress({ status })
        } else if (data.event === 'progress') {
          const page = data.page
          const total = data.total
          if (
            typeof page === 'number' &&
            typeof total === 'number' &&
            Number.isInteger(page) &&
            Number.isInteger(total) &&
            page >= 0 &&
            total >= 1 &&
            total <= 8 &&
            page <= total
          ) {
            progress({ page, total })
          }
        } else if (data.event === 'page') {
          return page(data, title)
        } else if (data.event === 'error') {
          fail(data.error_type)
        }
      }
    }
  } finally {
    signal.removeEventListener('abort', cancel)
    if (!signal.aborted) cancel()
    reader.releaseLock()
  }
}

/** Only a missing endpoint is safe to replay. A broken stream may already have been billed. */
export async function generatePage(plan: Plan, signal: AbortSignal, progress: Progress) {
  signal.throwIfAborted()
  const options = { method: 'POST', signal, body: JSON.stringify(plan) }
  const stream = await authFetch(`${endpoint}/stream`, options)
  signal.throwIfAborted()
  const legacy = stream.status === 404 || stream.status === 405
  const response = legacy ? await authFetch(endpoint, options) : stream
  signal.throwIfAborted()
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    signal.throwIfAborted()
    fail(body?.error_type ?? body?.detail)
  }
  if (!legacy) return consumePage(response, signal, plan.title, progress)
  const data = await response.json()
  signal.throwIfAborted()
  return page(data, plan.title)
}
