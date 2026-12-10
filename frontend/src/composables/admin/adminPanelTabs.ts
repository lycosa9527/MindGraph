/**
 * Shared management panel tab definitions (sidebar + AdminPage).
 */
import type { Component } from 'vue'

import {
  Coin,
  DataAnalysis,
  Document,
  MagicStick,
  Promotion,
  School,
  Setting,
  ShoppingCart,
  User,
  VideoCamera,
} from '@element-plus/icons-vue'

export interface AdminPanelTabConfig {
  name: string
  labelKey: string
  icon: Component
}

export const ADMIN_PANEL_TAB_CONFIG: readonly AdminPanelTabConfig[] = [
  { name: 'data_center', labelKey: 'admin.dataCenter', icon: DataAnalysis },
  { name: 'users', labelKey: 'admin.schoolUsersTitle', icon: User },
  { name: 'organizations', labelKey: 'admin.orgManagement', icon: School },
  { name: 'invites', labelKey: 'admin.inviteUsers', icon: Promotion },
  { name: 'billing', labelKey: 'admin.billing', icon: ShoppingCart },
  { name: 'showcase', labelKey: 'admin.showcase.title', icon: Document },
  { name: 'thinking_coins', labelKey: 'thinkingCoins.admin.hub', icon: Coin },
  { name: 'vod', labelKey: 'admin.vod.title', icon: VideoCamera },
  { name: 'learning_space', labelKey: 'admin.tabs.learningSpace', icon: School },
  { name: 'settings', labelKey: 'admin.systemSettings', icon: Setting },
  { name: 'feature_dev', labelKey: 'admin.featureDevTab', icon: MagicStick },
]
