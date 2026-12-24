/**
 * Teacher handout mode. Set once at startup, before Pinia.
 * The signed-in app never calls `enableTeacherOffline`.
 */

let enabled = false

export function enableTeacherOffline(): void {
  enabled = true
}

export function isTeacherOffline(): boolean {
  return enabled
}

export { isTeacherCanvasOnly } from './bootPage'
