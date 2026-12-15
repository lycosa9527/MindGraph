import { beforeEach, describe, expect, it } from 'vitest'

import { i18n, invalidateLocaleMessages, loadLocaleMessages, setI18nLocale } from '@/i18n'
import { translateForUiLocale } from '@/i18n/translateForUiLocale'

describe('translateForUiLocale account chrome', () => {
  beforeEach(() => {
    setI18nLocale('en')
    invalidateLocaleMessages('zh')
  })

  it('returns Chinese account labels when the UI language is zh', async () => {
    await loadLocaleMessages('zh')
    setI18nLocale('zh')

    expect(translateForUiLocale('mobile.uiLanguage', 'zh')).toBe('界面语言')
    expect(translateForUiLocale('auth.accountIdEmail', 'zh')).toBe('邮箱账号')
    expect(translateForUiLocale('auth.clientShell', 'zh')).toBe('界面版本')
    expect(translateForUiLocale('auth.clientShellMobile', 'zh')).toBe('移动版')
    expect(translateForUiLocale('sidebar.changePassword', 'zh')).toBe('修改密码')
    expect(translateForUiLocale('sidebar.changeAvatar', 'zh')).toBe('修改头像')
    expect(translateForUiLocale('sidebar.logout', 'zh')).toBe('退出登录')
    expect(translateForUiLocale('sidebar.roleStudent', 'zh')).toBe('学生')
    expect(translateForUiLocale('settings.language.prompt', 'zh')).toBe('大模型输出语言')
  })

  it('still resolves Chinese after invalidating and reloading zh', async () => {
    await loadLocaleMessages('zh')
    setI18nLocale('zh')
    invalidateLocaleMessages('zh')
    await loadLocaleMessages('zh')
    setI18nLocale('zh')

    expect(translateForUiLocale('mobile.uiLanguage', 'zh')).toBe('界面语言')
    expect(String(i18n.global.t('sidebar.account'))).toBe('账号设置')
  })
})
