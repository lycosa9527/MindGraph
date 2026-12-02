import { isCnMainlandMobile } from '@/utils/accountPhone'

/** Limits mirror backend SchoolConsultationBody / school_consult_validation.py */

export const SCHOOL_CONSULT_LIMITS = {
  name: 64,
  phone: 32,
  organization: 128,
  note: 500,
  topics: 6,
} as const

/** Stable API topic ids — labels via i18n `thinkingCoins.school.topic.*`. */
export const SCHOOL_CONSULT_TOPIC_IDS = [
  'school_private',
  'personal_membership',
  'product_demo',
  'tech_support',
  'partnership',
  'other',
] as const

export type SchoolConsultTopicId = (typeof SCHOOL_CONSULT_TOPIC_IDS)[number]

const ORG_REQUIRED_TOPICS: ReadonlySet<SchoolConsultTopicId> = new Set([
  'school_private',
  'partnership',
])

export type SchoolConsultValidationError =
  'required' | 'invalidPhone' | 'tooLong' | 'topicsRequired' | 'noteRequired'

export interface SchoolConsultFormValues {
  name: string
  phone: string
  organization: string
  note: string
  topics: SchoolConsultTopicId[]
}

const PHONE_ALLOWED_CHARS = /^[\d\s+\-()]+$/
const TOPIC_ID_SET: ReadonlySet<string> = new Set(SCHOOL_CONSULT_TOPIC_IDS)

function isDisallowedControl(code: number): boolean {
  return code <= 8 || code === 11 || code === 12 || (code >= 14 && code <= 31) || code === 127
}

function stripDisallowedControls(value: string): string {
  let out = ''
  for (const char of value) {
    if (!isDisallowedControl(char.charCodeAt(0))) {
      out += char
    }
  }
  return out
}

function collapseWhitespace(value: string, keepNewlines: boolean): string {
  if (keepNewlines) {
    return value
      .split('\n')
      .map((line) => line.replace(/[ \t]+/g, ' ').trim())
      .filter((line) => line.length > 0)
      .join('\n')
  }
  return value.replace(/\s+/g, ' ').trim()
}

function sanitizeField(
  value: string,
  maxLen: number,
  keepNewlines: boolean
): { ok: true; value: string } | { ok: false; error: SchoolConsultValidationError } {
  let cleaned = value.trim()
  if (!cleaned) {
    return { ok: false, error: 'required' }
  }
  cleaned = stripDisallowedControls(cleaned)
  cleaned = cleaned.replace(/<@[^>\s]+>/g, '')
  cleaned = collapseWhitespace(cleaned, keepNewlines)
  if (!cleaned) {
    return { ok: false, error: 'required' }
  }
  if (cleaned.length > maxLen) {
    return { ok: false, error: 'tooLong' }
  }
  return { ok: true, value: cleaned }
}

function validatePhone(
  value: string
): { ok: true; value: string } | { ok: false; error: SchoolConsultValidationError } {
  const cleaned = value.trim()
  if (!cleaned) {
    return { ok: false, error: 'required' }
  }
  if (cleaned.length > SCHOOL_CONSULT_LIMITS.phone) {
    return { ok: false, error: 'tooLong' }
  }
  if (!PHONE_ALLOWED_CHARS.test(cleaned)) {
    return { ok: false, error: 'invalidPhone' }
  }
  const digits = cleaned.replace(/\D/g, '')
  if (digits.length < 7 || digits.length > 15) {
    return { ok: false, error: 'invalidPhone' }
  }
  return { ok: true, value: cleaned }
}

export function normalizeConsultTopics(topics: readonly string[]): SchoolConsultTopicId[] {
  const normalized: SchoolConsultTopicId[] = []
  const seen = new Set<string>()
  for (const raw of topics) {
    const topic = raw.trim()
    if (!TOPIC_ID_SET.has(topic) || seen.has(topic)) {
      continue
    }
    seen.add(topic)
    normalized.push(topic as SchoolConsultTopicId)
    if (normalized.length >= SCHOOL_CONSULT_LIMITS.topics) {
      break
    }
  }
  return normalized
}

export function organizationRequiredForTopics(topics: readonly SchoolConsultTopicId[]): boolean {
  return topics.some((topic) => ORG_REQUIRED_TOPICS.has(topic))
}

export function noteRequiredForTopics(topics: readonly SchoolConsultTopicId[]): boolean {
  return topics.includes('other')
}

export function validateSchoolConsultForm(form: SchoolConsultFormValues):
  | { ok: true; values: SchoolConsultFormValues }
  | {
      ok: false
      error: SchoolConsultValidationError
      field: keyof SchoolConsultFormValues
    } {
  const topics = normalizeConsultTopics(form.topics)
  if (topics.length === 0) {
    return { ok: false, error: 'topicsRequired', field: 'topics' }
  }

  const nameResult = sanitizeField(form.name, SCHOOL_CONSULT_LIMITS.name, false)
  if (!nameResult.ok) {
    return { ok: false, error: nameResult.error, field: 'name' }
  }

  const phoneResult = validatePhone(form.phone)
  if (!phoneResult.ok) {
    return { ok: false, error: phoneResult.error, field: 'phone' }
  }

  const orgTrimmed = form.organization.trim()
  let organization = ''
  if (orgTrimmed) {
    const orgResult = sanitizeField(orgTrimmed, SCHOOL_CONSULT_LIMITS.organization, false)
    if (!orgResult.ok) {
      return { ok: false, error: orgResult.error, field: 'organization' }
    }
    organization = orgResult.value
  } else if (organizationRequiredForTopics(topics)) {
    return { ok: false, error: 'required', field: 'organization' }
  }

  const noteTrimmed = form.note.trim()
  let noteValue = ''
  if (noteTrimmed) {
    const noteResult = sanitizeField(noteTrimmed, SCHOOL_CONSULT_LIMITS.note, true)
    if (!noteResult.ok) {
      return { ok: false, error: noteResult.error, field: 'note' }
    }
    noteValue = noteResult.value
  } else if (noteRequiredForTopics(topics)) {
    return { ok: false, error: 'noteRequired', field: 'note' }
  }

  return {
    ok: true,
    values: {
      name: nameResult.value,
      phone: phoneResult.value,
      organization,
      note: noteValue,
      topics,
    },
  }
}

export function consultProfileFromAccount(input: {
  username?: string | null
  phone?: string | null
  schoolName?: string | null
}): { name: string; phone: string; organization: string } {
  const username = (input.username || '').trim()
  const storedPhone = (input.phone || '').trim()
  const phone = isCnMainlandMobile(storedPhone) ? storedPhone : ''
  const organization = (input.schoolName || '').trim()
  const looksLikeAccountKey =
    /^\d{7,15}$/.test(username) || (storedPhone !== '' && username === storedPhone)
  const name = looksLikeAccountKey ? '' : username
  return {
    name: name.slice(0, SCHOOL_CONSULT_LIMITS.name),
    phone: phone.slice(0, SCHOOL_CONSULT_LIMITS.phone),
    organization: organization.slice(0, SCHOOL_CONSULT_LIMITS.organization),
  }
}

export function schoolConsultValidationMessageKey(error: SchoolConsultValidationError): string {
  switch (error) {
    case 'required':
      return 'thinkingCoins.school.validationRequired'
    case 'invalidPhone':
      return 'thinkingCoins.school.validationPhone'
    case 'tooLong':
      return 'thinkingCoins.school.validationTooLong'
    case 'topicsRequired':
      return 'thinkingCoins.school.validationTopics'
    case 'noteRequired':
      return 'thinkingCoins.school.validationNoteRequired'
    default:
      return 'thinkingCoins.school.submitFailed'
  }
}
