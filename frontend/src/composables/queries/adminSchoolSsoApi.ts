/**
 * Admin API for per-organization school-platform SSO.
 */
import { adminFetchJson } from '@/composables/queries/adminApi'

export interface AdminOrganizationSchoolSsoConfig {
  organization_id: number
  enabled: boolean
  locked: boolean
  slug: string
  authorize_url: string
  token_url: string
  userinfo_url: string
  client_id: string
  client_secret_set: boolean
  scope: string
  jump_url: string
  login_url: string
  callback_url: string
}

export async function fetchAdminOrganizationSchoolSso(
  orgId: number
): Promise<AdminOrganizationSchoolSsoConfig> {
  return adminFetchJson(`/api/auth/admin/organizations/${orgId}/school-sso`)
}

export async function updateAdminOrganizationSchoolSso(
  orgId: number,
  body: {
    enabled: boolean
    locked: boolean
    slug: string
    authorizeUrl: string
    tokenUrl: string
    userinfoUrl: string
    clientId: string
    clientSecret?: string
    clearClientSecret?: boolean
    scope: string
    jumpUrl: string
  }
): Promise<AdminOrganizationSchoolSsoConfig> {
  return adminFetchJson(`/api/auth/admin/organizations/${orgId}/school-sso`, {
    method: 'PUT',
    body: JSON.stringify({
      enabled: body.enabled,
      locked: body.locked,
      slug: body.slug,
      authorizeUrl: body.authorizeUrl,
      tokenUrl: body.tokenUrl,
      userinfoUrl: body.userinfoUrl,
      clientId: body.clientId,
      clientSecret: body.clientSecret,
      clearClientSecret: body.clearClientSecret,
      scope: body.scope,
      jumpUrl: body.jumpUrl,
    }),
  })
}
