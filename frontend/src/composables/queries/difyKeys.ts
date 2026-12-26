/**
 * Dify Query Keys Factory
 *
 * Centralized query keys for Vue Query cache management.
 * Ensures consistent cache key structure across all Dify-related queries.
 */
export const difyKeys = {
  all: ['dify'] as const,
  appParams: () => [...difyKeys.all, 'appParams'] as const,
  conversations: () => [...difyKeys.all, 'conversations'] as const,
  pinned: () => [...difyKeys.all, 'pinned'] as const,
  libraryConversations: () => [...difyKeys.all, 'libraryConversations'] as const,
  mindmateFolders: () => [...difyKeys.all, 'mindmateFolders'] as const,
  messages: (convId: string, difyUser?: string, server?: number, mindbotConfigId?: number) =>
    [
      ...difyKeys.all,
      'messages',
      convId,
      difyUser || '',
      server ?? '',
      mindbotConfigId ?? '',
    ] as const,
}
