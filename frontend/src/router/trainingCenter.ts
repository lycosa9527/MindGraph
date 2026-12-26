import type { RouteRecordRaw } from 'vue-router'

interface CenterRoles {
  isTeacher: boolean
  isSchoolAdmin: boolean
  isExpert: boolean
  isSuperAdmin: boolean
}

export function canOpenCenterPage(roles: CenterRoles, access: unknown): boolean {
  if (access === 'admin') return roles.isSuperAdmin
  if (access === 'author') return roles.isSuperAdmin || roles.isExpert
  return (
    access === 'learner' &&
    (roles.isTeacher || roles.isSchoolAdmin || roles.isExpert || roles.isSuperAdmin)
  )
}

const learnerPages = [
  {
    name: 'Certification',
    path: '/certification',
    label: 'sidebar.certificationExam',
    titleKey: 'certification.title',
    component: () => import('@/pages/CertificationPage.vue'),
  },
  {
    name: 'TrainingCenterCourses',
    path: '/certification/courses',
    label: 'sidebar.trainingCenterCourses',
    titleKey: 'meta.pageTitle.trainingCenterCourses',
    component: () => import('@/pages/TrainingCenterCoursesPage.vue'),
  },
  {
    name: 'TrainingCenterCertificate',
    path: '/certification/certificate',
    label: 'sidebar.trainingCenterCertificate',
    titleKey: 'meta.pageTitle.trainingCenterCertificate',
    component: () => import('@/pages/TrainingCenterCertificatePage.vue'),
  },
] as const

const managementPath = '/certification/manage'
const courseManagement = {
  name: 'TrainingCenterManage',
  path: '/certification/courses/manage',
  label: 'sidebar.trainingCenterManage',
  access: 'author',
  component: () => import('@/pages/TrainingCenterManagePage.vue'),
} as const

export const studioViews = ['home', 'courses', 'media', 'reports'] as const
export type StudioView = (typeof studioViews)[number]

export function studioView(query: Record<string, unknown>): StudioView {
  if (query.course) return 'courses'
  return studioViews.find((view) => view === query.view) ?? 'home'
}

/** One persistent switcher; separate child routes keep each editor's leave guard. */
export const managementSections = [
  {
    name: 'CertificationManage',
    path: '',
    label: 'certification.manageTitle',
    access: 'admin',
    component: () => import('@/pages/CertificationLibraryPage.vue'),
  },
  courseManagement,
  {
    name: 'TrainingCenterCertificateManage',
    path: '/certification/certificate/manage',
    label: 'trainingCenter.certificateManage',
    access: 'admin',
    component: () => import('@/pages/TrainingCenterCertificateManagePage.vue'),
  },
] as const

export function centerMenu(roles: CenterRoles, current: unknown) {
  if (!canOpenCenterPage(roles, 'learner')) return []
  const selected = current === 'TrainingCenterLesson' ? 'TrainingCenterCourses' : current
  const items = learnerPages.map(({ name, label, path }) => ({
    name,
    label,
    path,
    active: name === selected,
  }))
  if (roles.isSuperAdmin) {
    const section = managementSections.find(({ name }) => name === selected)
    return [
      ...items,
      {
        name: 'MindSchoolAdmin',
        label: 'sidebar.mindSchoolAdmin',
        path: section ? section.path || managementPath : courseManagement.path,
        active: !!section,
      },
    ]
  }
  if (roles.isExpert) {
    const { name, label, path } = courseManagement
    return [...items, { name, label, path, active: name === selected }]
  }
  return items
}

const centerMeta = { requiresAuth: true, requiresCertification: true, layout: 'main' }

export const trainingCenterRoutes: RouteRecordRaw[] = [
  ...learnerPages.map(({ path, name, component, titleKey }) => ({
    path,
    name,
    component,
    meta: { ...centerMeta, titleKey, centerAccess: 'learner' },
  })),
  {
    path: managementPath,
    component: () => import('@/pages/MindSchoolAdminPage.vue'),
    meta: { ...centerMeta, viewKey: 'MindSchoolAdmin' },
    children: managementSections.map(({ path, name, component, label, access }) => ({
      path,
      name,
      component,
      meta: { titleKey: label, centerAccess: access },
    })),
  },
  {
    path: '/certification/courses/:lessonId',
    name: 'TrainingCenterLesson',
    component: () => import('@/pages/TrainingCenterLessonPage.vue'),
    meta: {
      ...centerMeta,
      viewKey: 'TrainingCenterLesson',
      centerAccess: 'learner',
      titleKey: 'meta.pageTitle.trainingCenterLesson',
    },
  },
  {
    path: '/certification/library',
    name: 'CertificationLibrary',
    redirect: { name: 'CertificationManage' },
  },
]
