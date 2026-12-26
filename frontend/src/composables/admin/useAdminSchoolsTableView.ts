/**
 * Filter and sort helpers for the admin schools table.
 */
import { type ComputedRef, computed, ref } from 'vue'

import { formatBeijingDate } from '@/utils/formatBeijingDateTime'
import { isOrgPrivatized } from '@/utils/orgPrivatization'

export type PrivatizedFilterValue = 'yes' | 'no' | ''
export type ColumnSortOrder = 'none' | 'asc' | 'desc'

export function useAdminSchoolsTableView(
  schools: ComputedRef<Record<string, unknown>[]>,
  t: (key: string) => string,
  dateLocale: ComputedRef<string>
) {
  const privatizedFilter = ref<PrivatizedFilterValue>('')
  const nameQuery = ref('')
  const tokenSortOrder = ref<ColumnSortOrder>('none')
  const expiresAtSortOrder = ref<ColumnSortOrder>('none')
  const userCountSortOrder = ref<ColumnSortOrder>('none')
  const managerCountSortOrder = ref<ColumnSortOrder>('none')
  const resourceUsageSortOrder = ref<ColumnSortOrder>('none')

  const columnSortOrders = [
    tokenSortOrder,
    expiresAtSortOrder,
    userCountSortOrder,
    managerCountSortOrder,
    resourceUsageSortOrder,
  ] as const

  const privatizedFilterOptions = computed(() => [
    { value: '' as const, label: t('common.all') as string, labelKey: 'common.all' },
    {
      value: 'yes' as const,
      label: t('admin.orgPrivateDifyYes') as string,
      labelKey: 'admin.orgPrivateDifyYes',
    },
    {
      value: 'no' as const,
      label: t('admin.orgPrivateDifyNo') as string,
      labelKey: 'admin.orgPrivateDifyNo',
    },
  ])

  function tokenTotal(row: Record<string, unknown>): number {
    const stats = row.token_stats as { total_tokens?: number } | undefined
    return stats?.total_tokens ?? 0
  }

  function userCountTotal(row: Record<string, unknown>): number {
    const count = row.user_count
    return typeof count === 'number' ? count : 0
  }

  function managerCountTotal(row: Record<string, unknown>): number {
    const count = row.manager_count
    return typeof count === 'number' ? count : 0
  }

  function resourceUsageTotal(row: Record<string, unknown>): number {
    const count = row.storage_used_bytes
    return typeof count === 'number' ? count : 0
  }

  function expiresAtDatePart(iso: string | null | undefined): string | null {
    if (!iso) {
      return null
    }
    const match = iso.match(/^(\d{4}-\d{2}-\d{2})/)
    return match ? match[1] : null
  }

  function expiresAtSortKey(row: Record<string, unknown>): number | null {
    const datePart = expiresAtDatePart(row.expires_at as string | null | undefined)
    if (!datePart) {
      return null
    }
    return new Date(`${datePart}T00:00:00+08:00`).getTime()
  }

  function expiresAtLabel(row: Record<string, unknown>): string {
    const datePart = expiresAtDatePart(row.expires_at as string | null | undefined)
    if (!datePart) {
      return t('admin.noExpiration') as string
    }
    return formatBeijingDate(datePart, dateLocale.value)
  }

  function compareExpiresAt(
    a: Record<string, unknown>,
    b: Record<string, unknown>,
    ascending: boolean
  ): number {
    const left = expiresAtSortKey(a)
    const right = expiresAtSortKey(b)
    if (left == null && right == null) {
      return 0
    }
    if (left == null) {
      return 1
    }
    if (right == null) {
      return -1
    }
    return ascending ? left - right : right - left
  }

  function sortTriangle(order: Exclude<ColumnSortOrder, 'none'>): string {
    return order === 'asc' ? '▲' : '▼'
  }

  function sortAriaValue(order: ColumnSortOrder): 'none' | 'ascending' | 'descending' {
    if (order === 'asc') {
      return 'ascending'
    }
    if (order === 'desc') {
      return 'descending'
    }
    return 'none'
  }

  const tokenSortAriaSort = computed(() => sortAriaValue(tokenSortOrder.value))
  const expiresAtSortAriaSort = computed(() => sortAriaValue(expiresAtSortOrder.value))
  const userCountSortAriaSort = computed(() => sortAriaValue(userCountSortOrder.value))
  const managerCountSortAriaSort = computed(() => sortAriaValue(managerCountSortOrder.value))
  const resourceUsageSortAriaSort = computed(() => sortAriaValue(resourceUsageSortOrder.value))

  const displayedSchools = computed(() => {
    let list = [...schools.value]
    if (privatizedFilter.value === 'yes') {
      list = list.filter((row) => isOrgPrivatized(row))
    } else if (privatizedFilter.value === 'no') {
      list = list.filter((row) => !isOrgPrivatized(row))
    }
    const needle = nameQuery.value.trim().toLowerCase()
    if (needle) {
      list = list.filter((row) => {
        const name = String(row.name ?? '').toLowerCase()
        const displayName = String(row.display_name ?? '').toLowerCase()
        return name.includes(needle) || displayName.includes(needle)
      })
    }
    if (tokenSortOrder.value === 'asc') {
      list.sort((a, b) => tokenTotal(a) - tokenTotal(b))
    } else if (tokenSortOrder.value === 'desc') {
      list.sort((a, b) => tokenTotal(b) - tokenTotal(a))
    } else if (expiresAtSortOrder.value === 'asc') {
      list.sort((a, b) => compareExpiresAt(a, b, true))
    } else if (expiresAtSortOrder.value === 'desc') {
      list.sort((a, b) => compareExpiresAt(a, b, false))
    } else if (userCountSortOrder.value === 'asc') {
      list.sort((a, b) => userCountTotal(a) - userCountTotal(b))
    } else if (userCountSortOrder.value === 'desc') {
      list.sort((a, b) => userCountTotal(b) - userCountTotal(a))
    } else if (managerCountSortOrder.value === 'asc') {
      list.sort((a, b) => managerCountTotal(a) - managerCountTotal(b))
    } else if (managerCountSortOrder.value === 'desc') {
      list.sort((a, b) => managerCountTotal(b) - managerCountTotal(a))
    } else if (resourceUsageSortOrder.value === 'asc') {
      list.sort((a, b) => resourceUsageTotal(a) - resourceUsageTotal(b))
    } else if (resourceUsageSortOrder.value === 'desc') {
      list.sort((a, b) => resourceUsageTotal(b) - resourceUsageTotal(a))
    }
    return list
  })

  function cycleColumnSort(active: (typeof columnSortOrders)[number]): void {
    if (active.value === 'none') {
      active.value = 'desc'
      columnSortOrders.forEach((order) => {
        if (order !== active) {
          order.value = 'none'
        }
      })
      return
    }
    if (active.value === 'desc') {
      active.value = 'asc'
      return
    }
    active.value = 'none'
  }

  function setPrivatizedFilter(value: PrivatizedFilterValue): void {
    privatizedFilter.value = value
  }

  function setNameQuery(value: string): void {
    nameQuery.value = value.trim()
  }

  function cycleTokenSort(): void {
    cycleColumnSort(tokenSortOrder)
  }

  function cycleExpiresAtSort(): void {
    cycleColumnSort(expiresAtSortOrder)
  }

  function cycleUserCountSort(): void {
    cycleColumnSort(userCountSortOrder)
  }

  function cycleManagerCountSort(): void {
    cycleColumnSort(managerCountSortOrder)
  }

  function cycleResourceUsageSort(): void {
    cycleColumnSort(resourceUsageSortOrder)
  }

  return {
    privatizedFilter,
    nameQuery,
    tokenSortOrder,
    expiresAtSortOrder,
    userCountSortOrder,
    managerCountSortOrder,
    resourceUsageSortOrder,
    privatizedFilterOptions,
    tokenTotal,
    userCountTotal,
    managerCountTotal,
    resourceUsageTotal,
    expiresAtDatePart,
    expiresAtLabel,
    sortTriangle,
    tokenSortAriaSort,
    expiresAtSortAriaSort,
    userCountSortAriaSort,
    managerCountSortAriaSort,
    resourceUsageSortAriaSort,
    displayedSchools,
    setPrivatizedFilter,
    setNameQuery,
    cycleTokenSort,
    cycleExpiresAtSort,
    cycleUserCountSort,
    cycleManagerCountSort,
    cycleResourceUsageSort,
  }
}
