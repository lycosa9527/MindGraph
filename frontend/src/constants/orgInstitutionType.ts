/**
 * Partner organization institution types for the national cooperation map.
 */
export const ORG_INSTITUTION_TYPES = [
  'primary',
  'junior',
  'senior',
  'nine_year',
  'complete_secondary',
  'twelve_year',
  'regional',
  'research',
] as const

export type OrgInstitutionType = (typeof ORG_INSTITUTION_TYPES)[number]

export const ORG_INSTITUTION_TYPE_LABEL_KEYS: Record<OrgInstitutionType, string> = {
  primary: 'admin.orgInstitutionTypePrimary',
  junior: 'admin.orgInstitutionTypeJunior',
  senior: 'admin.orgInstitutionTypeSenior',
  nine_year: 'admin.orgInstitutionTypeNineYear',
  complete_secondary: 'admin.orgInstitutionTypeCompleteSecondary',
  twelve_year: 'admin.orgInstitutionTypeTwelveYear',
  regional: 'admin.orgInstitutionTypeRegional',
  research: 'admin.orgInstitutionTypeResearch',
}

export function isOrgInstitutionType(value: unknown): value is OrgInstitutionType {
  return typeof value === 'string' && (ORG_INSTITUTION_TYPES as readonly string[]).includes(value)
}
