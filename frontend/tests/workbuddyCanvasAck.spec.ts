import { beforeEach, describe, expect, it, vi } from 'vitest'

import { executeKittyAgentAction } from '@/composables/kitty/kittyAgentActions'
import {
  rememberWorkbuddyCommandAck,
  resetWorkbuddyCommandAcksForTests,
} from '@/composables/workbuddy/workbuddyCanvasAck'

const executeWorkbuddyCanvasCommand = vi.fn(async () => ({ ok: true, result: { node_id: 'n2' } }))
const sendAck = vi.fn()

vi.mock('@/composables/workbuddy/workbuddyCanvasCommands', () => ({
  executeWorkbuddyCanvasCommand: (...args: unknown[]) => executeWorkbuddyCanvasCommand(...args),
}))

vi.mock('@/stores/kittySession', () => ({
  useKittySessionStore: () => ({
    getMutationAckSender: () => sendAck,
  }),
}))

describe('workbuddy canvas command ack dedup', () => {
  beforeEach(() => {
    resetWorkbuddyCommandAcksForTests()
    executeWorkbuddyCanvasCommand.mockClear()
    sendAck.mockClear()
  })

  it('re-acks a repeated command_id without applying twice', async () => {
    rememberWorkbuddyCommandAck('wb_dup', { ok: true, result: { node_id: 'n2' } })
    executeKittyAgentAction('workbuddy_canvas_command', {
      command: 'add_node',
      command_id: 'wb_dup',
      text: '茶多酚',
    })
    expect(executeWorkbuddyCanvasCommand).not.toHaveBeenCalled()
    expect(sendAck).toHaveBeenCalledWith(
      expect.objectContaining({
        type: 'canvas_command_ack',
        command_id: 'wb_dup',
        ok: true,
      })
    )
  })

  it('does not apply an in-flight command_id twice', async () => {
    let finish: ((value: { ok: boolean; result: { node_id: string } }) => void) | undefined
    executeWorkbuddyCanvasCommand.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finish = resolve
        })
    )
    executeKittyAgentAction('workbuddy_canvas_command', {
      command: 'add_node',
      command_id: 'wb_inflight',
      text: '茶多酚',
    })
    executeKittyAgentAction('workbuddy_canvas_command', {
      command: 'add_node',
      command_id: 'wb_inflight',
      text: '茶多酚',
    })
    expect(executeWorkbuddyCanvasCommand).toHaveBeenCalledTimes(1)
    finish?.({ ok: true, result: { node_id: 'n2' } })
    await Promise.resolve()
    expect(sendAck).toHaveBeenCalledTimes(1)
  })
})
