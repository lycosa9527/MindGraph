/**
 * One-click optimize of the current canvas diagram via qwen3.8-flash.
 */
import { ref } from 'vue'

import {
  applyThinkingCoinMutation,
  extractThinkingCoinsFooter,
} from '@/composables/auth/useThinkingCoinSync'
import { useCollabGuestAiGate } from '@/composables/collab/useCollabGuestAiGate'
import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { useLearningAiGate } from '@/composables/learningSpace/useLearningAiGate'
import { useAuthStore } from '@/stores/auth'
import { STRUCTURAL_SPEC_RELOAD } from '@/stores/diagram/types'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import type { DiagramType } from '@/types'
import { authFetch } from '@/utils/api'
import { mergeMindMapPresentationExtrasIntoSpec } from '@/utils/mindMapLiveSpecExtras'

export type DiagramOptimizePolicy = 'structure' | 'content'

export interface DiagramOptimizeConstraints {
  lockTheme: boolean
  lockFramework: boolean
  keepExistingNodes: boolean
  lockKnowledge: boolean
}

export const DEFAULT_OPTIMIZE_CONSTRAINTS: DiagramOptimizeConstraints = {
  lockTheme: true,
  lockFramework: true,
  keepExistingNodes: true,
  lockKnowledge: true,
}

function canvasDiagramType(type: string | null | undefined): DiagramType | null {
  if (!type) return null
  return type as DiagramType
}

export function useCanvasDiagramOptimize() {
  const diagramStore = useDiagramSession()
  const savedDiagramsStore = useSavedDiagramsStore()
  const authStore = useAuthStore()
  const { promptLanguage, t } = useLanguage()
  const notify = useNotifications()
  const { guardCollabGuestAi } = useCollabGuestAiGate()
  const { requireCapability } = useLearningAiGate()
  const optimizing = ref(false)

  async function optimizeCurrentDiagram(
    policy: DiagramOptimizePolicy,
    constraints: DiagramOptimizeConstraints
  ): Promise<boolean> {
    if (!authStore.isAuthenticated) {
      notify.warningKey('notification.signInToUse')
      return false
    }
    if (!requireCapability('conversational_edit')) {
      return false
    }
    if (!guardCollabGuestAi()) {
      return false
    }
    if (diagramStore.isReadonly) {
      notify.warningKey('canvas.optimize.readOnly')
      return false
    }
    const diagramType = canvasDiagramType(diagramStore.type)
    const spec = diagramStore.getSpecForSave()
    if (!diagramType || !spec) {
      notify.warningKey('canvas.optimize.empty')
      return false
    }
    if (policy === 'content') {
      const anyConstraint =
        constraints.lockTheme ||
        constraints.lockFramework ||
        constraints.keepExistingNodes ||
        constraints.lockKnowledge
      if (!anyConstraint) {
        notify.warningKey('canvas.optimize.needConstraint')
        return false
      }
    }

    optimizing.value = true
    try {
      const body: Record<string, unknown> = {
        spec,
        diagram_type: diagramType,
        policy,
        language: promptLanguage.value,
        constraints: {
          lock_theme: policy === 'structure' ? true : constraints.lockTheme,
          lock_framework: policy === 'structure' ? true : constraints.lockFramework,
          keep_existing_nodes: policy === 'structure' ? true : constraints.keepExistingNodes,
          lock_knowledge: policy === 'structure' ? true : constraints.lockKnowledge,
        },
      }
      const diagramId = savedDiagramsStore.activeDiagramId?.trim()
      if (diagramId) {
        body.diagram_id = diagramId
      }
      const response = await authFetch('/api/canvas/optimize_diagram', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      const payload = (await response.json().catch(() => null)) as Record<string, unknown> | null
      if (!response.ok) {
        if (payload && payload.error_type === 'thinking_coin_insufficient') {
          eventBus.emit('thinking_coins:insufficient', {})
        }
        const detail = payload?.detail
        notify.warning(
          typeof detail === 'string' && detail.trim() ? detail : t('canvas.optimize.failed')
        )
        return false
      }
      const nextSpec = payload?.spec
      if (!nextSpec || typeof nextSpec !== 'object') {
        notify.warningKey('canvas.optimize.failed')
        return false
      }
      applyThinkingCoinMutation(extractThinkingCoinsFooter(payload))
      diagramStore.pushHistory('optimize-before')
      const rawSpec = nextSpec as Record<string, unknown>
      const persist = Array.isArray(rawSpec.nodes) && rawSpec.nodes.length > 0
      const specToLoad = persist
        ? rawSpec
        : mergeMindMapPresentationExtrasIntoSpec(
            rawSpec,
            diagramStore.data as Record<string, unknown> | null
          )
      const loaded = diagramStore.loadFromSpec(
        specToLoad,
        diagramType,
        persist
          ? {
              ...STRUCTURAL_SPEC_RELOAD,
              preferLaidOutMindMapNodes: false,
            }
          : undefined
      )
      if (!loaded) {
        notify.warningKey('canvas.optimize.failed')
        return false
      }
      diagramStore.pushHistory('optimize')
      eventBus.emit('canvas:fit_requested', { animate: true })
      notify.successKey('canvas.optimize.applied')
      return true
    } catch {
      notify.warningKey('canvas.optimize.failed')
      return false
    } finally {
      optimizing.value = false
    }
  }

  return {
    optimizing,
    optimizeCurrentDiagram,
  }
}
