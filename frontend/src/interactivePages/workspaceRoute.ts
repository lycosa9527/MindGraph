/** Desktop and phone paths for AI工作坊, including a saved task id. */
export function teachingWorkspacePath(taskId = '', mobile = false) {
  const root = mobile ? '/m/teaching-workspace' : '/teaching-workspace'
  return taskId ? `${root}/${encodeURIComponent(taskId)}` : root
}

export function isTeachingWorkspacePath(path: string) {
  return (
    path === '/teaching-workspace' ||
    path.startsWith('/teaching-workspace/') ||
    path === '/m/teaching-workspace' ||
    path.startsWith('/m/teaching-workspace/')
  )
}
