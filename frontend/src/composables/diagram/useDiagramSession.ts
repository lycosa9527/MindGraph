/**
 * Injectable diagram session — canvas/nodes use this instead of assuming a single Pinia store.
 * Editor provides the Pinia diagram store; Showcase provides a readonly createDiagramSession().
 */
import { type InjectionKey, type Ref, inject, toRef } from 'vue'

import { builderDiagramSession } from '@/composables/training/builderDiagramBridge'
import { type DiagramSession, useDiagramStore } from '@/stores/diagram'

export const DiagramSessionKey: InjectionKey<DiagramSession> = Symbol('DiagramSession')

/**
 * Resolve the nearest provided diagram session, or the editor Pinia store.
 * Prefer an explicit provide from CanvasPage / DiagramSessionProvider.
 */
let paintProxy: DiagramSession | null = null

/** Forwards every read to the session that is current at that moment. */
function livePaintSession(): DiagramSession {
  if (paintProxy) return paintProxy
  const proxy = new Proxy({} as DiagramSession, {
    get(_target, prop) {
      const session = resolvePaintDiagramSession()
      const value = Reflect.get(session, prop, session) as unknown
      if (typeof value === 'function') return (value as (...args: never[]) => unknown).bind(session)
      return value
    },
    set(_target, prop, value) {
      const session = resolvePaintDiagramSession() as unknown as Record<PropertyKey, unknown>
      session[prop] = value
      return true
    },
  })
  paintProxy = proxy
  return proxy
}

export function useDiagramSession(): DiagramSession {
  const injected = inject(DiagramSessionKey, null)
  if (injected) return injected
  // The course ribbon mounts outside the slide and the session is replaced
  // when the slide changes. A one-time lookup would keep talking to the editor store.
  return livePaintSession()
}

/**
 * Pinia stores cannot inject. Prefer the builder canvas session when published,
 * otherwise the editor Pinia store (standalone /canvas).
 */
export function resolvePaintDiagramSession(): DiagramSession {
  return builderDiagramSession.value ?? (useDiagramStore() as unknown as DiagramSession)
}

/**
 * Ref to a session field — works for Pinia stores and reactive preview sessions.
 * Prefer this over storeToRefs(useDiagramSession()).
 */
export function diagramSessionRef<K extends keyof DiagramSession>(
  session: DiagramSession,
  key: K
): Ref<DiagramSession[K]> {
  return toRef(session, key) as Ref<DiagramSession[K]>
}
