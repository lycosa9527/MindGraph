/**
 * Live face-chat recorder parked in the app sidebar.
 * Minimizing the modal sets this; expanding or ending the session clears it.
 * `seminarFaceChatSessionOpen` stays true for the whole take, dialog or dock.
 */
import { ref } from 'vue'

export const seminarFaceChatDocked = ref(false)
export const seminarFaceChatSessionOpen = ref(false)
export const seminarFaceChatStarting = ref(false)

export function setSeminarFaceChatDocked(docked: boolean): void {
  seminarFaceChatDocked.value = docked
}

export function setSeminarFaceChatSessionOpen(open: boolean): void {
  seminarFaceChatSessionOpen.value = open
}

export function setSeminarFaceChatStarting(starting: boolean): void {
  seminarFaceChatStarting.value = starting
}
