/**
 * Learning-assignment canvas context (student homework mode on /canvas).
 */
import { type InjectionKey, computed, ref } from 'vue'

import { defineStore } from 'pinia'

import { parseHomeworkAssignmentId } from '@/composables/learningSpace/homeworkCanvasRoutePlan'
import { assignmentAllowsResubmit } from '@/composables/learningSpace/lsHelpers'
import { useAuthStore } from '@/stores/auth'
import {
  type LearningAiPermissions,
  type LearningAssignment,
  bindStudentDraftDiagram,
  fetchAssignmentAiPermissions,
} from '@/utils/learningSpaceApi'

export const MG_LEARNING_ASSIGNMENT_STORAGE_KEY = 'mg_learning_assignment_id'

/** Persist the open homework diagram before the submission snapshot is taken. */
export const homeworkCanvasFlushKey: InjectionKey<() => Promise<void>> =
  Symbol('homeworkCanvasFlush')

const GRANULAR_KEYS = [
  'topic_generate',
  'file_generate',
  'web_generate',
  'voice_summary',
  'ai_brainstorm',
  'conversational_edit',
  'node_subgraph',
  'node_explain',
  'mind_classroom',
] as const

export type LearningAiCapability = (typeof GRANULAR_KEYS)[number] | 'translate' | 'ai_assist'

function writeAssignmentId(id: number | null): void {
  if (typeof sessionStorage === 'undefined') return
  if (id == null) {
    sessionStorage.removeItem(MG_LEARNING_ASSIGNMENT_STORAGE_KEY)
    return
  }
  sessionStorage.setItem(MG_LEARNING_ASSIGNMENT_STORAGE_KEY, String(id))
}

export const useLearningAssignmentCanvasStore = defineStore('learningAssignmentCanvas', () => {
  const authStore = useAuthStore()
  const assignmentId = ref<number | null>(null)
  const assignment = ref<LearningAssignment | null>(null)
  const permissions = ref<LearningAiPermissions | null>(null)
  const loading = ref(false)
  const loadError = ref<string | null>(null)
  /** True after the bound homework diagram is on the canvas; blocks premature autosave. */
  const draftHydrated = ref(false)
  /** Joins overlapping activate() calls so a second caller waits for the same fetch. */
  let pendingActivation: { id: number; generation: number; promise: Promise<void> } | null = null
  let activationGeneration = 0

  const isActive = computed(() => assignmentId.value != null)
  const isSubmitted = computed(() => assignment.value?.submission?.status === 'submitted')
  const isHomeworkLocked = computed(
    () => isSubmitted.value && !assignmentAllowsResubmit(assignment.value)
  )
  /** Where Back returns after homework. Mobile Learning Space stays on /m. */
  const returnPath = ref('/learning-space')

  function setReturnPath(path: string): void {
    returnPath.value = path.startsWith('/m/') ? '/m/learning-space' : '/learning-space'
  }

  const aiAssistOn = computed(() => Boolean(permissions.value?.ai_assist))

  /** 挖空支架图 authoring. Off while a student is completing homework. */
  const showLearningSheet = computed(() => !(authStore.user?.role === 'student' && isActive.value))

  function can(capability: LearningAiCapability): boolean {
    if (authStore.user?.role === 'student' && !isActive.value) {
      return false
    }
    if (!isActive.value) return true
    const perms = permissions.value
    if (!perms) return false
    if (!perms.ai_assist) return false
    if (capability === 'ai_assist') return true
    return Boolean(perms[capability as keyof LearningAiPermissions])
  }

  async function activate(id: number): Promise<void> {
    if (pendingActivation?.id === id) return pendingActivation.promise
    if (assignmentId.value === id && assignment.value != null && !loading.value) return
    const generation = activationGeneration + 1
    activationGeneration = generation
    const promise = (async () => {
      const sameOpen = assignmentId.value === id
      assignmentId.value = id
      writeAssignmentId(id)
      if (!sameOpen) {
        draftHydrated.value = false
      }
      loading.value = true
      loadError.value = null
      try {
        const res = await fetchAssignmentAiPermissions(id)
        if (generation !== activationGeneration) return
        permissions.value = res.ai_permissions
        assignment.value = res.assignment
      } catch (err) {
        if (generation !== activationGeneration) return
        loadError.value = err instanceof Error ? err.message : 'load failed'
        permissions.value = null
        assignment.value = null
      } finally {
        if (generation === activationGeneration) loading.value = false
      }
    })()
    pendingActivation = { id, generation, promise }
    try {
      await promise
    } finally {
      if (pendingActivation?.promise === promise) pendingActivation = null
    }
  }

  function markDraftHydrated(): void {
    draftHydrated.value = true
  }

  function clear(): void {
    activationGeneration += 1
    pendingActivation = null
    assignmentId.value = null
    assignment.value = null
    permissions.value = null
    loadError.value = null
    loading.value = false
    draftHydrated.value = false
    returnPath.value = '/learning-space'
    writeAssignmentId(null)
  }

  async function bindDraftDiagram(diagramId: string, opts?: { force?: boolean }): Promise<void> {
    const id = assignmentId.value
    if (id == null || !diagramId) return
    if (pendingActivation?.id === id) await pendingActivation.promise
    if (assignmentId.value !== id) return
    if (!opts?.force && !draftHydrated.value) return
    if (assignment.value?.submission?.diagram_id === diagramId) return
    const updated = await bindStudentDraftDiagram(id, diagramId)
    if (assignment.value) {
      assignment.value = { ...assignment.value, submission: updated }
    }
  }

  async function bindDraftForAssignment(id: number, diagramId: string): Promise<void> {
    if (!id || !diagramId) return
    await bindStudentDraftDiagram(id, diagramId)
  }

  function parseRouteAssignmentId(raw: unknown): number | null {
    return parseHomeworkAssignmentId(raw)
  }

  return {
    assignmentId,
    assignment,
    permissions,
    loading,
    loadError,
    draftHydrated,
    isActive,
    isSubmitted,
    isHomeworkLocked,
    returnPath,
    setReturnPath,
    aiAssistOn,
    showLearningSheet,
    can,
    activate,
    markDraftHydrated,
    bindDraftDiagram,
    bindDraftForAssignment,
    clear,
    parseRouteAssignmentId,
    GRANULAR_KEYS,
  }
})
