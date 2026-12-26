import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import {
  type CertHome,
  type CertQuestionState,
  type CertResult,
  type CertStep,
  advanceCertAttempt,
  beatCertAttempt,
  fetchCertHome,
  isCertResult,
  startCertAttempt,
} from '@/utils/certificationApi'
import { certExamLock, setCertExamLock } from '@/utils/certificationLock'

function holdPage(): void {
  if (!certExamLock.value || window.history.state?.certExam) return
  window.history.pushState({ ...window.history.state, certExam: 1 }, '', '/certification')
}

export function useAssessment() {
  const home = ref<CertHome | null>(null)
  const question = ref<CertQuestionState | null>(null)
  const result = ref<CertResult | null>(null)
  const selected = ref<string | null>(null)
  const loading = ref(false)
  const advancing = ref(false)
  const errorKey = ref('')
  const disconnected = ref(false)
  const now = ref(Date.now())
  let disposed = false
  let pendingBeat: Promise<void> | undefined
  let unsaved = false
  let checkCursor = false

  const seconds = computed(() => {
    if (!question.value) return null
    const duration = Date.parse(question.value.expires_at) - now.value
    return Math.max(0, Math.ceil(duration / 1000))
  })
  const remaining = computed(() => {
    const left = seconds.value ?? 0
    return `${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}`
  })

  function apply(step: CertStep): void {
    if (disposed) return
    disconnected.value = false
    unsaved = false
    checkCursor = false
    errorKey.value = ''
    if (isCertResult(step)) {
      question.value = null
      selected.value = null
      result.value = step
      setCertExamLock(false)
      return
    }
    question.value = step
    selected.value = step.selected
    now.value = Date.now()
    setCertExamLock(true)
    holdPage()
  }

  async function load(): Promise<void> {
    if (loading.value || question.value) return
    loading.value = true
    result.value = null
    errorKey.value = ''
    try {
      const data = await fetchCertHome()
      if (disposed) return
      home.value = data
      const open = data.exams.find((exam) => exam.open_attempt_id)
      if (open?.open_attempt_id) {
        setCertExamLock(true)
        holdPage()
        // Resume the exact sitting, never draw a new paper if it just closed.
        apply(await beatCertAttempt(open.open_attempt_id, null))
      } else if (data.closed?.length) {
        apply(data.closed[0])
      } else {
        setCertExamLock(false)
      }
    } catch {
      errorKey.value = 'certification.loadFailed'
    } finally {
      loading.value = false
    }
  }

  async function begin(examId: string): Promise<void> {
    if (loading.value || certExamLock.value || question.value) return
    loading.value = true
    setCertExamLock(true)
    try {
      apply(await startCertAttempt(examId))
    } catch (error) {
      if (disposed) return
      // A lost response may hide a successful start. Retry via load(), still locked.
      const code = error instanceof Error ? error.message : ''
      const exam = home.value?.exams.find((item) => item.id === examId)
      if (code === 'not_found') setCertExamLock(false)
      if (exam && (code === 'pool_too_small' || code === 'lesson_bank_unavailable')) {
        setCertExamLock(false)
        exam.ready = false
      } else errorKey.value = 'certification.loadFailed'
    } finally {
      loading.value = false
    }
  }

  async function sync(current: CertQuestionState): Promise<void> {
    try {
      do {
        const choice = selected.value
        const send = unsaved && !checkCursor ? choice : null
        const step = await beatCertAttempt(current.attempt_id, send)
        if (disposed) return
        if (isCertResult(step) || step.index !== current.index) {
          apply(step)
          return
        }
        checkCursor = false
        disconnected.value = false
        if (choice === selected.value && (!unsaved || send)) {
          // Do not replay an uncertain Next. Leave its choice ready for explicit retry.
          unsaved = false
          if (send || !choice) selected.value = step.selected
          return
        }
      } while (!advancing.value)
    } catch {
      disconnected.value = true
    }
  }

  function beat(): void {
    if (disposed || pendingBeat || advancing.value || !question.value) return
    pendingBeat = sync(question.value).finally(() => {
      pendingBeat = undefined
    })
  }

  function choose(id: string): void {
    if (advancing.value || !question.value) return
    selected.value = id
    unsaved = true
    errorKey.value = ''
    beat()
  }

  async function advance(): Promise<void> {
    const current = question.value
    const choice = selected.value
    if (!current || !choice || advancing.value || disconnected.value) return
    advancing.value = true
    errorKey.value = ''
    try {
      // Choice ids recur across questions. Never let a late save cross a cursor change.
      await pendingBeat
      if (disposed || current !== question.value || choice !== selected.value || disconnected.value)
        return
      apply(await advanceCertAttempt(current.attempt_id, choice))
    } catch (error) {
      // The server may have advanced despite a lost response. Probe without an answer.
      unsaved = false
      checkCursor = true
      errorKey.value =
        error instanceof Error && error.message === 'bad_choice'
          ? 'certification.mustAnswer'
          : 'certification.advanceFailed'
    } finally {
      advancing.value = false
      if (checkCursor) beat()
    }
  }

  watch(question, (current, _, cleanup) => {
    if (!current) return
    const clock = setInterval(() => {
      now.value = Date.now()
    }, 1000)
    const timer = setInterval(beat, Math.max(1000, (current.lease_seconds * 1000) / 4))
    cleanup(() => {
      clearInterval(clock)
      clearInterval(timer)
    })
  })
  watch(seconds, (left) => {
    if (left === 0) beat()
  })
  onMounted(() => {
    window.addEventListener('popstate', holdPage)
    void load()
  })
  onBeforeUnmount(() => {
    disposed = true
    window.removeEventListener('popstate', holdPage)
  })

  return {
    home,
    question,
    result,
    selected,
    loading,
    advancing,
    errorKey,
    disconnected,
    remaining,
    seconds,
    load,
    begin,
    choose,
    advance,
    beat,
  }
}
