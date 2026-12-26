import { eventBus } from '@/composables/core/useEventBus'
import { applyKittySelectionTarget } from '@/composables/kitty/kittySelectionApply'
import { traceKittyWorkflow } from '@/composables/kitty/kittyWorkflowTrace'
import {
  claimWorkbuddyCommand,
  recallWorkbuddyCommandAck,
  rememberWorkbuddyCommandAck,
} from '@/composables/workbuddy/workbuddyCanvasAck'
import { executeWorkbuddyCanvasCommand } from '@/composables/workbuddy/workbuddyCanvasCommands'
import { workbuddyLiveSnapshot } from '@/composables/workbuddy/workbuddyCanvasSnapshot'
import { isAiContentLevelId } from '@/config/aiContentLevels'
import { useDiagramStore } from '@/stores'
import { useAiContentLevelStore } from '@/stores/aiContentLevel'
import { useKittySessionStore } from '@/stores/kittySession'
import { isMindMapNumberingGlyphStyle } from '@/utils/mindMapBranchNumbering'

export function executeKittyAgentAction(action: string, params: Record<string, unknown>): void {
  eventBus.emit('voice:action_executed', { action, params })
  traceKittyWorkflow('mobile', 'canvas_action', action, { action })

  switch (action) {
    case 'open_mindmate':
    case 'open_thinkguide':
      eventBus.emit('panel:open_requested', { panel: 'mindmate', source: 'kitty_agent' })
      break

    case 'close_mindmate':
    case 'close_thinkguide':
      eventBus.emit('panel:close_requested', { panel: 'mindmate', source: 'kitty_agent' })
      break

    case 'open_ai_brainstorm':
      eventBus.emit('panel:open_requested', { panel: 'diagramBrainstorm', source: 'kitty_agent' })
      break

    case 'close_ai_brainstorm':
      eventBus.emit('panel:close_requested', { panel: 'diagramBrainstorm', source: 'kitty_agent' })
      break

    case 'close_all_panels':
      eventBus.emit('panel:close_all_requested', { source: 'kitty_agent' })
      break

    case 'auto_complete': {
      const topicRaw = params.topic
      const topic =
        typeof topicRaw === 'string' && topicRaw.trim() !== '' ? topicRaw.trim() : undefined
      eventBus.emit('diagram:auto_complete_requested', {
        source: 'kitty_agent',
        topic,
        ...(params.is_learning_sheet === true ? { isLearningSheet: true } : {}),
      })
      break
    }

    case 'set_content_level': {
      const levelRaw = params.level
      if (isAiContentLevelId(levelRaw)) {
        void useAiContentLevelStore().setLevel(levelRaw)
      }
      break
    }

    case 'set_branch_numbering': {
      const store = useDiagramStore()
      if (store.type && store.type !== 'mindmap' && store.type !== 'mind_map') {
        break
      }
      if (params.enabled === false) {
        store.setMindMapBranchNumbering(false)
        break
      }
      if (isMindMapNumberingGlyphStyle(params.prefix)) {
        store.setMindMapBranchNumberingPrefix(params.prefix)
        break
      }
      store.setMindMapBranchNumbering(true)
      break
    }

    case 'auto_complete_branch': {
      const nodeId =
        typeof params.node_id === 'string' && params.node_id.trim() !== ''
          ? params.node_id.trim()
          : undefined
      const nodeLabelRaw = params.node_label ?? params.target ?? params.text
      const nodeLabel =
        typeof nodeLabelRaw === 'string' && nodeLabelRaw.trim() !== ''
          ? nodeLabelRaw.trim()
          : undefined
      eventBus.emit('diagram:auto_complete_branch_requested', {
        source: 'kitty_agent',
        nodeId,
        nodeLabel,
        quietChat: params.quiet_chat === true,
      })
      break
    }

    case 'start_inline_recommendations':
      void executeWorkbuddyCanvasCommand('start_inline_recommendations', params)
      break

    case 'workbuddy_canvas_command': {
      const command = typeof params.command === 'string' ? params.command : ''
      const commandId = typeof params.command_id === 'string' ? params.command_id : ''
      const sendAck = (result: {
        ok: boolean
        error?: string
        message?: string
        result?: Record<string, unknown>
        snapshot?: Record<string, unknown>
      }): void => {
        if (!commandId) return
        const sender = useKittySessionStore().getMutationAckSender()
        sender?.({
          type: 'canvas_command_ack',
          command_id: commandId,
          ok: result.ok,
          verified: result.ok,
          error: result.error,
          message: result.message,
          result: result.result,
          snapshot: result.snapshot,
        })
      }
      const prior = commandId ? recallWorkbuddyCommandAck(commandId) : null
      if (prior) {
        sendAck(prior)
        break
      }
      if (commandId && !claimWorkbuddyCommand(commandId)) {
        const raced = recallWorkbuddyCommandAck(commandId)
        if (raced) sendAck(raced)
        break
      }
      void executeWorkbuddyCanvasCommand(command, params)
        .then((result) => {
          if (commandId) rememberWorkbuddyCommandAck(commandId, result)
          sendAck(result)
        })
        .catch(() => {
          let snapshot: Record<string, unknown> | undefined
          try {
            snapshot = workbuddyLiveSnapshot()
          } catch {
            snapshot = undefined
          }
          const failed = { ok: false, error: 'command_failed', snapshot }
          if (commandId) rememberWorkbuddyCommandAck(commandId, failed)
          sendAck(failed)
        })
      break
    }

    case 'add_node_with_recommendations':
      eventBus.emit('kitty:add_node_with_recommendations_requested', {
        text: typeof params.text === 'string' ? params.text : undefined,
      })
      break

    case 'select_node':
      if (params.node_id || params.node_index !== undefined) {
        eventBus.emit('selection:select_requested', {
          nodeId: params.node_id as string,
          nodeIndex: params.node_index as number,
        })
      }
      break

    case 'explain_node': {
      const nodeId = typeof params.node_id === 'string' ? params.node_id.trim() : ''
      if (!nodeId) {
        break
      }
      applyKittySelectionTarget({ nodeId }, { canvasHighlight: true })
      eventBus.emit('mindmap:explain_node_requested', { nodeId })
      break
    }

    case 'ask_mindmate':
    case 'ask_thinkguide': {
      const messageRaw = params.message ?? params.prompt
      const message = typeof messageRaw === 'string' ? messageRaw.trim() : ''
      if (!message) break
      eventBus.emit('panel:open_requested', { panel: 'mindmate', source: 'kitty_agent' })
      setTimeout(() => {
        eventBus.emit('mindmate:send_message', { message })
      }, 400)
      break
    }
  }
}

export function applyKittyDiagramUpdate(action: string, updates: Record<string, unknown>): void {
  switch (action) {
    case 'update_center':
      eventBus.emit('diagram:update_center', { ...updates, source: 'kitty_agent' })
      break

    case 'update_node':
    case 'update_nodes': {
      const nodeUpdates = Array.isArray(updates) ? updates : [updates]
      eventBus.emit('diagram:update_nodes', { nodes: nodeUpdates, source: 'kitty_agent' })
      break
    }

    case 'add_node':
    case 'add_nodes': {
      const nodesToAdd = Array.isArray(updates) ? updates : [updates]
      eventBus.emit('diagram:add_nodes', { nodes: nodesToAdd, source: 'kitty_agent' })
      break
    }

    case 'delete_node':
    case 'remove_nodes': {
      const nodeIds = Array.isArray(updates) ? updates : [updates]
      eventBus.emit('diagram:remove_nodes', { nodeIds, source: 'kitty_agent' })
      break
    }

    default:
      eventBus.emit('diagram:update_requested', { action, updates, source: 'kitty_agent' })
  }
}
