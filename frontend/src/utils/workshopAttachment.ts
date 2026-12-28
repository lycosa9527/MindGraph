/** Workshop uploads and embeds return authenticated download paths, never storage URLs. */
export function isWorkshopAttachmentPath(path: unknown): path is string {
  return (
    typeof path === 'string' && /^\/api\/workshop-chat\/attachments\/[1-9]\d*\/download$/.test(path)
  )
}

export function workshopAttachmentMarkdown(
  upload: { filename?: string; file_path?: unknown },
  file: File
): string | null {
  if (!isWorkshopAttachmentPath(upload.file_path)) return null
  const prefix = file.type.startsWith('image/') ? '!' : ''
  return `${prefix}[${upload.filename || file.name}](${upload.file_path})`
}
