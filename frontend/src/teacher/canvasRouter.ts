/**
 * Canvas-only hash routes. WorkBuddy pages open straight onto the diagram.
 */
import { type RouteRecordRaw, createRouter, createWebHashHistory } from 'vue-router'

import { readTeacherBootPage } from './bootPage'

const routes: RouteRecordRaw[] = [
  { path: '/', redirect: '/canvas' },
  {
    path: '/canvas',
    name: 'TeacherCanvasOnly',
    component: () => import('@/pages/CanvasPage.vue'),
    meta: { layout: 'canvas' },
  },
]

export const teacherCanvasRouter = createRouter({
  history: createWebHashHistory(),
  routes,
})

teacherCanvasRouter.beforeEach((to) => {
  const boot = readTeacherBootPage()
  const diagramId = boot?.diagramId
  if (to.path === '/canvas' && (!diagramId || to.query.diagramId === diagramId)) {
    return true
  }
  return diagramId ? { path: '/canvas', query: { diagramId } } : { path: '/canvas' }
})

export default teacherCanvasRouter
