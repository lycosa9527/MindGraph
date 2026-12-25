# MindGraph 文档

应用版本 **5.180.297**。本文是现行文档的中文索引。英文索引见 [../README.md](../README.md)。历史行为见 [CHANGELOG.md](../../CHANGELOG.md)。

每篇文档的中文镜像与英文原文路径对应：英文在 `docs/`，中文在 `docs/zh/`。两篇以中文撰写的文档仍在原路径，英文镜像在 [`docs/en/`](../en/)。

## 从这里开始

| 文档 | English | 内容 |
|-----|---------|------|
| [产品 README](../../README.md) | [English](../../README.md) | 产品概览、安装、路由 |
| [API 参考](API_REFERENCE.md) | [English](../API_REFERENCE.md) | 外部 HTTP API（`X-API-Key`） |
| [图示类型字段](DIAGRAM_TYPE_TABLE.md) | [English](../DIAGRAM_TYPE_TABLE.md) | 各图示类型字段 |
| [`.mg` 文件格式](MG_FILE_FORMAT.md) | [English](../MG_FILE_FORMAT.md) | AES-GCM 交换格式 |
| [AGENTS.md](../../AGENTS.md) | [English](../../AGENTS.md) | Agent 与 CI 约定 |

## 安装

| 文档 | English | 内容 |
|-----|---------|------|
| [Node / nvm](NODE_NVM_SETUP.md) | [English](../NODE_NVM_SETUP.md) | 前端 Node 26 |
| [Vue](VUE_SETUP.md) | [English](../VUE_SETUP.md) | 前端开发服务器与代理 |
| [PostgreSQL](POSTGRES_SETUP.md) | [English](../POSTGRES_SETUP.md) | 数据库 |
| [Redis](REDIS_SETUP.md) | [English](../REDIS_SETUP.md) | 缓存、会话、协作 |
| [个人知识库](PERSONAL_KNOWLEDGE.md) | [English](../PERSONAL_KNOWLEDGE.md) | OSS 文稿与 VibeFlow |
| [Qdrant（已停用）](QDRANT_SETUP.md) | [English](../QDRANT_SETUP.md) | 指向个人知识库 |
| [Celery](CELERY_SETUP.md) | [English](../CELERY_SETUP.md) | 后台任务 |
| [Fail2ban + AbuseIPDB](FAIL2BAN_SETUP.md) | [English](../FAIL2BAN_SETUP.md) | 主机封禁上报 |
| [ip2region 补丁](IP2REGION_PATCH_GUIDE.md) | [English](../IP2REGION_PATCH_GUIDE.md) | 地理库补丁 |
| [Alembic](../../alembic/README.md) | [English](../../alembic/README.md) | 迁移与 RLS 角色 |
| [高级环境变量](ops/env-advanced.md) | [English](../ops/env-advanced.md) | 可选调优项 |

数据库说明：[RLS 上线](db-rls-rollout.md)、[RLS 管理范围](db-rls-admin-scope.md)、[RLS 编码前检查](db-rls-pre-coding-checklist.md)、[调优](db-tuning.md)、[连接容量](connection_capacity_analysis.md)。

## 架构

画布工作坊扇出：[ARCHITECTURE.md](ARCHITECTURE.md)。日常步骤：[在线协作手册](operations/online-collab-runbook.md)。

| 文档 | English | 内容 |
|-----|---------|------|
| [生产安全发布](architecture/production_security_deploy.md) | [English](../architecture/production_security_deploy.md) | 环境、代理、成对发布 |
| [OAuth 扫码登录](architecture/oauth_qr_login.md) | [English](../architecture/oauth_qr_login.md) | 微信与钉钉 |
| [学校公网域名](architecture/school_public_hosts.md) | [English](../architecture/school_public_hosts.md) | 组织管理中的学校域名 |
| [图示分享链接](architecture/diagram_share_links.md) | [English](../architecture/diagram_share_links.md) | 画布 文件 → 分享 `/l/{token}` |
| [互动网页](architecture/ai_course_resources.md) | [English](../architecture/ai_course_resources.md) | 我的成果库 互动网页 |
| [课程学习页](architecture/course_study_tabs.md) | [English](../architecture/course_study_tabs.md) | 共享课程、CDN、COS 目录 |
| [支付宝运维](architecture/alipay_operations.md) | [English](../architecture/alipay_operations.md) | 支付上线与对账 |
| [校外登录门户](architecture/school_sso_portal.md) | [English](../architecture/school_sso_portal.md) | 八一与雁南小学适配 |
| [校外登录对接说明](architecture/school_sso_partner_template.md) | [English](../en/architecture/school_sso_partner_template.md) | 发给学校技术的对接说明 |
| [校外登录适配器模板](architecture/school_sso_adapter_template.md) | [English](../architecture/school_sso_adapter_template.md) | 在组织管理 → SSO设置 配置 OAuth 2.0 学校 |
| [钉钉账号绑定](architecture/dingtalk_account_binding.md) | [English](../architecture/dingtalk_account_binding.md) | MindBot 配对码 |
| [MindBot 工具入口](architecture/mindbot_tool_ingress.md) | [English](../architecture/mindbot_tool_ingress.md) | Dify 前工具 |
| [身份统一](architecture/identity_unification.md) | [English](../architecture/identity_unification.md) | MindGraph、Dify、钉钉 |
| [Dify generate_dingtalk 身份](ops/dify_generate_dingtalk_header.md) | [English](../ops/dify_generate_dingtalk_header.md) | 无 Cookie 入库 |
| [Dify 智绘工具](ops/dify_generate_text_to_image.md) | [English](../ops/dify_generate_text_to_image.md) | `/api/generate-text-to-image` |
| [MindMate 研讨](architecture/mindmate_seminar.md) | [English](../architecture/mindmate_seminar.md) | 共享研讨室 |
| [MindMate Dify 人设输入](architecture/mindmate_dify_persona_inputs.md) | [English](../architecture/mindmate_dify_persona_inputs.md) | 发给 Dify 的人设字段 |
| [思维币](architecture/thinking_coins.md) | [English](../architecture/thinking_coins.md) | 试用钱包 |
| [学习空间](architecture/learning_space.md) | [English](../en/architecture/learning_space.md) | 班级作业 |
| [培训跟随](architecture/training_follow.md) | [English](../architecture/training_follow.md) | `FEATURE_TRAINING` |
| [腾讯云点播](architecture/tencent_vod.md) | [English](../architecture/tencent_vod.md) | 管理端视频库 |
| [演讲模式遥控](architecture/slide_remote.md) | [English](../architecture/slide_remote.md) | 手表翻页 |
| [Word 加载项嵌入鉴权](architecture/word_addin_embed_auth.md) | [English](../architecture/word_addin_embed_auth.md) | 免登录嵌入 |
| [WorkBuddy 连接器](architecture/workbuddy_connector.md) | [English](../architecture/workbuddy_connector.md) | 技能与 MCP 画布 |
| [图示编辑工具](architecture/diagram_edit_tool.md) | [English](../architecture/diagram_edit_tool.md) | 可验证画布编辑 |
| [思维导图节点身份](architecture/mindmap_node_identity.md) | [English](../architecture/mindmap_node_identity.md) | UUID 节点 id |
| [思维图节点身份](architecture/thinking_map_node_identity.md) | [English](../architecture/thinking_map_node_identity.md) | 思维图同一约定 |
| [思维导图 v2 分离](architecture/mindmap_v2_separation.md) | [English](../architecture/mindmap_v2_separation.md) | 经典与新画布模块 |
| [图示外观旧规范](architecture/diagram_chrome_legacy_spec.md) | [English](../architecture/diagram_chrome_legacy_spec.md) | 旧 Material 外观 |
| [Kitty agent 缺口](architecture/kitty_agent_gaps.md) | [English](../architecture/kitty_agent_gaps.md) | 已交付的 typed loop |

## 运维

| 文档 | English | 内容 |
|-----|---------|------|
| [MCP HTTP](operations/mcp_http.md) | [English](../operations/mcp_http.md) | `/api/mcp` |
| [在线协作手册](operations/online-collab-runbook.md) | [English](../operations/online-collab-runbook.md) | 协作日常运维 |
| [Uvicorn resource_tracker](operations/UVICORN_RESOURCE_TRACKER.md) | [English](../operations/UVICORN_RESOURCE_TRACKER.md) | SIGHUP / worker 重载警告 |
| [PostgreSQL 孤儿数据目录恢复](operations/POSTGRES_ORPHAN_CLUSTER_RECOVERY.md) | [English](../operations/POSTGRES_ORPHAN_CLUSTER_RECOVERY.md) | 恢复已有数据目录 |

## 子项目说明

与英文索引相同，见 [../README.md](../README.md) 的 Package READMEs 一节。
