/**
 * Dedicated diagram share URLs stay on the current host so a school
 * subdomain link opens the same app the teacher is using.
 */

export const DIAGRAM_SHARE_PERMISSIONS = [
  'specified',
  'org_view',
  'org_edit',
  'anyone_view',
  'anyone_edit',
] as const

export type DiagramSharePermission = (typeof DIAGRAM_SHARE_PERMISSIONS)[number]

export function isDiagramSharePermission(value: string): value is DiagramSharePermission {
  return (DIAGRAM_SHARE_PERMISSIONS as readonly string[]).includes(value)
}

export function diagramShareUrl(path: string, origin = window.location.origin): string {
  const cleaned = path.startsWith('/') ? path : `/${path}`
  return `${origin.replace(/\/$/, '')}${cleaned}`
}

export function diagramShareDisplayUrl(url: string): string {
  return url.replace(/^https?:\/\//, '')
}

export type DiagramShareAudience = 'org' | 'anyone'
export type DiagramShareAccess = 'view' | 'edit'

export function shareLinkCollabOn(permission: DiagramSharePermission): boolean {
  return permission !== 'specified'
}

export function shareLinkAudience(permission: DiagramSharePermission): DiagramShareAudience {
  return permission.startsWith('anyone') ? 'anyone' : 'org'
}

export function shareLinkAccess(permission: DiagramSharePermission): DiagramShareAccess {
  return permission.endsWith('edit') ? 'edit' : 'view'
}

export function composeShareLinkPermission(
  audience: DiagramShareAudience,
  access: DiagramShareAccess
): DiagramSharePermission {
  if (audience === 'anyone') {
    return access === 'edit' ? 'anyone_edit' : 'anyone_view'
  }
  return access === 'edit' ? 'org_edit' : 'org_view'
}
