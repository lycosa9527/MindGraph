# 图示分享链接

**中文** · [English](../../architecture/diagram_share_links.md)

画布 **文件 → 分享** 会为一张已保存的图示创建专用链接。

链接留在教师正在使用的主机上，因此学校站点如 `https://yannan.mindspringedu.com/l/{token}` 会打开同一应用。Nginx Proxy Manager 已经在服务这些学校主机。

打开 `/l/{token}` 需要登录。需要时，打开者会被送到 `/auth?redirect=`，随后应用在链接权限允许时授予资料库访问并打开画布。

面板开关 **和他人一起查看/编辑** 用于打开或关闭链接分享。关闭时存储 `specified`。打开时恢复上次的链接受众与访问权限，默认是可查看的学校成员。

| 权限 | 谁可以打开链接 |
|------------|------------------------|
| `specified` | 所有者以及已列为协作者的人 |
| `org_view` / `org_edit` | 所有者学校中已登录的成员 |
| `anyone_view` / `anyone_edit` | 持有该链接的任意已登录 MindGraph 账号 |

即使链接开关关闭，**邮箱** 仍然可用。它通过 Resend 发送专用链接。欢迎消息将分享者写为 `Roy from School`，并包含图示类型、主题、收件人可查看还是可编辑，以及当前主机上的 `/l/{token}` URL。邮件被接受后，同校或已绑定专家账号会被授予资料库访问，以便打开指定人链接。学校外的地址仍会收到链接，能否打开由链接权限决定。配置 `MAIL_TYPE=resend`、`MAIL_DEFAULT_SEND_FROM`、`RESEND_API_URL` 和 `RESEND_API_KEY`。

**发送** 页签可展开，用于将图示作为文件发送、导出 PNG 或 PDF，或复制到剪贴板。思维导图会打开文档导出面板以导出文件和 PDF。其他图示导出 `.mg` 文件或横向 PDF。

协作者可设为 **可查看** 或 **可编辑**。仅查看的收件人保持为查看者，不会占用编辑席位。在查看与编辑之间切换链接，会更新仅通过链接进入的人。切回 **仅指定人可访问** 会移除这些仅链接授权。

Schema：Alembic `0213`（`diagram_share_links`，以及 `diagram_shares.can_edit` 与 `diagram_shares.via_link`）。
