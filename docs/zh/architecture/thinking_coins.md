# 思维币（Thinking Coins）

**中文** · [English](../../architecture/thinking_coins.md)

当 `FEATURE_THINKING_COINS=true` 时，面向**试用档组织全体成员**的生产经济系统。

## 资格

- 功能开关：`FEATURE_THINKING_COINS`（默认关闭）
- 用户必须属于某个组织（`organization_id` 与组织匹配）
- 组织有效档位：试用（`SCHOOL_TIER_TRIAL`）
- 与角色无关：试用档上的教师、学校管理员、平台角色以及其他组织成员都符合条件

## 架构

```mermaid
flowchart LR
  action[UserAction] --> hub[event_hub.py]
  hub --> wallet[(PostgreSQL wallet)]
  hub --> footer[API/SSE footer]
  footer --> fe[useThinkingCoinSync]
```

- **等待路径：** LLM 预检、成功后扣款、以及当 HTTP/SSE 响应必须包含余额时的客户端事件入账。
- **异步路径：** 通过 `asyncio.create_task` 写入结构化变更审计日志（从不阻塞调用方）。

## 每日登录币（不结转）

- 每日签到（`daily_checkin`）入账进入**每日桶**（`thinking_coin_wallets.daily_balance`）。
- 未使用的每日登录币在**北京时间午夜过期**（在钱包读取 / 入账 / 扣款时惰性过期）。
- 花费顺序：先每日桶，再持久余额（注册赠送、任务奖励等）。
- 过期的账本原因：`daily_expire`。
- 其他入账来源保持持久，不会隔夜过期。

## 计费规则

费用按实际 token 用量分档。管理端仍只调整这三档公开价格。

| 档位 | 默认费用 | 典型用量 | 请求类型 |
|------|----------|----------|----------|
| 画布 / 轻量 | 4 | 约 1.5k 以下 | autocomplete, ai_brainstorm, canvas_translate, canvas_asr, canvas_live_translate, canvas_vision, kitty_asr, kitty_tts, mindmap_node_image, relationship_labels, inline_recommendations, thinkguide, t2i_generation, knowledge_ocr, knowledge_embed, knowledge_wiki, reply_docx_title, course_voiceover, zhihui_teacher_tts |
| 标准一轮 | 6 | 约 2k–7k | mindmate, kitty_agent_loop, one_sentence_chat, voice_omni, mindmap_node_explain, diagram_optimize, voice_notes_asr, 案例文案, teaching_design_export, 教案分镜, 课堂巡讲稿, clip_lesson_analysis |
| 重度任务 | 15 | 约 7k 以上 | diagram_generation, mind_classroom_wan_batch, zhihui_wan_batch, clip_lesson_asr, knowledge_file_asr |

未列出的请求类型按标准一轮（6）计费，不再回落到导图价格。

多 LLM 批次（`stream_progressive`）按用户一次操作扣款**一次**，内部流使用 `thinking_coin_mode=batch_inner`。

画布翻译批次/流端点每次操作断言一次并结算一次。

WebSocket Omni 在记录了 token 用量时，每个会话扣款一次。

## API 页脚 schema

会变更的端点可以包含：

```json
{
  "thinking_coins": {
    "eligible": true,
    "balance": 142,
    "credited": 10,
    "debited": 0,
    "earn_events": [{"slug": "daily_diagram_export", "amount": 10}],
    "completed_slugs_today": ["daily_checkin"]
  }
}
```

前端：`frontend/src/composables/auth/useThinkingCoinSync.ts` 中的 `applyThinkingCoinMutation()`。

## 延后功能

- **推荐**（`referral_register`）：在邀请归因存在之前不启用。
- **发布案例**（`publish_case`）：显示为即将推出；尚无审核入账路径。
- **custom_cta** 管理任务：在运行时处理器存在之前拒绝。

## 上线

1. 以开关关闭状态部署。
2. 在预发启用；冒烟测试入账/花费流程。
3. 启用生产开关；监控 402 比率和账本错误。
