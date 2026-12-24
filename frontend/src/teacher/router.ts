/**
 * Hash routes so a double-clicked HTML file can open the gallery and canvas.
 * Paths match the signed-in app (`/mindgraph`, `/canvas`).
 */
import { type RouteRecordRaw, createRouter, createWebHashHistory } from 'vue-router'

import { readTeacherBootPage } from './bootPage'

const routes: RouteRecordRaw[] = [
  { path: '/', redirect: '/mindgraph' },
  {
    path: '/mindgraph',
    name: 'TeacherGallery',
    component: () => import('@/pages/MindGraphPage.vue'),
    meta: { layout: 'main' },
  },
  {
    path: '/canvas',
    name: 'TeacherCanvas',
    component: () => import('@/pages/CanvasPage.vue'),
    meta: { layout: 'canvas' },
  },
]

export const teacherRouter = createRouter({
  history: createWebHashHistory(),
  routes,
})

teacherRouter.beforeEach((to) => {
  const boot = readTeacherBootPage()
  if (!boot?.canvasOnly) {
    return true
  }
  if (to.path === '/canvas') {
    if (to.query.diagramId === boot.diagramId) {
      return true
    }
    return { path: '/canvas', query: { ...to.query, diagramId: boot.diagramId } }
  }
  return { path: '/canvas', query: { diagramId: boot.diagramId } }
})

export default teacherRouter
