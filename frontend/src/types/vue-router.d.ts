import 'vue-router'

declare module 'vue-router' {
  interface RouteMeta {
    /** vue-i18n key for `document.title` (see `meta.pageTitle.*`). */
    titleKey?: string
    /** Keep the parent view mounted while switching its child routes. */
    viewKey?: string
    /** Auth layout: hide brand + language toggle; use browser-detected locale on the page. */
    authLayoutMinimal?: boolean
    /** Visiting instructor console (`/training`). */
    requiresTrainingLead?: boolean
    /** Course builder. Experts and superadmins only. */
    requiresCourseAuthor?: boolean
  }
}
