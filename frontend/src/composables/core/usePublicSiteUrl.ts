/**
 * Public site URL for user-facing links (matches server EXTERNAL_BASE_URL from .env).
 * Falls back to window.location.origin when unset (e.g. local dev).
 */
import { computed } from 'vue'

import { rewriteLegacyPublicOrigin } from '@/constants/publicHosts'
import { useFeatureFlagsStore } from '@/stores/featureFlags'

export function usePublicSiteUrl() {
  const store = useFeatureFlagsStore()
  const publicSiteUrl = computed(() => {
    const raw = store.flags?.external_base_url?.trim()
    if (raw) {
      return rewriteLegacyPublicOrigin(raw)
    }
    if (typeof window !== 'undefined') {
      return rewriteLegacyPublicOrigin(window.location.origin)
    }
    return ''
  })
  return { publicSiteUrl }
}

/** Prefer the school host when 组织管理 has saved one. */
export function schoolInviteSiteUrl(
  publicHostname: string | null | undefined,
  fallback: string
): string {
  const host = (publicHostname ?? '').trim().toLowerCase().replace(/\.$/, '')
  if (!host || host.includes('/') || host.includes(':')) {
    return fallback
  }
  return `https://${host}`
}
