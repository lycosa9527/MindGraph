import { afterEach, describe, expect, it, vi } from 'vitest'

import router from '@/router'
import { certExamLock, isCertExamPath, setCertExamLock } from '@/utils/certificationLock'

const checkAuth = vi.hoisted(() => vi.fn())
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({ checkAuth, isTeacher: true }),
}))
vi.mock('@/stores/featureFlags', () => ({
  useFeatureFlagsStore: () => ({
    fetchFlags: vi.fn(),
    getFeatureTraining: () => false,
    getFeatureCertification: () => true,
  }),
}))
vi.mock('@/stores/ui', () => ({ useUIStore: () => ({ syncGuestLocaleFromBrowser: vi.fn() }) }))
vi.mock('@/composables/core/useMobileDetect', () => ({
  refreshOfficeEmbedLayout: vi.fn(),
  useMobileDetect: () => ({ isMobile: { value: false } }),
}))
vi.mock('@/utils/requiredTrainingGate', () => ({ requiredTrainingRedirect: vi.fn() }))
vi.mock('@/pages/AuthPage.vue', () => ({ default: {} }))
vi.mock('@/pages/CertificationPage.vue', () => ({ default: {} }))

afterEach(() => {
  setCertExamLock(false)
  checkAuth.mockReset()
})

describe('certification exam lock path', () => {
  it('keeps the sitter on the exam page only', () => {
    expect(isCertExamPath('/certification')).toBe(true)
    expect(isCertExamPath('/certification/')).toBe(true)
    expect(isCertExamPath('/certification/library')).toBe(false)
    expect(isCertExamPath('/mindmate')).toBe(false)
    expect(isCertExamPath('/certificate/MG-T-1')).toBe(false)
  })

  it('releases the persisted lock when an unauthenticated reload needs sign-in', async () => {
    checkAuth
      .mockResolvedValueOnce(false)
      .mockResolvedValueOnce(false)
      .mockRejectedValue(new Error('Unexpected authentication redirect loop'))
    setCertExamLock(true)
    await router.push('/certification')
    expect(router.currentRoute.value.name).toBe('Auth')
    expect(router.currentRoute.value.query.redirect).toBe('/certification')
    expect(certExamLock.value).toBe(false)
    expect(sessionStorage.getItem('mindgraph_cert_exam_lock')).toBeNull()
  })

  it('keeps authenticated sitters on the exam even when navigating to sign-in', async () => {
    checkAuth.mockResolvedValue(true)
    setCertExamLock(true)
    await router.push('/auth')
    expect(router.currentRoute.value.name).toBe('Certification')
    expect(certExamLock.value).toBe(true)
  })
})
