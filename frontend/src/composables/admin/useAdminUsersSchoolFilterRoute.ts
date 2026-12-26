/**
 * Users tab school filter. Opening 用户管理 starts with all users;
 * picking a school still syncs organization_id for superadmin.
 */
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { useAuthStore } from '@/stores'

export function useAdminUsersSchoolFilterRoute() {
  const route = useRoute()
  const router = useRouter()
  const authStore = useAuthStore()
  const orgFilter = ref<number | ''>('')

  function syncOrgFilterToRoute(value: number | ''): void {
    const current = route.query.organization_id
    const next = value === '' ? undefined : String(value)
    const currentNorm = typeof current === 'string' && current.trim() ? current : undefined
    if (next === currentNorm) {
      return
    }
    const query: Record<string, string | string[]> = { ...route.query, tab: 'users' }
    if (next == null) {
      delete query.organization_id
    } else {
      query.organization_id = next
    }
    void router.replace({ query })
  }

  function onOrgFilterChange(value: number | ''): void {
    orgFilter.value = value
    if (authStore.isSuperAdmin) {
      syncOrgFilterToRoute(value)
    }
  }

  return {
    orgFilter,
    syncOrgFilterToRoute,
    onOrgFilterChange,
  }
}
