<script setup lang="ts">
/**
 * Full-app SSO lock: live UI stays visible under a transparent grey wash.
 */
import { onMounted, onUnmounted, ref } from 'vue'

import I18nText from '@/components/common/I18nText.vue'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const root = ref<HTMLElement | null>(null)

function blockEvent(event: Event): void {
  event.preventDefault()
  event.stopPropagation()
}

function onKeydown(event: KeyboardEvent): void {
  const target = event.target
  if (target instanceof HTMLElement && target.closest('[data-sso-lock-allow]')) {
    return
  }
  event.preventDefault()
  event.stopPropagation()
}

onMounted(() => {
  root.value?.focus()
  window.addEventListener('keydown', onKeydown, true)
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKeydown, true)
})

async function signOut(): Promise<void> {
  await authStore.logout()
}
</script>

<template>
  <div
    ref="root"
    class="sso-lock"
    tabindex="-1"
    role="alertdialog"
    aria-modal="true"
    @click="blockEvent"
    @mousedown="blockEvent"
    @pointerdown="blockEvent"
    @wheel="blockEvent"
    @touchmove="blockEvent"
    @contextmenu="blockEvent"
    @selectstart="blockEvent"
  >
    <div
      class="sso-lock__toast-wrap"
      data-sso-lock-allow
      @click.stop
      @mousedown.stop
      @pointerdown.stop
    >
      <div
        class="sso-lock__toast-ring"
        aria-hidden="true"
      />
      <div
        class="sso-lock__toast"
        role="status"
      >
        <svg
          class="sso-lock__icon"
          viewBox="0 0 20 20"
          width="20"
          height="20"
          aria-hidden="true"
          focusable="false"
        >
          <circle
            cx="10"
            cy="10"
            r="9"
            fill="none"
            stroke="currentColor"
            stroke-width="1.6"
          />
          <path
            d="M10 9v5"
            fill="none"
            stroke="currentColor"
            stroke-width="1.6"
            stroke-linecap="round"
          />
          <circle
            cx="10"
            cy="6.2"
            r="1"
            fill="currentColor"
          />
        </svg>
        <div class="sso-lock__body">
          <p class="sso-lock__text">
            <I18nText k="app.schoolSsoLocked.toast" />
          </p>
          <button
            type="button"
            class="sso-lock__signout"
            data-sso-lock-allow
            @click.stop="signOut"
          >
            <I18nText k="app.schoolSsoLocked.signOut" />
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.sso-lock {
  position: fixed;
  inset: 0;
  z-index: 12100;
  background: rgba(245, 245, 244, 0.5);
  outline: none;
}

.sso-lock__toast-wrap {
  position: fixed;
  top: 16px;
  right: 16px;
  z-index: 12101;
  animation: sso-lock-jump 1.4s ease-in-out infinite;
}

.sso-lock__toast-ring {
  position: absolute;
  inset: -4px;
  border-radius: 12px;
  padding: 3px;
  pointer-events: none;
  background: conic-gradient(
    from var(--sso-lock-ring-angle) at 50% 50%,
    #3f3f46 0deg,
    #3f3f46 200deg,
    #60a5fa 255deg,
    #eff6ff 300deg,
    #3f3f46 360deg
  );
  mask:
    linear-gradient(#fff 0 0) content-box,
    linear-gradient(#fff 0 0);
  -webkit-mask:
    linear-gradient(#fff 0 0) content-box,
    linear-gradient(#fff 0 0);
  mask-composite: exclude;
  -webkit-mask-composite: xor;
  animation: sso-lock-ring-travel 2.2s linear infinite;
}

.sso-lock__toast {
  position: relative;
  display: flex;
  align-items: flex-start;
  gap: 12px;
  width: max-content;
  max-width: min(380px, calc(100vw - 32px));
  padding: 16px 18px;
  border: 1px solid #3a3a3c;
  border-radius: 8px;
  background: #1c1c1e;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.4);
  color: #f5f5f7;
}

.sso-lock__icon {
  flex-shrink: 0;
  margin-top: 1px;
  color: #60a5fa;
}

.sso-lock__body {
  display: flex;
  flex: 1;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-width: 0;
}

.sso-lock__text {
  margin: 0;
  font-size: 14px;
  font-weight: 500;
  line-height: 1.4;
  color: #e5e5e7;
}

.sso-lock__signout {
  flex-shrink: 0;
  padding: 5px 10px;
  border: 0;
  border-radius: 6px;
  background: #f5f5f7;
  color: #1c1c1e;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.2;
  cursor: pointer;
}

.sso-lock__signout:hover {
  background: #fff;
}

@keyframes sso-lock-jump {
  0%,
  100% {
    transform: translateY(0);
  }
  35% {
    transform: translateY(-10px);
  }
  55% {
    transform: translateY(-10px);
  }
  70% {
    transform: translateY(0);
  }
}

@keyframes sso-lock-ring-travel {
  to {
    --sso-lock-ring-angle: 360deg;
  }
}

@media (prefers-reduced-motion: reduce) {
  .sso-lock__toast-wrap,
  .sso-lock__toast-ring {
    animation: none;
  }
}
</style>

<style>
@property --sso-lock-ring-angle {
  syntax: '<angle>';
  inherits: false;
  initial-value: 0deg;
}
</style>
