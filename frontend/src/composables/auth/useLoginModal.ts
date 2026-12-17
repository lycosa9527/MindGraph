/**
 * State and handlers for LoginModal (password login, register, OTP sign-in, forgot password).
 *
 * OTP channels: SMS (Tencent SMS) sends an SMS code; email (Tencent SES) sends an email
 * verification code. User-facing copy uses “SMS code” vs “email verification code”; avoid
 * exposing provider acronyms (SES/SMS vendor) in UI strings.
 */
import { computed, onBeforeUnmount, ref, toRef, watch } from 'vue'

import { useRegisterRegionDetection } from '@/composables/auth/useRegisterRegionDetection'
import { useTsecCaptcha } from '@/composables/auth/useTsecCaptcha'
import { useFeatureFlags } from '@/composables/core/useFeatureFlags'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { translateForUiLocale } from '@/i18n/translateForUiLocale'
import { useAuthStore } from '@/stores/auth'
import { useFeatureFlagsStore } from '@/stores/featureFlags'
import { useUIStore } from '@/stores/ui'
import { parseApiErrorDetail } from '@/utils/apiClient'
import { isBrowserLanguageSimplifiedChinese } from '@/utils/clientRegion'
import { normalizeInvitationCodeInput } from '@/utils/invitationCode'
import {
  clearSavedLoginCredentials,
  loadSavedLoginIdentifier,
  saveLoginIdentifier,
} from '@/utils/savedLoginCredentials'
import { SCHOOL_EXPIRED_CODE, emitSchoolExpiredFromPayload } from '@/utils/schoolExpiredLockout'
import { takeStudentRelogin } from '@/utils/studentRelogin'
import { storedReferrerUserId } from '@/utils/thinkingCoinReferrer'

export type LoginModalViewState = 'login' | 'register' | 'sms-login' | 'forgot-password'

/** Long enough to read “already registered / use Forgot password”. */
export const AUTH_HINT_TOAST_MS = 8000

type LoginModalEmit = {
  (e: 'update:visible', value: boolean): void
  (e: 'success'): void
  (e: 'contact'): void
}

export function useLoginModal(
  props: { visible: boolean; lightBackdrop?: boolean; authPage?: boolean; persistent?: boolean },
  emit: LoginModalEmit
) {
  const authStore = useAuthStore()
  const uiStore = useUIStore()
  const featureFlagsStore = useFeatureFlagsStore()
  const { featureStudentLearningSpace } = useFeatureFlags()
  /** /auth always shows teacher/student tabs; overlay modals follow the live flag. */
  const showLoginAudienceTabs = computed(
    () => Boolean(props.authPage) || featureStudentLearningSpace.value
  )
  const { t } = useLanguage()
  const notify = useNotifications()
  const { isTsecCaptcha, showLegacyCaptcha, resolveCaptchaProof } = useTsecCaptcha()

  const currentView = ref<LoginModalViewState>('login')
  const activeTab = ref<string>('login')
  /** Teacher (phone/email) vs student (class code) password login. */
  const loginAudience = ref<'teacher' | 'student'>('teacher')

  function createEmptyLoginForm() {
    const savedIdentifier = loadSavedLoginIdentifier()
    return {
      phone: savedIdentifier ?? '',
      password: '',
      captcha: '',
    }
  }

  const studentLoginForm = ref({
    classCode: '',
    name: '',
    password: '',
    captcha: '',
  })
  /** Shown on the student form after the initial password was replaced. */
  const studentReloginNotice = ref(false)

  function applyStudentReloginPrefill(): void {
    const prefill = takeStudentRelogin()
    if (!prefill) return
    studentReloginNotice.value = prefill.passwordSaved
    loginAudience.value = 'student'
    currentView.value = 'login'
    activeTab.value = 'login'
    if (prefill.classCode) studentLoginForm.value.classCode = prefill.classCode
    if (prefill.name) studentLoginForm.value.name = prefill.name
  }

  /** Prefill login identifier from localStorage (记住账号; on by default). */
  const rememberAccount = ref(true)

  function restoreSavedLoginFields() {
    const savedIdentifier = loadSavedLoginIdentifier()
    if (!savedIdentifier) {
      return
    }
    rememberAccount.value = true
    if (currentView.value === 'login') {
      loginForm.value.phone = savedIdentifier
    }
    if (currentView.value === 'sms-login' && !smsLoginForm.value.phone.trim()) {
      smsLoginForm.value.phone = savedIdentifier
    }
    if (currentView.value === 'forgot-password' && !forgotForm.value.phone.trim()) {
      forgotForm.value.phone = savedIdentifier
    }
  }

  function persistLoginIdentifier(identifier: string): void {
    if (rememberAccount.value) {
      saveLoginIdentifier(identifier)
      return
    }
    clearSavedLoginCredentials()
  }

  const loginForm = ref(createEmptyLoginForm())

  const registerForm = ref({
    registrationEmail: '',
    phone: '',
    password: '',
    name: '',
    invitationCode: '',
    emailCode: '',
    outsideMainlandAcknowledged: false,
    captcha: '',
  })

  const smsLoginForm = ref({
    phone: '',
    captcha: '',
    smsCode: '',
  })

  const forgotForm = ref({
    phone: '',
    captcha: '',
    smsCode: '',
    newPassword: '',
    confirmPassword: '',
  })

  const captchaId = ref('')
  const captchaImage = ref('')
  const captchaLoading = ref(false)
  const captchaLoadFailed = ref(false)
  let captchaRefreshGeneration = 0
  let captchaRefreshInFlight: Promise<void> | null = null

  const smsSending = ref(false)
  const smsCountdown = ref(0)
  const smsCountdownTimer = ref<ReturnType<typeof setInterval> | null>(null)
  const smsSent = ref(false)

  const emailSending = ref(false)
  const emailCountdown = ref(0)
  const emailCountdownTimer = ref<ReturnType<typeof setInterval> | null>(null)

  const {
    registerRegion,
    registerRegionLoading,
    isBothRegister: regionOffersBothPaths,
  } = useRegisterRegionDetection(toRef(props, 'visible'), currentView)

  /** False until GET /api/auth/mode returns, so the form does not guess email vs invite. */
  const registerModeReady = computed(() => authStore.modeResolved)

  /** Bayi sign-up is always mobile plus a school invitation code. */
  const bayiInviteRegistration = computed(
    () => registerModeReady.value && authStore.mode === 'bayi'
  )

  const isBothRegister = computed(
    () => registerModeReady.value && !bayiInviteRegistration.value && regionOffersBothPaths.value
  )

  const registerAwaitingRegion = computed(
    () =>
      !registerModeReady.value ||
      (!bayiInviteRegistration.value &&
        (registerRegionLoading.value || registerRegion.value === null))
  )

  /** When region is unknown (GeoIP): user picks email vs phone + invitation. */
  const registerPath = ref<'email' | 'phone'>('email')

  function setRegisterPath(path: 'email' | 'phone') {
    registerPath.value = path
  }

  const showOverseasEmailFlow = computed(
    () =>
      registerModeReady.value &&
      !bayiInviteRegistration.value &&
      (registerRegion.value === 'intl' ||
        (registerRegion.value === 'both' && registerPath.value === 'email'))
  )

  const showMainlandPhoneFlow = computed(
    () =>
      registerModeReady.value &&
      (bayiInviteRegistration.value ||
        registerRegion.value === 'cn' ||
        (registerRegion.value === 'both' && registerPath.value === 'phone'))
  )

  const forgotUsesEmail = computed(() => {
    const id = forgotForm.value.phone.trim()
    return id.includes('@')
  })

  const smsLoginUsesEmail = computed(() => {
    const id = smsLoginForm.value.phone.trim()
    return id.includes('@')
  })

  const isLoading = ref(false)
  const showPassword = ref(false)
  const showConfirmPassword = ref(false)

  const isVisible = computed({
    get: () => props.visible,
    set: (value) => emit('update:visible', value),
  })

  function maskIdentifierForCodeSent(raw: string): string {
    const trimmed = raw.trim()
    if (trimmed.includes('@')) {
      const [localPart, domainPart] = trimmed.split('@')
      if (!domainPart) {
        return '***'
      }
      if (localPart.length <= 2) {
        return `***@${domainPart}`
      }
      return `${localPart[0]}***@${domainPart}`
    }
    return trimmed.replace(/(\d{3})\d{4}(\d{4})/, '$1****$2')
  }

  const registrationEmailHint = computed(() => t('auth.modal.registrationEmailHintAny').trim())

  const registerEmailInvalidMessage = computed(() => t('auth.modal.emailInvalid'))

  /**
   * Overseas email registration. Simplified-Chinese browsers use the longer notice.
   * Other browsers use the shared key so `/auth` can add Simplified Chinese underneath.
   */
  const overseasAcknowledgeKey = computed(() => {
    if (isBrowserLanguageSimplifiedChinese()) {
      const full = translateForUiLocale('auth.modal.acknowledgeOverseasAnyScBrowser', 'zh')
      if (full.trim() !== '') {
        return 'auth.modal.acknowledgeOverseasAnyScBrowser'
      }
    }
    return 'auth.modal.acknowledgeOverseasAny'
  })

  function closeModal() {
    isVisible.value = false
    studentReloginNotice.value = false
    resetAllForms()
    currentView.value = 'login'
    activeTab.value = 'login'

    if (authStore.showSessionExpiredModal) {
      authStore.closeSessionExpiredModal()
      authStore.getAndClearPendingRedirect()
    }
  }

  function resetAllForms() {
    loginForm.value = createEmptyLoginForm()
    registerForm.value = {
      registrationEmail: '',
      phone: '',
      password: '',
      name: '',
      invitationCode: '',
      emailCode: '',
      outsideMainlandAcknowledged: false,
      captcha: '',
    }
    smsLoginForm.value = { phone: '', captcha: '', smsCode: '' }
    forgotForm.value = { phone: '', captcha: '', smsCode: '', newPassword: '', confirmPassword: '' }
    showPassword.value = false
    showConfirmPassword.value = false
    registerPath.value = 'email'
    smsSent.value = false
    smsCountdown.value = 0
    emailCountdown.value = 0
    if (smsCountdownTimer.value) {
      clearInterval(smsCountdownTimer.value)
      smsCountdownTimer.value = null
    }
    if (emailCountdownTimer.value) {
      clearInterval(emailCountdownTimer.value)
      emailCountdownTimer.value = null
    }
  }

  watch(
    () => [registerRegion.value, registerPath.value] as const,
    ([region, path]) => {
      if (bayiInviteRegistration.value) {
        return
      }
      if (region === 'intl' || (region === 'both' && path === 'email')) {
        registerForm.value.phone = ''
      }
      if (region === 'cn' || (region === 'both' && path === 'phone')) {
        registerForm.value.registrationEmail = ''
        registerForm.value.emailCode = ''
        registerForm.value.outsideMainlandAcknowledged = false
      }
    }
  )

  function switchLoginRegisterTab(tab: 'login' | 'register') {
    if (tab === 'register' && !authStore.registrationEnabled) {
      return
    }
    activeTab.value = tab
    currentView.value = tab
    if (tab === 'login') {
      restoreSavedLoginFields()
    } else {
      loginAudience.value = 'teacher'
    }
    void refreshCaptcha({ force: true })
  }

  function switchLoginAudience(audience: 'teacher' | 'student') {
    if (!showLoginAudienceTabs.value && audience === 'student') {
      return
    }
    loginAudience.value = audience
    currentView.value = 'login'
    activeTab.value = 'login'
    void refreshCaptcha({ force: true })
  }

  function showSmsLogin() {
    loginAudience.value = 'teacher'
    currentView.value = 'sms-login'
    void refreshCaptcha({ force: true })
  }

  function showForgotPassword() {
    loginAudience.value = 'teacher'
    currentView.value = 'forgot-password'
    void refreshCaptcha({ force: true })
  }

  function backToLogin() {
    currentView.value = 'login'
    activeTab.value = 'login'
    smsSent.value = false
    smsCountdown.value = 0
    if (smsCountdownTimer.value) {
      clearInterval(smsCountdownTimer.value)
      smsCountdownTimer.value = null
    }
    restoreSavedLoginFields()
    void refreshCaptcha({ force: true })
  }

  async function refreshCaptcha(options?: { retries?: number; force?: boolean }) {
    // Prefer loading a legacy image immediately. Only skip when flags already
    // confirm T-Sec *and* the legacy box is hidden.
    if (featureFlagsStore.flags && isTsecCaptcha.value && !showLegacyCaptcha.value) {
      return
    }
    if (!featureFlagsStore.flags) {
      void featureFlagsStore.fetchFlags()
    }

    if (captchaRefreshInFlight && !options?.force) {
      return captchaRefreshInFlight
    }

    const maxAttempts = Math.max(1, (options?.retries ?? 2) + 1)
    const generation = ++captchaRefreshGeneration
    captchaLoading.value = true
    captchaLoadFailed.value = false
    if (options?.force) {
      captchaImage.value = ''
      captchaId.value = ''
    }

    const run = (async () => {
      try {
        for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
          if (generation !== captchaRefreshGeneration) {
            return
          }
          if (featureFlagsStore.flags && isTsecCaptcha.value && !showLegacyCaptcha.value) {
            return
          }
          const result = await authStore.fetchCaptcha()
          if (generation !== captchaRefreshGeneration) {
            return
          }
          if (result?.captcha_image && result.captcha_id) {
            captchaId.value = result.captcha_id
            captchaImage.value = result.captcha_image
            captchaLoadFailed.value = false
            return
          }
          if (attempt < maxAttempts - 1) {
            await new Promise((resolve) => {
              window.setTimeout(resolve, 350 * (attempt + 1))
            })
          }
        }
        if (generation === captchaRefreshGeneration && !captchaImage.value) {
          captchaLoadFailed.value = true
          notify.errorKey('auth.modal.captchaLoadFailed')
        }
      } finally {
        if (generation === captchaRefreshGeneration) {
          captchaRefreshInFlight = null
          captchaLoading.value = false
        }
      }
    })()

    captchaRefreshInFlight = run
    return run
  }

  watch(
    () => props.visible,
    (newValue) => {
      if (newValue) {
        restoreSavedLoginFields()
        if (!authStore.isAuthenticated && !props.persistent) {
          uiStore.syncGuestLocaleFromBrowser()
        }
        void (async () => {
          void refreshCaptcha({ retries: 3, force: true })
          featureFlagsStore.markStale()
          await featureFlagsStore.fetchFlags()
          if (showLegacyCaptcha.value && !captchaImage.value) {
            await refreshCaptcha({ retries: 3, force: true })
          }
        })()
        document.body.style.overflow = 'hidden'
      } else {
        document.body.style.overflow = ''
      }
    },
    { immediate: true }
  )

  // After flags resolve to legacy, ensure an image exists (covers T-Sec→legacy).
  watch(showLegacyCaptcha, (show) => {
    if (show && props.visible && !captchaImage.value) {
      void refreshCaptcha({ retries: 3, force: true })
    }
  })

  onBeforeUnmount(() => {
    document.body.style.overflow = ''
    if (smsCountdownTimer.value) {
      clearInterval(smsCountdownTimer.value)
      smsCountdownTimer.value = null
    }
    if (emailCountdownTimer.value) {
      clearInterval(emailCountdownTimer.value)
      emailCountdownTimer.value = null
    }
  })

  function retryCaptcha(): void {
    void refreshCaptcha({ force: true, retries: 3 })
  }

  function onCaptchaImageError(): void {
    // Broken data-URL / decode failure: show placeholder, do not auto-loop.
    if (!captchaImage.value) {
      return
    }
    captchaImage.value = ''
    captchaId.value = ''
    captchaLoading.value = false
    captchaLoadFailed.value = true
  }

  async function handleLogin() {
    if (loginAudience.value === 'student' && showLoginAudienceTabs.value) {
      await handleStudentLogin()
      return
    }

    if (!loginForm.value.phone || !loginForm.value.password) {
      notify.warningKey('auth.modal.fillAllFields')
      return
    }

    isLoading.value = true

    try {
      const proof = await resolveCaptchaProof(loginForm.value.captcha, captchaId.value)
      if (!proof) {
        return
      }
      const id = loginForm.value.phone.trim()
      const isEmailLogin = id.includes('@')
      const result = await authStore.login(
        isEmailLogin
          ? {
              email: id,
              password: loginForm.value.password,
              captcha: proof.captcha,
              captcha_id: proof.captcha_id,
            }
          : {
              phone: id,
              password: loginForm.value.password,
              captcha: proof.captcha,
              captcha_id: proof.captcha_id,
            }
      )

      if (result.success) {
        persistLoginIdentifier(id)
        const userName = result.user?.username || ''
        notify.success(
          userName
            ? t('auth.modal.loginWelcome', { name: userName })
            : t('auth.modal.loginSuccessPlain')
        )

        if (authStore.showSessionExpiredModal) {
          emit('success')
        } else {
          setTimeout(() => {
            emit('success')
            closeModal()
          }, 1500)
        }
      } else if (result.code === SCHOOL_EXPIRED_CODE) {
        loginForm.value.captcha = ''
        void refreshCaptcha({ force: true })
      } else {
        notify.error(result.message || t('auth.loginFailed'), AUTH_HINT_TOAST_MS)
        loginForm.value.captcha = ''
        void refreshCaptcha({ force: true })
      }
    } catch (error) {
      console.error('Login error:', error)
      notify.errorKey('auth.modal.networkLoginError')
      loginForm.value.captcha = ''
      void refreshCaptcha({ force: true })
    } finally {
      isLoading.value = false
    }
  }

  async function handleStudentLogin() {
    const classCode = studentLoginForm.value.classCode.trim().toUpperCase()
    const name = studentLoginForm.value.name.trim()
    if (!classCode || !name || !studentLoginForm.value.password) {
      notify.warningKey('auth.modal.fillAllFields')
      return
    }

    isLoading.value = true
    try {
      const proof = await resolveCaptchaProof(studentLoginForm.value.captcha, captchaId.value)
      if (!proof) {
        return
      }
      const result = await authStore.loginStudent({
        class_code: classCode,
        name,
        password: studentLoginForm.value.password,
        captcha: proof.captcha,
        captcha_id: proof.captcha_id,
      })

      if (result.success) {
        const userName = result.user?.username || name
        notify.success(
          userName
            ? t('auth.modal.loginWelcome', { name: userName })
            : t('auth.modal.loginSuccessPlain')
        )
        if (authStore.showSessionExpiredModal) {
          emit('success')
        } else {
          setTimeout(() => {
            emit('success')
            closeModal()
          }, 1500)
        }
      } else {
        notify.error(result.message || t('auth.loginFailed'))
        studentLoginForm.value.captcha = ''
        void refreshCaptcha({ force: true })
      }
    } catch (error) {
      console.error('Student login error:', error)
      notify.errorKey('auth.modal.networkLoginError')
      studentLoginForm.value.captcha = ''
      void refreshCaptcha({ force: true })
    } finally {
      isLoading.value = false
    }
  }

  function startEmailCountdown() {
    emailCountdown.value = 60
    if (emailCountdownTimer.value) {
      clearInterval(emailCountdownTimer.value)
      emailCountdownTimer.value = null
    }
    emailCountdownTimer.value = setInterval(() => {
      emailCountdown.value--
      if (emailCountdown.value <= 0 && emailCountdownTimer.value) {
        clearInterval(emailCountdownTimer.value)
        emailCountdownTimer.value = null
      }
    }, 1000)
  }

  const SIMPLE_EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

  async function sendRegisterEmailCode() {
    const email = registerForm.value.registrationEmail.trim()
    if (!email || !showOverseasEmailFlow.value) {
      notify.warning(registerEmailInvalidMessage.value)
      return
    }
    if (!SIMPLE_EMAIL_RE.test(email)) {
      notify.warning(registerEmailInvalidMessage.value)
      return
    }
    if (emailCountdown.value > 0) {
      return
    }

    emailSending.value = true
    try {
      const proof = await resolveCaptchaProof(registerForm.value.captcha, captchaId.value)
      if (!proof) {
        return
      }
      const response = await fetch('/api/auth/email/send', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email,
          purpose: 'register',
          captcha: proof.captcha,
          captcha_id: proof.captcha_id,
        }),
      })
      const data = await response.json().catch(() => ({}))
      if (response.ok) {
        notify.successKey('auth.modal.emailCodeSent')
        startEmailCountdown()
      } else {
        notify.error(
          typeof data.detail === 'string' ? data.detail : t('auth.modal.emailSendFailed'),
          AUTH_HINT_TOAST_MS
        )
        registerForm.value.captcha = ''
        void refreshCaptcha({ force: true })
      }
    } catch {
      notify.errorKey('auth.modal.networkRegisterError')
      registerForm.value.captcha = ''
      void refreshCaptcha({ force: true })
    } finally {
      emailSending.value = false
    }
  }

  async function handleRegister() {
    if (registerForm.value.password.length < 8) {
      notify.warningKey('auth.modal.passwordMin8')
      return
    }

    if (registerAwaitingRegion.value) {
      notify.warningKey('auth.modal.waitRegionDetection')
      return
    }

    if (showOverseasEmailFlow.value) {
      const email = registerForm.value.registrationEmail.trim()
      if (!email || !registerForm.value.emailCode || registerForm.value.emailCode.length !== 6) {
        notify.warningKey('auth.modal.fillRequired')
        return
      }
      if (!registerForm.value.outsideMainlandAcknowledged) {
        notify.warningKey('auth.modal.acknowledgeOverseasRequired')
        return
      }

      isLoading.value = true
      try {
        const proof = await resolveCaptchaProof(registerForm.value.captcha, captchaId.value)
        if (!proof) {
          return
        }
        const response = await fetch('/api/auth/register-overseas', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'same-origin',
          body: JSON.stringify({
            email,
            password: registerForm.value.password,
            name: registerForm.value.name.trim(),
            email_code: registerForm.value.emailCode,
            captcha: proof.captcha,
            captcha_id: proof.captcha_id,
            outside_mainland_acknowledged: true,
            referrer_user_id: storedReferrerUserId(),
          }),
        })
        const data = await response.json().catch(() => ({}))
        if (response.ok && data.user) {
          authStore.finishBrowserLogin(data.user)
          notify.successKey('auth.modal.registerSuccess')
          emit('success')
        } else if (response.ok) {
          notify.successKey('auth.modal.registerSuccess')
          switchLoginRegisterTab('login')
          loginForm.value.phone = email
          loginForm.value.password = registerForm.value.password
          saveLoginIdentifier(email)
        } else if (emitSchoolExpiredFromPayload(data)) {
          registerForm.value.captcha = ''
          void refreshCaptcha({ force: true })
        } else {
          notify.error(
            parseApiErrorDetail(data, t('auth.modal.registerFailed')),
            AUTH_HINT_TOAST_MS
          )
          registerForm.value.captcha = ''
          void refreshCaptcha({ force: true })
        }
      } catch {
        notify.errorKey('auth.modal.networkRegisterError')
        registerForm.value.captcha = ''
        void refreshCaptcha({ force: true })
      } finally {
        isLoading.value = false
      }
      return
    }

    const phoneDigits = registerForm.value.phone.replace(/\D/g, '')
    const normalizedPhone =
      phoneDigits.length === 13 && phoneDigits.startsWith('86') ? phoneDigits.slice(2) : phoneDigits
    const displayName = registerForm.value.name.trim()
    const invitationCode = normalizeInvitationCodeInput(registerForm.value.invitationCode)
    if (!normalizedPhone || !registerForm.value.password || !displayName || !invitationCode) {
      notify.warningKey('auth.modal.fillRequired')
      return
    }
    if (normalizedPhone.length !== 11 || !normalizedPhone.startsWith('1')) {
      notify.warningKey('auth.modal.phone11Digits')
      return
    }

    isLoading.value = true

    try {
      const proof = await resolveCaptchaProof(registerForm.value.captcha, captchaId.value)
      if (!proof) {
        return
      }
      const response = await fetch('/api/auth/register', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({
          phone: normalizedPhone,
          password: registerForm.value.password,
          name: displayName,
          invitation_code: invitationCode,
          captcha: proof.captcha,
          captcha_id: proof.captcha_id,
          referrer_user_id: storedReferrerUserId(),
        }),
      })

      const data = await response.json()

      if (response.ok && data.user) {
        authStore.finishBrowserLogin(data.user)
        notify.successKey('auth.modal.registerSuccess')
        saveLoginIdentifier(normalizedPhone)
        emit('success')
      } else if (response.ok) {
        notify.successKey('auth.modal.registerSuccess')
        switchLoginRegisterTab('login')
        loginForm.value.phone = normalizedPhone
        loginForm.value.password = registerForm.value.password
        saveLoginIdentifier(normalizedPhone)
      } else if (emitSchoolExpiredFromPayload(data)) {
        registerForm.value.captcha = ''
        void refreshCaptcha({ force: true })
      } else {
        notify.error(parseApiErrorDetail(data, t('auth.modal.registerFailed')), AUTH_HINT_TOAST_MS)
        registerForm.value.captcha = ''
        void refreshCaptcha({ force: true })
      }
    } catch (error) {
      console.error('Register error:', error)
      notify.errorKey('auth.modal.networkRegisterError')
      registerForm.value.captcha = ''
      void refreshCaptcha({ force: true })
    } finally {
      isLoading.value = false
    }
  }

  async function sendSmsCode(type: 'login' | 'reset') {
    const form = type === 'login' ? smsLoginForm.value : forgotForm.value

    if (!form.phone || !form.phone.trim()) {
      notify.warningKey('auth.modal.enterPhoneOrEmail')
      return
    }

    const trimmed = form.phone.trim()
    const useEmail = trimmed.includes('@') && (type === 'reset' || type === 'login')

    if (useEmail) {
      if (!SIMPLE_EMAIL_RE.test(trimmed)) {
        notify.warningKey('auth.modal.emailInvalid')
        return
      }
    } else if (type === 'login' && trimmed.length !== 11) {
      notify.warningKey('auth.modal.phone11Digits')
      return
    } else if (type === 'reset' && trimmed.length !== 11) {
      notify.warningKey('auth.modal.phone11Digits')
      return
    }

    smsSending.value = true

    try {
      const proof = await resolveCaptchaProof(form.captcha, captchaId.value)
      if (!proof) {
        return
      }
      if (useEmail) {
        const purpose = type === 'login' ? 'login' : 'reset_password'
        const response = await fetch('/api/auth/email/send', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            email: trimmed,
            purpose,
            captcha: proof.captcha,
            captcha_id: proof.captcha_id,
          }),
        })
        const data = await response.json().catch(() => ({}))
        if (response.ok) {
          notify.successKey('auth.modal.emailCodeSent')
          smsSent.value = true
          startCountdown()
        } else {
          notify.error(
            typeof data.detail === 'string' ? data.detail : t('auth.modal.emailSendFailed'),
            AUTH_HINT_TOAST_MS
          )
          form.captcha = ''
          void refreshCaptcha({ force: true })
        }
      } else {
        const endpoint = type === 'login' ? '/api/auth/sms/send-login' : '/api/auth/sms/send-reset'
        const response = await fetch(endpoint, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            phone: form.phone,
            captcha: proof.captcha,
            captcha_id: proof.captcha_id,
          }),
        })

        const data = await response.json()

        if (response.ok) {
          notify.successKey('auth.modal.smsSentSuccess')
          smsSent.value = true
          startCountdown()
        } else {
          notify.error(data.detail || t('auth.modal.smsSendFailed'), AUTH_HINT_TOAST_MS)
          form.captcha = ''
          void refreshCaptcha({ force: true })
        }
      }
    } catch (error) {
      console.error('Verification code send error:', error)
      notify.error(
        useEmail ? t('auth.modal.networkEmailCodeError') : t('auth.modal.networkSmsError')
      )
      form.captcha = ''
      void refreshCaptcha({ force: true })
    } finally {
      smsSending.value = false
    }
  }

  function startCountdown() {
    smsCountdown.value = 60
    if (smsCountdownTimer.value) {
      clearInterval(smsCountdownTimer.value)
      smsCountdownTimer.value = null
    }
    smsCountdownTimer.value = setInterval(() => {
      smsCountdown.value--
      if (smsCountdown.value <= 0) {
        if (smsCountdownTimer.value) {
          clearInterval(smsCountdownTimer.value)
          smsCountdownTimer.value = null
        }
      }
    }, 1000)
  }

  async function handleSmsLogin() {
    if (!smsLoginForm.value.smsCode || smsLoginForm.value.smsCode.length !== 6) {
      notify.warning(
        smsLoginUsesEmail.value
          ? t('auth.modal.enter6DigitEmailCode')
          : t('auth.modal.enter6DigitSms')
      )
      return
    }

    const trimmed = smsLoginForm.value.phone.trim()
    const useEmailOtp = trimmed.includes('@')

    isLoading.value = true

    try {
      const response = useEmailOtp
        ? await fetch('/api/auth/email/login', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify({
              email: trimmed,
              email_code: smsLoginForm.value.smsCode,
            }),
          })
        : await fetch('/api/auth/sms/login', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify({
              phone: smsLoginForm.value.phone,
              sms_code: smsLoginForm.value.smsCode,
            }),
          })

      const data = await response.json()

      if (response.ok && data.user) {
        persistLoginIdentifier(trimmed)
        authStore.finishBrowserLogin(data.user)
        const userName = data.user?.name || ''
        notify.success(
          userName
            ? t('auth.modal.loginWelcome', { name: userName })
            : t('auth.modal.loginSuccessPlain')
        )

        if (authStore.showSessionExpiredModal) {
          emit('success')
        } else {
          setTimeout(() => {
            emit('success')
            closeModal()
          }, 1500)
        }
      } else if (emitSchoolExpiredFromPayload(data)) {
        /* Swiss lockout modal is shown from App.vue */
      } else {
        notify.error(
          parseApiErrorDetail(
            data,
            useEmailOtp ? t('auth.modal.emailLoginFailed') : t('auth.modal.smsLoginFailed')
          ),
          AUTH_HINT_TOAST_MS
        )
      }
    } catch (error) {
      console.error('OTP login error:', error)
      notify.error(
        useEmailOtp ? t('auth.modal.networkEmailLoginError') : t('auth.modal.networkSmsLoginError')
      )
    } finally {
      isLoading.value = false
    }
  }

  async function handleResetPassword() {
    if (!forgotForm.value.smsCode || forgotForm.value.smsCode.length !== 6) {
      notify.warning(
        forgotUsesEmail.value
          ? t('auth.modal.enter6DigitEmailCode')
          : t('auth.modal.enter6DigitSms')
      )
      return
    }

    if (!forgotForm.value.newPassword || forgotForm.value.newPassword.length < 8) {
      notify.warningKey('auth.modal.passwordMin8')
      return
    }

    if (forgotForm.value.newPassword !== forgotForm.value.confirmPassword) {
      notify.warningKey('auth.modal.passwordMismatch')
      return
    }

    isLoading.value = true

    try {
      const trimmed = forgotForm.value.phone.trim()
      const useEmail = trimmed.includes('@')

      const response = useEmail
        ? await fetch('/api/auth/reset-password-email', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              email: trimmed,
              email_code: forgotForm.value.smsCode,
              new_password: forgotForm.value.newPassword,
            }),
          })
        : await fetch('/api/auth/reset-password', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              phone: forgotForm.value.phone,
              sms_code: forgotForm.value.smsCode,
              new_password: forgotForm.value.newPassword,
            }),
          })

      const data = await response.json()

      if (response.ok) {
        notify.successKey('auth.modal.resetSuccess')
        saveLoginIdentifier(trimmed)
        backToLogin()
        loginForm.value.phone = trimmed
        loginForm.value.password = forgotForm.value.newPassword
      } else {
        notify.error(data.detail || t('auth.modal.resetFailed'))
      }
    } catch (error) {
      console.error('Reset password error:', error)
      notify.errorKey('auth.modal.networkResetError')
    } finally {
      isLoading.value = false
    }
  }

  function handleBackdropClick() {
    if (props.persistent) {
      return
    }
    closeModal()
  }

  const registrationEnabledUi = computed(() => authStore.registrationEnabled)

  watch(
    () => props.visible,
    (visible) => {
      if (visible) {
        applyStudentReloginPrefill()
        void authStore.detectMode()
      }
    },
    { immediate: true }
  )

  watch(
    () => [authStore.registrationEnabled, props.visible] as const,
    ([allowed, visible]) => {
      if (!visible) {
        return
      }
      if (!allowed && currentView.value === 'register') {
        activeTab.value = 'login'
        currentView.value = 'login'
        void refreshCaptcha({ force: true })
      }
    }
  )

  return {
    authStore,
    t,
    currentView,
    activeTab,
    loginAudience,
    featureStudentLearningSpace,
    showLoginAudienceTabs,
    loginForm,
    studentLoginForm,
    studentReloginNotice,
    registerForm,
    smsLoginForm,
    forgotForm,
    rememberAccount,
    captchaId,
    captchaImage,
    captchaLoading,
    captchaLoadFailed,
    smsSending,
    smsCountdown,
    smsSent,
    emailSending,
    emailCountdown,
    registerPath,
    setRegisterPath,
    isBothRegister,
    showOverseasEmailFlow,
    showMainlandPhoneFlow,
    bayiInviteRegistration,
    registerAwaitingRegion,
    registerRegion,
    registerRegionLoading,
    forgotUsesEmail,
    smsLoginUsesEmail,
    maskIdentifierForCodeSent,
    overseasAcknowledgeKey,
    registrationEmailHint,
    isLoading,
    showPassword,
    showConfirmPassword,
    isVisible,
    closeModal,
    switchLoginRegisterTab,
    switchLoginAudience,
    registrationEnabledUi,
    showSmsLogin,
    showForgotPassword,
    backToLogin,
    refreshCaptcha,
    retryCaptcha,
    onCaptchaImageError,
    showLegacyCaptcha,
    handleLogin,
    handleRegister,
    sendRegisterEmailCode,
    sendSmsCode,
    handleSmsLogin,
    handleResetPassword,
    handleBackdropClick,
  }
}
