# Diagram share links

**English** · [中文](../zh/architecture/diagram_share_links.md)

Canvas **文件 → 分享** creates a dedicated link for one saved diagram.

The link stays on the host the teacher is using, so a school site such as `https://yannan.mindspringedu.com/l/{token}` opens the same app. Nginx Proxy Manager already serves those school hosts.

Opening `/l/{token}` requires sign-in. The opener is sent to `/auth?redirect=` when needed, then the app grants library access when the link permission allows it and opens the canvas.

The panel toggle **和他人一起查看/编辑** turns link sharing on or off. Off stores `specified`. On restores the last link audience and access, defaulting to school members who can view.

| Permission | Who can open the link |
|------------|------------------------|
| `specified` | The owner and people already listed as collaborators |
| `org_view` / `org_edit` | Signed-in members of the owner's school |
| `anyone_view` / `anyone_edit` | Any signed-in MindGraph account that has the link |

**邮箱** is available even when the link toggle is off. It sends the dedicated link through Resend. The welcome message names the sharer as `Roy from School`, plus diagram type, topic, whether the recipient can view or edit, and the current-host `/l/{token}` URL. After the mail is accepted, a same-school or bound-expert account is granted library access so a specified link can open. An address outside the school still receives the link, and the link permission decides whether that account can open it. Configure `MAIL_TYPE=resend`, `MAIL_DEFAULT_SEND_FROM`, `RESEND_API_URL`, and `RESEND_API_KEY`.

The **发送** tab expands to send the diagram as a file, export a PNG or PDF, or copy it to the clipboard. Mind maps open the document export sheet for file and PDF. Other diagrams export an `.mg` file or a landscape PDF.

Collaborators can be set to **可查看** or **可编辑**. A view-only recipient stays a viewer and never takes the edit slot. Switching the link between view and edit updates people who entered only through the link. Switching back to **仅指定人可访问** removes those link-only grants.

Schema: Alembic `0213` (`diagram_share_links`, plus `diagram_shares.can_edit` and `diagram_shares.via_link`).
