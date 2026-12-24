# 腾讯云点播（Tencent Cloud VOD）

**中文** · [English](../../architecture/tencent_vod.md)

面向学校管理员和平台管理员的独立媒体库。视频托管在腾讯云点播。MindGraph 存储 FileId 和元数据，然后签发短时签名。管理面板标签 **在线视频库** 是第一套 UI。

## 开关与环境变量

`FEATURE_VOD`（默认关闭）。管理端 → 功能。开关关闭时，`/api/vod/*` 返回 404。

开关打开时，文档策略允许上传主机和 TCPlayer 播放。`connect-src` 包含 `https://vod2.qcloud.com`、备用 `https://vod2.dnsv1.com`、上传上报 `https://vodreport.qcloud.com`（Web 上传 SDK，[266/9239](https://cloud.tencent.com/document/product/266/9239)）、大陆上传园区的单标签 COS 通配符（`*.cos.ap-shanghai.myqcloud.com`，以及重庆、广州、北京、成都、南京的相同形态，外加 `tencentcos.cn`）、PlayCGI `https://playvideo.qcloud.com` 和备用 `https://bkplayvideo.qcloud.com`（[266/50469](https://cloud.tencent.com/document/product/266/50469)）、TCPlayer 5.3 内置的 playvideo/license 主机、用于播放统计的 `https://datacenter.live.tlivesource.com`，以及 `https://*.vod2.myqcloud.com`（默认和 `{appId}-test` 主机，[266/33373](https://cloud.tencent.com/document/product/266/33373)；DRM `drm.vod2.myqcloud.com` 匹配同一通配符）外加 `https://*.vod-qcloud.com`。`script-src` 包含 `https://tcsdk.com`（hls 和加密辅助脚本，[266/58772](https://cloud.tencent.com/document/product/266/58772)）。`media-src` 包含同样这两个播放域名。`*.myqcloud.com` 不匹配 `{appId}.vod2.myqcloud.com`。Vite `index.html` 的 meta 为本地开发列出相同来源。自定义 `TENCENT_VOD_LICENSE_URL` 主机也会加入 `connect-src`。

| 变量 | 作用 |
|----------|------|
| `TENCENT_VOD_APP_ID` | 点播应用 / SubAppId |
| `TENCENT_VOD_PLAY_KEY` | 默认分发 **播放密钥**（8–20 位字母数字）。**不是** KEY 防盗链 |
| `TENCENT_VOD_LICENSE_URL` | 公开 TCPlayer license URL（视立方 控制台） |
| `TENCENT_VOD_LICENSE_KEY` | 公开 TCPlayer license key（视立方 控制台） |
| `TENCENT_VOD_REGION` | 云 API 地域（默认 `ap-guangzhou`） |
| `TENCENT_VOD_PROCEDURE` | 客户端上传签名上的可选任务流名称 |
| `TENCENT_VOD_PSIGN_TTL` | 播放器 JWT 有效期（默认 21600 秒） |
| `TENCENT_VOD_UPLOAD_TTL` | 上传签名有效期（默认 7200 秒，最长 90 天） |
| `TENCENT_VOD_ADAPTIVE_DEFINITION` | `contentInfo.rawAdaptiveDefinition`（默认 10） |
| `TENCENT_VOD_SECRET_ID` / `TENCENT_VOD_SECRET_KEY` | 可选 CAM 覆盖；否则使用 `TENCENT_SMS_SECRET_*` |

## 密钥

- CAM SecretId/SecretKey 签署云 API 调用和客户端上传 HMAC-SHA1。
- PlayKey 只签署 JWT `psign`。
- JSON 从不返回 PlayKey、SecretKey，或持久的 `*.myqcloud.com` / `vod2` URL。

## API

前缀 `/api/vod`。权限：`tab.vod.view`（列表/播放/配置）、`tab.vod.edit`（签名/登记/刷新/删除）。超级管理员和学校管理员都有这些权限。学校管理员留在自己的组织内。

- `GET /config` — `{ configured, appId, licenseUrl, licenseKey }`
- `POST /uploads/sign` — 给 `vod-js-sdk-v6` 的一次性客户端上传签名
- `POST /media` — 上传后登记 FileId
- `GET /media` — 组织目录
- `GET /media/{id}/play` — 给 TCPlayer 的 `{ appId, fileId, psign, licenseUrl, licenseKey, expireAt }`。没有上传任务流时，`psign` 使用 `audioVideoType: Original`，以便上传文件立即播放。设置了 `TENCENT_VOD_PROCEDURE` 时，`psign` 使用 RawAdaptive 模板 `TENCENT_VOD_ADAPTIVE_DEFINITION`。
- `POST /media/{id}/refresh` — `DescribeMediaInfos`（仅时长/状态）
- `DELETE /media/{id}` — 尽力调用 `DeleteMedia`，然后删除该行
- `GET /folders` — 所选学校中的一层文件夹
- `POST /folders` — 创建文件夹（`tab.vod.edit`）
- `PATCH /folders/{id}` — 重命名文件夹；同一学校内重名返回 409
- `DELETE /folders/{id}` — 删除文件夹；其中的视频变为未归档
- `PATCH /media/{id}` — 把视频移入文件夹，或清空 `folder_id` 使其未归档

云 API 使用针对 `vod.tencentcloudapi.com`、版本 `2018-07-17` 的 TC3-HMAC-SHA256（服务端 API PDF 266/7784）。播放器 FileID 参数匹配播放器 SDK PDF 266/7786。`psign` 算法：[266/45554](https://cloud.tencent.com/document/product/266/45554)。客户端上传 HMAC-SHA1：[266/9221](https://cloud.tencent.com/document/product/266/9221)。

## 持久化

`vod_media`（Alembic 0113）：组织、所有者、FileId、标题、状态、duration_ms。`vod_folders`（Alembic 0130）：每所学校一层文件夹；删除文件夹会把 `vod_media.folder_id` 设为 null。FORCE RLS 配合 `rls_is_system_mode()`。授权在服务层。

## 管理 UI

顶级管理面板标签 **在线视频库**。`FEATURE_VOD` 关闭时隐藏。网格/表格库，带搜索、状态筛选和分页、上传对话框（`vod-js-sdk-v6`）、预览抽屉（TCPlayer 5+ 需要 `licenseUrl`）、刷新元数据和删除。编辑者可以创建、重命名和删除一层文件夹，按文件夹筛选目录（包括未归档），在文件夹之间移动视频，并上传到当前打开的文件夹。超级管理员可以按学校筛选（空筛选列出每个组织）；上传和文件夹操作需要先选定学校。学校管理员留在自己的组织内。
