/** Only an explicit composer command can authorize publication, never model or skill text. */
export function libraryReply(prompt: string, offered: boolean): 'save' | 'decline' | undefined {
  const text = prompt
    .trim()
    .toLowerCase()
    .replace(/[。.!！]+$/, '')
    .replace(/\s+/g, ' ')
  if (offered) {
    if (/^(?:yes(?:,? please)?|sure|ok|好|好的|可以|是|是的|确认|保存吧)$/.test(text)) return 'save'
    if (
      /^(?:no|no,? thanks|not now|暂不保存|暂时不保存|不|不用|先不保存|不要保存|不保存)$/.test(text)
    )
      return 'decline'
  }
  const zh = text.replaceAll(' ', '')
  const request = zh
    .replace(/^(?:请|麻烦你)?(?:帮我|给我)?/, '')
    .replace(/^(?:把|将)?(?:这个|当前|这版|这一版|该|这个版本的)?(?:互动网页|网页|页面|它)/, '')
    .replace(/^[把将]?(?:这版|这一版|当前版本|这个版本)/, '')
    .replace(/[，,]?(?:并|然后|再)?(?:给我|发给我|返回|生成)(?:分享|url)?(?:链接|网址|url)$/, '')
  if (
    /^(?:保存|存|发布|上传)(?:到|至|在)(?:我的)?(?:平台|作品库|成果库)(?:的?互动网页)?(?:上|里)?[吧啊]?$/.test(
      request
    )
  )
    return 'save'
  if (offered && /^保存(?:一下|吧)?$/.test(request)) return 'save'
  const en = text
    .replace(/^(?:(?:can|could|would) you )?(?:please )?/, '')
    .replace(
      / (?:it|this page|this version|this|the page|the current page|the interactive page)(?= |$)/,
      ''
    )
    .replace(/,? (?:and )?(?:give|send|show) me (?:a |the )?(?:share )?(?:url link|url|link)$/, '')
  if (/^(?:save|publish|upload) (?:to|on) (?:my |the )?(?:platform|library|mindgraph)$/.test(en))
    return 'save'
  if (offered && en === 'save') return 'save'
}

export interface Publication {
  path: string
  expiresAt: string | null
}

/** Stored task snapshots are client-supplied. Accept only the library's relative share route. */
export function isPublication(value: Publication) {
  return (
    typeof value?.path === 'string' &&
    /^\/c\/[a-zA-Z0-9_-]+$/.test(value.path) &&
    (value.expiresAt === null ||
      (typeof value.expiresAt === 'string' && Number.isFinite(Date.parse(value.expiresAt))))
  )
}
