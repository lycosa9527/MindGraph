<script setup lang="ts">
/**
 * Gift-card preview for thinking-coin coupons (迈特教研).
 */
import { computed } from 'vue'

import giftBand from '@/assets/thinking-coin-gift/gift-band.jpg'
import giftPlant from '@/assets/thinking-coin-gift/gift-plant.jpg'
import { formatCouponExpiryLabel } from '@/composables/auth/thinkingCoinCouponCards'

const props = withDefaults(
  defineProps<{
    coins: number
    title: string
    serial?: string
    expiresOn?: string
    codeHint?: string
  }>(),
  {
    serial: 'GIFT',
    expiresOn: '',
    codeHint: '',
  }
)

const expiryText = computed(() =>
  props.expiresOn ? formatCouponExpiryLabel(props.expiresOn) : '—'
)

const serialText = computed(() => {
  if (props.codeHint) return props.codeHint
  return `NO.${props.serial || 'GIFT'}`
})
</script>

<template>
  <article
    class="gift-card"
    :style="{
      '--gift-plant': `url(${giftPlant})`,
      '--gift-band': `url(${giftBand})`,
    }"
  >
    <header class="gift-head">
      <div class="gift-brand">
        <span
          class="gift-mark"
          aria-hidden="true"
          >M</span
        >
        <span class="gift-name">迈特教研</span>
      </div>
      <span class="gift-label">礼券</span>
    </header>

    <div class="gift-body">
      <div class="gift-copy">
        <p class="gift-amount">
          <span class="gift-coins">{{ coins }}</span>
          <span class="gift-unit">思维币</span>
        </p>
        <p class="gift-title">
          <strong>{{ title || '自定义礼券' }}</strong>
        </p>
      </div>
    </div>

    <footer class="gift-foot">
      <span>有效期至 {{ expiryText }}</span>
      <span class="gift-serial">
        <i aria-hidden="true" />
        {{ serialText }}
      </span>
    </footer>
  </article>
</template>

<style scoped>
.gift-card {
  --gift-ink: #1c1b18;
  --gift-mute: #7a786f;
  position: relative;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  width: min(100%, 34rem);
  aspect-ratio: 1.68 / 1;
  padding: 1.15rem 1.3rem 1rem;
  border-radius: 0.85rem;
  color: var(--gift-ink);
  background-color: #f6f5f0;
  background-image: var(--gift-plant), var(--gift-band);
  background-size: cover, cover;
  background-position: center right, center;
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.65),
    0 12px 30px rgba(28, 25, 23, 0.1);
}

.gift-card::before {
  content: '';
  position: absolute;
  left: 0;
  right: 0;
  top: 11%;
  height: 0.48rem;
  background: #b5b9a4;
  opacity: 0.95;
  pointer-events: none;
}

.gift-card::after {
  content: '';
  position: absolute;
  inset: 0;
  pointer-events: none;
  background: linear-gradient(
    105deg,
    rgba(246, 245, 240, 0.72) 0%,
    rgba(246, 245, 240, 0.35) 42%,
    transparent 68%
  );
}

.gift-head,
.gift-foot,
.gift-body {
  position: relative;
  z-index: 1;
}

.gift-head,
.gift-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
}

.gift-brand {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
}

.gift-mark {
  display: inline-flex;
  width: 1.4rem;
  height: 1.4rem;
  align-items: center;
  justify-content: center;
  border-radius: 999px;
  background: #2f322a;
  color: #f7f6f1;
  font-size: 0.68rem;
  font-weight: 700;
}

.gift-name {
  color: var(--gift-ink);
  font-size: 0.82rem;
  font-weight: 600;
  letter-spacing: 0.12em;
}

.gift-label,
.gift-serial,
.gift-foot {
  letter-spacing: 0.06em;
  font-size: 0.72rem;
  color: var(--gift-mute);
}

.gift-label {
  letter-spacing: 0.18em;
}

.gift-body {
  display: flex;
  flex: 1 1 auto;
  align-items: flex-end;
  min-height: 0;
  padding: 1.1rem 0 1.85rem;
}

.gift-amount {
  display: flex;
  align-items: baseline;
  gap: 0.45rem;
  margin: 0;
}

.gift-coins {
  font-size: clamp(2.6rem, 8vw, 3.55rem);
  font-weight: 300;
  line-height: 0.95;
  letter-spacing: -0.04em;
}

.gift-unit {
  font-size: 1rem;
  font-weight: 500;
}

.gift-title {
  margin: 0.55rem 0 0;
  font-size: 1rem;
}

.gift-title strong {
  font-weight: 700;
}

.gift-serial {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  color: #5f5f5f;
}

.gift-serial i {
  width: 0.45rem;
  height: 0.45rem;
  border-radius: 999px;
  background: #a3a88f;
}

.gift-foot {
  flex: 0 0 auto;
  margin-top: auto;
  letter-spacing: 0;
}
</style>
