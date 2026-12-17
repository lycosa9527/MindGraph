import { isPaidSchoolTier, normalizeSchoolTier } from '@/constants/schoolTier'

/**
 * Derived organization privatization state for admin organization tables.
 * Prefer API `is_privatized`. Older responses fall back to the school version:
 * a paid tier is privatized, and 体验版 is not.
 */
export function isOrgPrivatized(row: Record<string, unknown>): boolean {
  if (typeof row.is_privatized === 'boolean') {
    return row.is_privatized
  }
  return isPaidSchoolTier(normalizeSchoolTier(row.school_tier))
}

const PRIVATIZED_FILTER_VALUE_YES = 'yes'
const PRIVATIZED_FILTER_VALUE_NO = 'no'

export function buildPrivatizedColumnFilters(
  yesLabel: string,
  noLabel: string
): Array<{ text: string; value: string }> {
  return [
    { text: yesLabel, value: PRIVATIZED_FILTER_VALUE_YES },
    { text: noLabel, value: PRIVATIZED_FILTER_VALUE_NO },
  ]
}

export function filterOrgByPrivatized(value: string, row: Record<string, unknown>): boolean {
  const privatized = isOrgPrivatized(row)
  if (value === PRIVATIZED_FILTER_VALUE_YES) {
    return privatized
  }
  if (value === PRIVATIZED_FILTER_VALUE_NO) {
    return !privatized
  }
  return true
}
