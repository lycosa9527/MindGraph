/**
 * Share 我的成果库 thumbnail/list mode from the page shell to cards and panes.
 */
import { type ComputedRef, type InjectionKey, type Ref, computed, inject, provide, ref } from 'vue'

import {
  type MyLibraryViewMode,
  readMyLibraryViewMode,
  writeMyLibraryViewMode,
} from '@/utils/myLibraryViewMode'

const myLibraryViewModeKey: InjectionKey<Ref<MyLibraryViewMode>> = Symbol('myLibraryViewMode')

export function provideMyLibraryViewMode(): {
  viewMode: Ref<MyLibraryViewMode>
  setViewMode: (mode: MyLibraryViewMode) => void
} {
  const viewMode = ref<MyLibraryViewMode>(readMyLibraryViewMode())
  provide(myLibraryViewModeKey, viewMode)

  function setViewMode(mode: MyLibraryViewMode): void {
    viewMode.value = mode
    writeMyLibraryViewMode(mode)
  }

  return { viewMode, setViewMode }
}

export function useMyLibraryListView(): ComputedRef<boolean> {
  const viewMode = inject(myLibraryViewModeKey, null)
  return computed(() => viewMode?.value === 'list')
}
