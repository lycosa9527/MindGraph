# MindGraph documentation / MindGraph 文档

App version **5.180.298**. Living docs are listed here. Historical behavior stays in [CHANGELOG.md](../CHANGELOG.md).

应用版本 **5.180.298**。本文是现行文档索引。历史行为见 [CHANGELOG.md](../CHANGELOG.md)。

**Language / 语言:** each living doc is English at the path below, with a Chinese mirror under [`zh/`](zh/README.md). Two partner/product docs are authored in Chinese; their English mirrors live under [`en/`](en/).

每篇现行文档在下列路径提供英文，中文镜像在 [`zh/`](zh/README.md)。两篇对接/产品文档以中文撰写，英文镜像在 [`en/`](en/)。

Local drafts that are not shipped live in [`local-drafts/`](local-drafts/) and stay out of Git.

未随仓库发布的本地草稿放在 [`local-drafts/`](local-drafts/)，不进入 Git。

## Start here / 从这里开始

| Doc | 中文 | What it covers / 内容 |
|-----|------|------------------------|
| [README](../README.md) | — | Product overview, install, routes / 产品概览、安装、路由 |
| [API reference](API_REFERENCE.md) | [中文](zh/API_REFERENCE.md) | External HTTP API (`X-API-Key`) / 外部 HTTP API |
| [Diagram type fields](DIAGRAM_TYPE_TABLE.md) | [中文](zh/DIAGRAM_TYPE_TABLE.md) | Spec fields per diagram type / 各图示类型字段 |
| [`.mg` file format](MG_FILE_FORMAT.md) | [中文](zh/MG_FILE_FORMAT.md) | AES-GCM interchange / AES-GCM 交换格式 |
| [AGENTS.md](../AGENTS.md) | — | Agent and CI conventions / Agent 与 CI 约定 |

## Setup / 安装

| Doc | 中文 | What it covers / 内容 |
|-----|------|------------------------|
| [Node / nvm](NODE_NVM_SETUP.md) | [中文](zh/NODE_NVM_SETUP.md) | Frontend Node 26 / 前端 Node 26 |
| [Vue](VUE_SETUP.md) | [中文](zh/VUE_SETUP.md) | Frontend dev server and proxy / 前端开发服务器与代理 |
| [PostgreSQL](POSTGRES_SETUP.md) | [中文](zh/POSTGRES_SETUP.md) | Database / 数据库 |
| [Redis](REDIS_SETUP.md) | [中文](zh/REDIS_SETUP.md) | Cache, sessions, collab / 缓存、会话、协作 |
| [Personal knowledge](PERSONAL_KNOWLEDGE.md) | [中文](zh/PERSONAL_KNOWLEDGE.md) | OSS markdown + VibeFlow / OSS 文稿与 VibeFlow |
| [Qdrant (retired)](QDRANT_SETUP.md) | [中文](zh/QDRANT_SETUP.md) | Points to personal knowledge / 指向个人知识库 |
| [Celery](CELERY_SETUP.md) | [中文](zh/CELERY_SETUP.md) | Background workers / 后台任务 |
| [Fail2ban + AbuseIPDB](FAIL2BAN_SETUP.md) | [中文](zh/FAIL2BAN_SETUP.md) | Host ban reporting / 主机封禁上报 |
| [ip2region patch](IP2REGION_PATCH_GUIDE.md) | [中文](zh/IP2REGION_PATCH_GUIDE.md) | Geo lookup patch / 地理库补丁 |
| [Alembic](../alembic/README.md) | — | Schema migrations and RLS roles / 迁移与 RLS 角色 |
| [Advanced env](ops/env-advanced.md) | [中文](zh/ops/env-advanced.md) | Optional tuning knobs / 可选调优项 |

Database notes / 数据库说明: [RLS rollout](db-rls-rollout.md) ([中文](zh/db-rls-rollout.md)), [RLS admin scope](db-rls-admin-scope.md) ([中文](zh/db-rls-admin-scope.md)), [RLS pre-coding checklist](db-rls-pre-coding-checklist.md) ([中文](zh/db-rls-pre-coding-checklist.md)), [tuning](db-tuning.md) ([中文](zh/db-tuning.md)), [connection capacity](connection_capacity_analysis.md) ([中文](zh/connection_capacity_analysis.md)).

## Architecture / 架构

Canvas workshop fan-out: [ARCHITECTURE.md](ARCHITECTURE.md) ([中文](zh/ARCHITECTURE.md)). Day-to-day steps: [online collab runbook](operations/online-collab-runbook.md) ([中文](zh/operations/online-collab-runbook.md)).

| Doc | 中文 | What it covers / 内容 |
|-----|------|------------------------|
| [Production security deploy](architecture/production_security_deploy.md) | [中文](zh/architecture/production_security_deploy.md) | Env, proxy, paired rollout / 环境、代理、成对发布 |
| [OAuth QR login](architecture/oauth_qr_login.md) | [中文](zh/architecture/oauth_qr_login.md) | WeChat and DingTalk / 微信与钉钉 |
| [School public hosts](architecture/school_public_hosts.md) | [中文](zh/architecture/school_public_hosts.md) | `school.mindspringedu.com` from 组织管理 |
| [Diagram share links](architecture/diagram_share_links.md) | [中文](zh/architecture/diagram_share_links.md) | Canvas 文件 → 分享 `/l/{token}` |
| [Interactive pages](architecture/ai_course_resources.md) | [中文](zh/architecture/ai_course_resources.md) | 我的成果库 互动网页, `/c/{token}` |
| [Course study tabs](architecture/course_study_tabs.md) | [中文](zh/architecture/course_study_tabs.md) | Shared lessons, CDN, COS catalog / 共享课程 |
| [Alipay operations](architecture/alipay_operations.md) | [中文](zh/architecture/alipay_operations.md) | Checkout rollout and reconciliation / 支付上线与对账 |
| [School SSO portal](architecture/school_sso_portal.md) | [中文](zh/architecture/school_sso_portal.md) | 校外登录 adapters for Bayi and 雁南小学 |
| [School SSO partner template](architecture/school_sso_partner_template.md) | [English](en/architecture/school_sso_partner_template.md) | Copy-paste 对接说明 for the next school |
| [School SSO adapter template](architecture/school_sso_adapter_template.md) | [中文](zh/architecture/school_sso_adapter_template.md) | Configure an OAuth 2.0 school in 组织管理 → SSO设置 |
| [DingTalk account binding](architecture/dingtalk_account_binding.md) | [中文](zh/architecture/dingtalk_account_binding.md) | MindBot pair codes / MindBot 配对码 |
| [MindBot tool ingress](architecture/mindbot_tool_ingress.md) | [中文](zh/architecture/mindbot_tool_ingress.md) | Pre-Dify tools / Dify 前工具 |
| [Identity unification](architecture/identity_unification.md) | [中文](zh/architecture/identity_unification.md) | MindGraph, Dify, DingTalk |
| [Dify generate_dingtalk identity](ops/dify_generate_dingtalk_header.md) | [中文](zh/ops/dify_generate_dingtalk_header.md) | Library save without cookies / 无 Cookie 入库 |
| [Dify 智绘 tool](ops/dify_generate_text_to_image.md) | [中文](zh/ops/dify_generate_text_to_image.md) | `/api/generate-text-to-image` |
| [MindMate seminar](architecture/mindmate_seminar.md) | [中文](zh/architecture/mindmate_seminar.md) | Shared AI chatroom / 共享研讨室 |
| [MindMate Dify persona inputs](architecture/mindmate_dify_persona_inputs.md) | [中文](zh/architecture/mindmate_dify_persona_inputs.md) | Persona fields sent to Dify / 发给 Dify 的人设字段 |
| [Thinking coins](architecture/thinking_coins.md) | [中文](zh/architecture/thinking_coins.md) | Trial wallet / 试用钱包 |
| [Learning space](architecture/learning_space.md) | [English](en/architecture/learning_space.md) | Classroom homework / 班级作业 |
| [Training follow](architecture/training_follow.md) | [中文](zh/architecture/training_follow.md) | `FEATURE_TRAINING` |
| [Tencent VOD](architecture/tencent_vod.md) | [中文](zh/architecture/tencent_vod.md) | Admin video library / 管理端视频库 |
| [Slide remote](architecture/slide_remote.md) | [中文](zh/architecture/slide_remote.md) | Watch clicker / 手表翻页 |
| [Word add-in embed auth](architecture/word_addin_embed_auth.md) | [中文](zh/architecture/word_addin_embed_auth.md) | Login-free embed / 免登录嵌入 |
| [WorkBuddy connector](architecture/workbuddy_connector.md) | [中文](zh/architecture/workbuddy_connector.md) | Skill + MCP live canvas / 技能与 MCP 画布 |
| [Diagram edit tool](architecture/diagram_edit_tool.md) | [中文](zh/architecture/diagram_edit_tool.md) | Verified canvas edits / 可验证画布编辑 |
| [Mind map node identity](architecture/mindmap_node_identity.md) | [中文](zh/architecture/mindmap_node_identity.md) | UUID node ids / UUID 节点 id |
| [Thinking map node identity](architecture/thinking_map_node_identity.md) | [中文](zh/architecture/thinking_map_node_identity.md) | Same contract for Thinking Maps / 思维图同一约定 |
| [Mind map v2 separation](architecture/mindmap_v2_separation.md) | [中文](zh/architecture/mindmap_v2_separation.md) | Classic vs new canvas modules / 经典与新画布模块 |
| [Diagram chrome legacy spec](architecture/diagram_chrome_legacy_spec.md) | [中文](zh/architecture/diagram_chrome_legacy_spec.md) | Previous Material look / 旧 Material 外观 |
| [Kitty agent gaps](architecture/kitty_agent_gaps.md) | [中文](zh/architecture/kitty_agent_gaps.md) | Typed loop (shipped) / 已交付的 typed loop |

## Operations / 运维

| Doc | 中文 | What it covers / 内容 |
|-----|------|------------------------|
| [MCP HTTP](operations/mcp_http.md) | [中文](zh/operations/mcp_http.md) | `/api/mcp` |
| [Online collab runbook](operations/online-collab-runbook.md) | [中文](zh/operations/online-collab-runbook.md) | Day-to-day collab ops / 协作日常运维 |
| [Uvicorn resource_tracker](operations/UVICORN_RESOURCE_TRACKER.md) | [中文](zh/operations/UVICORN_RESOURCE_TRACKER.md) | SIGHUP / worker reload warning |
| [PostgreSQL orphan recovery](operations/POSTGRES_ORPHAN_CLUSTER_RECOVERY.md) | [中文](zh/operations/POSTGRES_ORPHAN_CLUSTER_RECOVERY.md) | Recover an existing data directory / 恢复已有数据目录 |

## Package READMEs / 子项目说明

| Package | Doc |
|---------|-----|
| Kitty | [services/kitty/README.md](../services/kitty/README.md) |
| Agent hub | [services/agent_hub/README.md](../services/agent_hub/README.md) |
| Showcase | [services/showcase/README.md](../services/showcase/README.md) |
| MindBot Dify audit | [services/mindbot/docs/DIFY_API_AUDIT.md](../services/mindbot/docs/DIFY_API_AUDIT.md) |
| File reader | [clients/file-reader/README.md](../clients/file-reader/README.md) |
| Chrome extension | [chrome-extension/README.md](../chrome-extension/README.md) |
| Word add-in | [word-addin/README.md](../word-addin/README.md) |
| ESP32 | [esp32/README.md](../esp32/README.md) |
| OpenClaw skill | [openclaw/skills/mindgraph/README.md](../openclaw/skills/mindgraph/README.md) |
| Tests | [tests/README.md](../tests/README.md) |
