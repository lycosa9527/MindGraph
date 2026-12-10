<script setup lang="ts">
/**
 * Redeem a one-time thinking-coin coupon: preview gift card, then confirm.
 */
import { computed, ref, watch } from 'vue'

import { ElDialog } from 'element-plus'
import { Loader2, X } from '@lucide/vue'

import ThinkingCoinGiftCard from '@/components/admin/ThinkingCoinGiftCard.vue'
import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { apiRequest, parseApiErrorDetail } from '@/utils/apiClient'

interface CouponPreview {
  code: string
  coins: number
  note: string | null
  expires_at: string | null
}

const visible = defineModel<boolean>({ required: true })

const emit = defineEmits<{
  credited: [coins: number, balance: number]
}>()

const { t } = useLanguage()

const code = ref('')
const preview = ref<CouponPreview | null>(null)
const lookingUp = ref(false)
const submitting = ref(false)
const errorText = ref('')
const successText = ref('')

const previewExpiresOn = computed(() => {
  const iso = preview.value?.expires_at
  if (!iso) return ''
  return iso.slice(0, 10)
})

const previewTitle = computed(
  () => preview.value?.note?.trim() || t('thinkingCoins.admin.couponCustomTitle')
)

watch(visible, (open) => {
  if (open) {
    resetFlow()
  }
})

function resetFlow(): void {
  code.value = ''
  preview.value = null
  errorText.value = ''
  successText.value = ''
  lookingUp.value = false
  submitting.value = false
}

function close() {
  visible.value = false
}

function backToCode(): void {
  preview.value = null
  successText.value = ''
  errorText.value = ''
}

function mapRedeemError(statusCode: number, detail: string): string {
  if (statusCode === 409) {
    return t('thinkingCoins.coupon.errorUsed')
  }
  if (statusCode === 410) {
    if (detail.toLowerCase().includes('void')) {
      return t('thinkingCoins.coupon.errorVoid')
    }
    return t('thinkingCoins.coupon.errorExpired')
  }
  if (statusCode === 403) {
    return t('thinkingCoins.coupon.errorForbidden')
  }
  return detail || t('thinkingCoins.coupon.errorInvalid')
}

function normalizeInputCode(raw: string): string {
  return raw.replace(/[\s\u200b-\u200d\ufeff\u00a0]/g, '').toUpperCase()
}

async function lookup(): Promise<void> {
  const trimmed = normalizeInputCode(code.value)
  if (!trimmed || lookingUp.value || submitting.value) {
    return
  }
  code.value = trimmed
  lookingUp.value = true
  errorText.value = ''
  successText.value = ''
  preview.value = null
  try {
    const response = await apiRequest('/api/auth/thinking-coins/redeem/preview', {
      method: 'POST',
      body: JSON.stringify({ code: trimmed }),
    })
    const payload = await response.json().catch(() => null)
    if (!response.ok) {
      errorText.value = mapRedeemError(
        response.status,
        parseApiErrorDetail(payload, t('thinkingCoins.coupon.errorInvalid'))
      )
      return
    }
    const data = payload as CouponPreview | null
    if (!data || !Number.isFinite(Number(data.coins))) {
      errorText.value = t('thinkingCoins.coupon.errorInvalid')
      return
    }
    preview.value = {
      code: String(data.code || trimmed).toUpperCase(),
      coins: Number(data.coins),
      note: data.note ?? null,
      expires_at: data.expires_at ?? null,
    }
    code.value = preview.value.code
  } catch {
    errorText.value = t('thinkingCoins.coupon.errorInvalid')
  } finally {
    lookingUp.value = false
  }
}

async function confirmRedeem(): Promise<void> {
  const trimmed = normalizeInputCode(preview.value?.code || code.value)
  if (!trimmed || !preview.value || submitting.value) {
    return
  }
  submitting.value = true
  errorText.value = ''
  successText.value = ''
  try {
    const response = await apiRequest('/api/auth/thinking-coins/redeem', {
      method: 'POST',
      body: JSON.stringify({ code: trimmed }),
    })
    const payload = await response.json().catch(() => null)
    if (!response.ok) {
      errorText.value = mapRedeemError(
        response.status,
        parseApiErrorDetail(payload, t('thinkingCoins.coupon.errorInvalid'))
      )
      preview.value = null
      return
    }
    const coins = Number((payload as { coins?: number } | null)?.coins ?? 0)
    const balance = Number((payload as { balance?: number } | null)?.balance ?? 0)
    successText.value = t('thinkingCoins.coupon.success', { n: coins })
    emit('credited', coins, balance)
    preview.value = null
    code.value = ''
  } catch {
    errorText.value = t('thinkingCoins.coupon.errorInvalid')
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <ElDialog
    v-model="visible"
    :width="preview ? 'min(560px, 94vw)' : 'min(420px, 92vw)'"
    top="12vh"
    append-to-body
    destroy-on-close
    :show-close="false"
    class="tc-coupon-dialog"
    @closed="close"
  >
    <template #header>
      <div class="tc-coupon-head">
        <h2 class="tc-coupon-title">
          <I18nText k="thinkingCoins.coupon.title" />
        </h2>
        <button
          type="button"
          class="tc-coupon-close"
          :aria-label="t('common.close')"
          @click="close"
        >
          <X class="h-4 w-4" />
        </button>
      </div>
    </template>

    <template v-if="!preview">
      <p class="tc-coupon-lead">
        <I18nText k="thinkingCoins.coupon.lead" />
      </p>

      <form
        class="tc-coupon-form"
        @submit.prevent="lookup"
      >
        <input
          v-model="code"
          type="text"
          class="tc-coupon-input"
          autocomplete="off"
          spellcheck="false"
          maxlength="64"
          :placeholder="t('thinkingCoins.coupon.placeholder')"
          :disabled="lookingUp || submitting"
        >
        <button
          type="submit"
          class="tc-coupon-submit"
          :disabled="lookingUp || submitting || !code.trim()"
        >
          <Loader2
            v-if="lookingUp"
            class="mr-1.5 h-4 w-4 animate-spin"
          />
          <I18nText k="thinkingCoins.coupon.lookup" />
        </button>
      </form>
    </template>

    <template v-else>
      <p class="tc-coupon-lead">
        <I18nText k="thinkingCoins.coupon.previewLead" />
      </p>

      <div class="tc-coupon-card-wrap">
        <ThinkingCoinGiftCard
          :coins="preview.coins"
          :title="previewTitle"
          :expires-on="previewExpiresOn"
          :code-hint="preview.code"
        />
      </div>

      <div class="tc-coupon-actions">
        <button
          type="button"
          class="tc-coupon-secondary"
          :disabled="submitting"
          @click="backToCode"
        >
          <I18nText k="thinkingCoins.coupon.back" />
        </button>
        <button
          type="button"
          class="tc-coupon-submit"
          :disabled="submitting"
          @click="confirmRedeem"
        >
          <Loader2
            v-if="submitting"
            class="mr-1.5 h-4 w-4 animate-spin"
          />
          <I18nText k="thinkingCoins.coupon.submit" />
        </button>
      </div>
    </template>

    <p
      v-if="errorText"
      class="tc-coupon-msg tc-coupon-msg--error"
    >
      {{ errorText }}
    </p>
    <p
      v-else-if="successText"
      class="tc-coupon-msg tc-coupon-msg--ok"
    >
      {{ successText }}
    </p>
  </ElDialog>
</template>

<style scoped>
.tc-coupon-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
}

.tc-coupon-title {
  margin: 0;
  font-size: 1.05rem;
  font-weight: 700;
  color: #1c1917;
}

.tc-coupon-close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 2rem;
  height: 2rem;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: #78716c;
  cursor: pointer;
}

.tc-coupon-close:hover {
  background: #f5f5f4;
  color: #1c1917;
}

.tc-coupon-lead {
  margin: 0 0 1rem;
  font-size: 0.875rem;
  line-height: 1.5;
  color: #78716c;
}

.tc-coupon-form {
  display: flex;
  gap: 0.65rem;
}

.tc-coupon-input {
  min-width: 0;
  flex: 1;
  border: 1px solid #e7e5e4;
  border-radius: 0.75rem;
  background: #fff;
  padding: 0.7rem 0.9rem;
  font-size: 0.9rem;
  color: #1c1917;
  outline: none;
}

.tc-coupon-input:focus {
  border-color: #a8a29e;
  box-shadow: 0 0 0 3px rgb(28 25 23 / 0.08);
}

.tc-coupon-submit,
.tc-coupon-secondary {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  border: 0;
  border-radius: 0.75rem;
  padding: 0.7rem 1rem;
  font-size: 0.875rem;
  font-weight: 600;
  cursor: pointer;
}

.tc-coupon-submit {
  background: #1c1917;
  color: #fff;
}

.tc-coupon-submit:disabled {
  cursor: not-allowed;
  background: #d6d3d1;
}

.tc-coupon-secondary {
  background: #f5f5f4;
  color: #44403c;
}

.tc-coupon-secondary:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.tc-coupon-card-wrap {
  display: flex;
  justify-content: center;
  margin-bottom: 1rem;
}

.tc-coupon-actions {
  display: flex;
  justify-content: flex-end;
  gap: 0.65rem;
}

.tc-coupon-msg {
  margin: 0.85rem 0 0;
  font-size: 0.8125rem;
}

.tc-coupon-msg--error {
  color: #b91c1c;
}

.tc-coupon-msg--ok {
  color: #047857;
}
</style>

<style>
.tc-coupon-dialog.el-dialog {
  border-radius: 1rem;
  overflow: hidden;
}

.tc-coupon-dialog .el-dialog__header {
  margin: 0;
  padding: 1.1rem 1.25rem 0.65rem;
}

.tc-coupon-dialog .el-dialog__body {
  padding: 0.35rem 1.25rem 1.35rem;
}
</style>
