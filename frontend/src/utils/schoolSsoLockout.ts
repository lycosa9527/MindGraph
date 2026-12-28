/**
 * School SSO usage lock (organization_sso_locked).
 *
 * Login still succeeds. Product APIs return 403 { code, message }.
 * UI: SchoolSsoLockOverlay in App.vue.
 */
import { ref } from 'vue'

export const SCHOOL_SSO_LOCKED_CODE = 'organization_sso_locked'

export const schoolSsoLockForced = ref(false)

function asRecord(value: unknown): Record<string, unknown> | null {
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    return null
  }
  return value as Record<string, unknown>
}

function payloadHasLockCode(payload: unknown): boolean {
  const root = asRecord(payload)
  if (!root) {
    return false
  }
  if (root.code === SCHOOL_SSO_LOCKED_CODE) {
    return true
  }
  const nested = root.detail
  if (typeof nested === 'string') {
    return nested.includes(SCHOOL_SSO_LOCKED_CODE)
  }
  const nestedRecord = asRecord(nested)
  return nestedRecord?.code === SCHOOL_SSO_LOCKED_CODE
}

export function isSchoolSsoLockedPayload(payload: unknown): boolean {
  return payloadHasLockCode(payload)
}

export function emitSchoolSsoLockFromPayload(payload: unknown): boolean {
  if (!payloadHasLockCode(payload)) {
    return false
  }
  schoolSsoLockForced.value = true
  return true
}

export function clearSchoolSsoLockForced(): void {
  schoolSsoLockForced.value = false
}
