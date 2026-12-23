/**
 * CanvasPage listeners for ribbon commands that the page already owns.
 */
import { type Ref } from 'vue'

import { eventBus } from '@/composables/core/useEventBus'

export function registerMindMapRibbonPageBridge(options: {
  handleSaveKey: (folderId?: string) => void | Promise<void>
  handleSnapshotRecall: (version: number) => void
  handleSnapshotDelete: (version: number) => void
  handleSnapshotRename: (version: number) => void
  handleRestoreCurrentVersion: () => void
  handleStartPresentationWithTier: () => void | Promise<void>
  handleStartSlidesWithTier: () => void | Promise<void>
  handlePresentationNext: () => void
  handlePresentationPrev: () => void
  handlePresentationExit: () => void | Promise<void>
  handleOpenCollab: (mode: 'organization' | 'network' | 'stop') => void
  handleHandToolToggle: (active: boolean) => void
  handToolActive: Ref<boolean>
}): void {
  eventBus.onWithOwner(
    'canvas:save_requested',
    ({ folderId }) => {
      void options.handleSaveKey(folderId)
    },
    'CanvasPage'
  )
  eventBus.onWithOwner(
    'snapshot:recall_requested',
    ({ versionNumber }) => {
      void options.handleSnapshotRecall(versionNumber)
    },
    'CanvasPage'
  )
  eventBus.onWithOwner(
    'snapshot:delete_requested',
    ({ versionNumber }) => {
      void options.handleSnapshotDelete(versionNumber)
    },
    'CanvasPage'
  )
  eventBus.onWithOwner(
    'snapshot:rename_requested',
    ({ versionNumber }) => {
      void options.handleSnapshotRename(versionNumber)
    },
    'CanvasPage'
  )
  eventBus.onWithOwner(
    'snapshot:current_requested',
    () => {
      void options.handleRestoreCurrentVersion()
    },
    'CanvasPage'
  )
  eventBus.onWithOwner(
    'presentation:start_requested',
    () => {
      void options.handleStartPresentationWithTier()
    },
    'CanvasPage'
  )
  eventBus.onWithOwner(
    'presentation:slides_requested',
    () => {
      void options.handleStartSlidesWithTier()
    },
    'CanvasPage'
  )
  eventBus.onWithOwner(
    'presentation:next_requested',
    () => {
      options.handlePresentationNext()
    },
    'CanvasPage'
  )
  eventBus.onWithOwner(
    'presentation:prev_requested',
    () => {
      options.handlePresentationPrev()
    },
    'CanvasPage'
  )
  eventBus.onWithOwner(
    'presentation:exit_requested',
    () => {
      void options.handlePresentationExit()
    },
    'CanvasPage'
  )
  eventBus.onWithOwner(
    'collab:open_requested',
    ({ mode }) => {
      options.handleOpenCollab(mode)
    },
    'CanvasPage'
  )
  eventBus.onWithOwner(
    'view:hand_tool_toggle_requested',
    ({ active }) => {
      options.handleHandToolToggle(active ?? !options.handToolActive.value)
    },
    'CanvasPage'
  )
}
