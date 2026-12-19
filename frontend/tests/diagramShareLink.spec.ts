import { describe, expect, it } from 'vitest'

import {
  composeShareLinkPermission,
  diagramShareDisplayUrl,
  diagramShareUrl,
  isDiagramSharePermission,
  shareLinkAccess,
  shareLinkAudience,
  shareLinkCollabOn,
} from '@/utils/diagramShareLink'

describe('diagramShareLink', () => {
  it('keeps the dedicated link on the current host', () => {
    expect(diagramShareUrl('/l/AbCdEfGh2345', 'https://yannan.mindspringedu.com')).toBe(
      'https://yannan.mindspringedu.com/l/AbCdEfGh2345'
    )
  })

  it('shows the host and path without the scheme', () => {
    expect(diagramShareDisplayUrl('https://www.mindspringedu.com/l/AbCdEfGh2345')).toBe(
      'www.mindspringedu.com/l/AbCdEfGh2345'
    )
  })

  it('accepts only the share-panel permissions', () => {
    expect(isDiagramSharePermission('specified')).toBe(true)
    expect(isDiagramSharePermission('anyone_edit')).toBe(true)
    expect(isDiagramSharePermission('public')).toBe(false)
  })

  it('maps the collaboration toggle and the two WPS dropdowns', () => {
    expect(shareLinkCollabOn('specified')).toBe(false)
    expect(shareLinkCollabOn('org_view')).toBe(true)
    expect(shareLinkAudience('anyone_edit')).toBe('anyone')
    expect(shareLinkAccess('org_edit')).toBe('edit')
    expect(composeShareLinkPermission('org', 'view')).toBe('org_view')
    expect(composeShareLinkPermission('anyone', 'edit')).toBe('anyone_edit')
  })
})
