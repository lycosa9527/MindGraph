/**
 * Local teacher identity so the existing gallery and canvas treat the
 * handout as signed in. Nothing is sent to a server.
 */
import { AUTH_USER_STORAGE_KEY } from '@/stores/auth'

export const TEACHER_LOCAL_USER_ID = 'local-teacher'

export function seedTeacherSession(): void {
  const existing = sessionStorage.getItem(AUTH_USER_STORAGE_KEY)
  if (existing) {
    return
  }
  sessionStorage.setItem(
    AUTH_USER_STORAGE_KEY,
    JSON.stringify({
      id: TEACHER_LOCAL_USER_ID,
      username: '教师',
      role: 'teacher',
      allowsSimplifiedChinese: true,
      uiLanguage: 'zh',
      promptLanguage: 'zh',
    })
  )
}
