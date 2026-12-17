/**
 * Teacher certification API. Papers never include the correct choice.
 */
import { useUIStore } from '@/stores/ui'
import { apiRequestJson } from '@/utils/apiClient'
import { beijingDateKey, parseApiInstant } from '@/utils/beijingClock'

export interface CertExamCard {
  id: string
  title: string
  pass_percent: number
  time_limit_seconds: number
  question_count: number
  lesson_count?: number
  pool_size?: number
  ready: boolean
  open_attempt_id: string | null
}

export interface CertMine {
  number: string
  title: string
  issued_at: string
  status: string
}

export interface CertHome {
  exams: CertExamCard[]
  closed?: CertResult[]
  certificates: CertMine[]
}

export interface CertChoice {
  id: string
  text: string
}

export interface CertQuestionView {
  id: string
  stem: string
  choices: CertChoice[]
}

export interface CertQuestionState {
  kind: 'question'
  attempt_id: string
  exam_id: string
  title: string
  expires_at: string
  index: number
  total: number
  question: CertQuestionView
  selected: string | null
  lease_seconds: number
  review: 'withheld'
}

export interface CertResult {
  kind: 'result'
  ended: 'submitted' | 'expired' | 'abandoned' | string
  attempt_id: string
  score_percent: number
  passed: boolean
  certificate_number: string | null
  review: 'withheld'
}

export type CertStep = CertQuestionState | CertResult

export function isCertResult(step: CertStep): step is CertResult {
  return step.kind === 'result'
}

export interface CertVerify {
  number: string
  holder_name: string
  title: string
  certificate_title?: string
  issuer_name?: string
  issued_at: string
  status: string
}

export interface CertificateRecords {
  items: CertVerify[]
  total: number
}

export function certificateDate(issuedAt: string): string {
  const date = parseApiInstant(issuedAt)
  return date ? beijingDateKey(date) : '—'
}

export function fetchCertificateRecords(
  q: string,
  offset: number,
  limit: number
): Promise<CertificateRecords> {
  const params = new URLSearchParams({ q, offset: String(offset), limit: String(limit) })
  return apiRequestJson(`/api/certification/certificates?${params}`)
}

export function revokeCertificate(number: string): Promise<{ ok: boolean }> {
  return apiRequestJson(`/api/certification/certificates/${encodeURIComponent(number)}/revoke`, {
    method: 'POST',
  })
}

export interface CertLibraryQuestion {
  id: string
  topic: string
  family_key: string
  stem_zh: string
  stem_en: string
  choices: { id: string; zh: string; en: string }[]
  correct_choice_id: string
  status: string
}

export interface CertLibrary {
  exam: {
    id: string
    title: string
    pass_percent: number
    time_limit_seconds: number
    question_count: number
    lesson_count: number
    pool_size: number
    ready: boolean
  }
  questions: CertLibraryQuestion[]
}

export interface CertOverlap {
  draws: number
  paper_size: number
  max_shared: number
}

export function fetchCertHome(): Promise<CertHome> {
  return apiRequestJson<CertHome>('/api/certification/exams')
}

export function startCertAttempt(examId: string): Promise<CertStep> {
  return apiRequestJson<CertStep>(`/api/certification/exams/${examId}/attempts`, {
    method: 'POST',
  })
}

export function advanceCertAttempt(attemptId: string, choiceId: string): Promise<CertStep> {
  return apiRequestJson<CertStep>(`/api/certification/attempts/${attemptId}/next`, {
    method: 'POST',
    body: JSON.stringify({ choice_id: choiceId }),
  })
}

export function beatCertAttempt(attemptId: string, choiceId: string | null): Promise<CertStep> {
  return apiRequestJson<CertStep>(`/api/certification/attempts/${attemptId}/heartbeat`, {
    method: 'POST',
    body: JSON.stringify({ choice_id: choiceId }),
  })
}

export function fetchCertLibrary(): Promise<CertLibrary> {
  return apiRequestJson<CertLibrary>('/api/certification/library')
}

export function addCertQuestion(body: {
  topic: string
  family_key: string
  stem_zh: string
  stem_en: string
  choices: { zh: string; en: string }[]
  correct_index: number
}): Promise<{ id: string }> {
  return apiRequestJson('/api/certification/library/questions', {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function retireCertQuestion(questionId: string): Promise<{ ok: boolean }> {
  return apiRequestJson(`/api/certification/library/questions/${questionId}/retire`, {
    method: 'POST',
  })
}

export function saveCertBlueprint(body: {
  pass_percent: number
  time_limit_seconds: number
}): Promise<{ ok: boolean }> {
  return apiRequestJson('/api/certification/library/blueprint', {
    method: 'PUT',
    body: JSON.stringify(body),
  })
}

export function fetchCertOverlap(): Promise<CertOverlap> {
  return apiRequestJson<CertOverlap>('/api/certification/library/overlap')
}

export async function verifyCertificate(number: string): Promise<CertVerify> {
  const language = useUIStore().language
  const response = await fetch(`/api/certification/verify/${encodeURIComponent(number)}`, {
    headers: { 'X-Language': language },
    cache: 'no-store',
  })
  if (!response.ok) {
    throw new Error(response.status === 404 ? 'not_found' : 'unavailable')
  }
  return (await response.json()) as CertVerify
}
