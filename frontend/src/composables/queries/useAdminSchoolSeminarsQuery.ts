/**
 * TanStack Query hooks for the school-dashboard seminar list.
 */
import { type MaybeRefOrGetter, computed, toValue } from 'vue'

import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'

import { ADMIN_STALE_MS, adminKeys } from './adminKeys'
import { closeAdminSchoolSeminar, fetchAdminSchoolSeminars } from './adminSchoolSeminarsApi'

export function useAdminSchoolSeminarsQuery(
  organizationId: MaybeRefOrGetter<number | null | undefined>
) {
  return useQuery({
    queryKey: computed(() => adminKeys.schoolSeminars(toValue(organizationId) ?? 0)),
    queryFn: ({ signal }) => {
      const id = toValue(organizationId)
      if (id == null) {
        throw new Error('Organization id is required')
      }
      return fetchAdminSchoolSeminars(id, signal)
    },
    staleTime: ADMIN_STALE_MS.stats,
    enabled: computed(() => toValue(organizationId) != null),
  })
}

export function useCloseAdminSchoolSeminar(organizationId: MaybeRefOrGetter<number>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (sessionId: string) => closeAdminSchoolSeminar(toValue(organizationId), sessionId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: adminKeys.schoolSeminars(toValue(organizationId)),
      })
    },
  })
}
