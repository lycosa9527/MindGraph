/**
 * Ordinary Element Plus name prompt for My library rename dialogs.
 */
import { ElMessageBox } from 'element-plus'

type TranslateFn = (key: string) => string

export async function promptLibraryName(
  t: TranslateFn,
  title: string,
  prompt: string,
  initialValue = '',
  maxLength = 200
): Promise<string | null> {
  try {
    const result = await ElMessageBox.prompt(prompt, title, {
      confirmButtonText: t('common.ok'),
      cancelButtonText: t('common.cancel'),
      inputValue: initialValue,
      inputPlaceholder: prompt,
      inputValidator: (value: string) => {
        const name = value.trim()
        if (!name) {
          return t('sidebar.diagramHistory.nameRequired')
        }
        if (name.length > maxLength) {
          return t('sidebar.diagramHistory.nameRequired')
        }
        return true
      },
    })
    return result.value.trim() || null
  } catch {
    return null
  }
}
