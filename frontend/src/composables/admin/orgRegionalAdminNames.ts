/**
 * Regional-admin labels for the organization list.
 * The org list payload is preferred. When that payload has no names, the
 * bound-school records already readable from the user APIs fill the column.
 */
import { fetchAdminUserSchoolBindings, fetchAdminUsers } from '@/composables/queries/adminApi'

const REGIONAL_EXPERT_PAGE_SIZE = 100

function trimmedText(value: unknown): string {
  return String(value ?? '').trim()
}

function namesFromUnknownList(value: unknown): string[] {
  if (!Array.isArray(value)) {
    return []
  }
  return value.map((item) => trimmedText(item)).filter((name) => name !== '')
}

function namesFromAdminRecords(value: unknown): string[] {
  if (!Array.isArray(value)) {
    return []
  }
  return value
    .map((item) => {
      if (!item || typeof item !== 'object') {
        return ''
      }
      const name = 'name' in item ? trimmedText(item.name) : ''
      if (name !== '') {
        return name
      }
      return 'id' in item ? trimmedText(item.id) : ''
    })
    .filter((name) => name !== '')
}

export function regionalAdminNamesFromRow(row: Record<string, unknown>): string[] {
  const fromNames = namesFromUnknownList(row.regional_admin_names)
  if (fromNames.length > 0) {
    return fromNames
  }
  return namesFromAdminRecords(row.regional_admins)
}

function accountLabel(user: Record<string, unknown>): string {
  const name = trimmedText(user.name)
  if (name !== '') {
    return name
  }
  const phone = trimmedText(user.phone)
  if (phone !== '') {
    return phone
  }
  return trimmedText(user.id)
}

async function listRegionalExperts(): Promise<Record<string, unknown>[]> {
  const users: Record<string, unknown>[] = []
  let page = 1
  let totalPages = 1
  while (page <= totalPages) {
    const data = await fetchAdminUsers({
      page,
      page_size: REGIONAL_EXPERT_PAGE_SIZE,
      role: 'regional_expert',
    })
    users.push(...data.users)
    totalPages = Math.max(1, data.pagination.total_pages || 1)
    page += 1
  }
  return users
}

export async function loadRegionalAdminNamesByOrg(): Promise<Record<number, string[]>> {
  const experts = await listRegionalExperts()
  const namesByOrg: Record<number, string[]> = {}
  await Promise.all(
    experts.map(async (user) => {
      const userId = Number(user.id)
      if (!Number.isFinite(userId) || userId <= 0) {
        return
      }
      const label = accountLabel(user)
      if (label === '') {
        return
      }
      const bindings = await fetchAdminUserSchoolBindings(userId)
      for (const orgId of bindings.bound_org_ids) {
        const current = namesByOrg[orgId] ?? []
        if (!current.includes(label)) {
          namesByOrg[orgId] = [...current, label]
        }
      }
    })
  )
  return namesByOrg
}
