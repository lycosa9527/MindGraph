/**
 * Current account shown in the 我的成果库 list owner column.
 */
import { computed } from 'vue'

import { useAuthStore } from '@/stores'
import { resolveUserAvatarDisplay } from '@/utils/userAvatarEmoji'

export function useMyLibraryOwner() {
  const authStore = useAuthStore()
  const ownerName = computed(() => authStore.user?.username?.trim() || '')
  const ownerAvatar = computed(() => resolveUserAvatarDisplay(authStore.user?.avatar))
  return { ownerName, ownerAvatar }
}
