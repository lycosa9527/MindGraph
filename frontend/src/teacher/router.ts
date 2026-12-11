/**
 * Hash routes so a double-clicked HTML file can open the gallery and canvas.
 * Paths match the signed-in app (`/mindgraph`, `/canvas`).
 */
import { type RouteRecordRaw, createRouter, createWebHashHistory } from 'vue-router'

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

export default teacherRouter
