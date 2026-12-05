/**
 * Seminar file toasts: the action that failed, then the reason.
 */
import type { VNode } from 'vue'

import { bilingualNotifyMessage, joinNotifyMessages } from '@/i18n/bilingualNotifyMessage'

export type SeminarFileNoticeAction =
  'upload' | 'rename' | 'pin' | 'delete' | 'preview' | 'download' | 'archive' | 'shelf'

export type SeminarFileReason =
  | 'forbidden'
  | 'missing'
  | 'nameTooLong'
  | 'tooLarge'
  | 'badType'
  | 'renameType'
  | 'limit'
  | 'unsupported'
  | 'convert'
  | 'unknown'

const ACTION_KEY: Record<SeminarFileNoticeAction, string> = {
  upload: 'mindmate.folder.uploadFailed',
  rename: 'mindmate.folder.renameFailed',
  pin: 'mindmate.folder.pinFailed',
  delete: 'mindmate.folder.deleteFailed',
  preview: 'mindmate.docViewer.loadFailed',
  download: 'mindmate.folder.downloadFailed',
  archive: 'mindmate.folder.archiveFailed',
  shelf: 'mindmate.folder.shelfFailed',
}

function errorText(error: unknown): string {
  const message = error instanceof Error ? error.message : ''
  return message.trim().toLowerCase()
}

export function seminarFileReason(
  error: unknown,
  action: SeminarFileNoticeAction = 'upload'
): SeminarFileReason {
  const message = error instanceof Error ? error.message : ''
  const normalized = errorText(error)
  if (normalized.includes('name_too_long')) {
    return 'nameTooLong'
  }
  if (
    normalized.includes('permission_denied') ||
    normalized.includes('observer_readonly') ||
    normalized.includes('forbidden')
  ) {
    return 'forbidden'
  }
  if (
    normalized.includes('room_not_found') ||
    normalized.includes('file_missing') ||
    normalized.includes('preview_missing')
  ) {
    return 'missing'
  }
  if (
    message === 'file_too_large' ||
    normalized.includes('file_too_large') ||
    normalized.includes('too large') ||
    normalized.includes('413')
  ) {
    return 'tooLarge'
  }
  if (message === 'file_type' || normalized.includes('file_type')) {
    return action === 'rename' ? 'renameType' : 'badType'
  }
  if (message === 'file_limit' || normalized.includes('file_limit')) {
    return 'limit'
  }
  if (
    normalized.includes('preview_unsupported') &&
    (action === 'preview' || action === 'download')
  ) {
    return 'unsupported'
  }
  if (
    action === 'preview' &&
    (normalized.includes('preview_failed') || normalized.includes('503'))
  ) {
    return 'convert'
  }
  return 'unknown'
}

export function seminarFileNotice(
  error: unknown,
  action: SeminarFileNoticeAction
): { actionKey: string; reasonKey: string; reason: SeminarFileReason } {
  const reason = seminarFileReason(error, action)
  return {
    actionKey: ACTION_KEY[action],
    reasonKey: `mindmate.folder.reason.${reason}`,
    reason,
  }
}

/** Action, then why: no permission, file gone, wrong type, and the rest. */
export function seminarFileFailureMessage(
  error: unknown,
  action: SeminarFileNoticeAction
): string | VNode {
  const notice = seminarFileNotice(error, action)
  return joinNotifyMessages([
    bilingualNotifyMessage(notice.actionKey),
    bilingualNotifyMessage(notice.reasonKey),
  ])
}

/** Transient archive failures can be tried again. A refused file should not. */
export function seminarFileFailureRetries(error: unknown): boolean {
  const reason = seminarFileReason(error, 'archive')
  return reason === 'unknown' || reason === 'convert'
}
