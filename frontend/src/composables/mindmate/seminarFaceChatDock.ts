/**
 * Live face-chat recorder parked in the app sidebar.
 * Minimizing the modal sets this; expanding or ending the session clears it.
 */
import { ref } from 'vue'

export const seminarFaceChatDocked = ref(false)

export function setSeminarFaceChatDocked(docked: boolean): void {
  seminarFaceChatDocked.value = docked
}
