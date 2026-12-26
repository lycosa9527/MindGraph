# 学校公网域名

**中文** · [English](../../architecture/school_public_hosts.md)

每所学校可以在 `mindspringedu.com` 下拥有一个主机名，例如 `yannan.mindspringedu.com`。同一套生产 MindGraph 进程服务每一个学校主机。`www`、`mg` 和 `dify` 仍是 Nginx Proxy Manager 上的精确主机。`test` 和 `bayi` 仍在各自的服务器上。

## 运维一次性配置

1. 保留通配符证书 `*.mindspringedu.com`。
2. 在 Nginx Proxy Manager 中为 `*.mindspringedu.com` 添加一个 Proxy Host，转发到与 `www` 相同的 MindGraph 端口。保留精确的 `www`、`mg` 和 `dify` 主机。
3. 在生产 `.env` 中设置 `SCHOOL_DNS_AUTO=true`。DNSPod 使用 `TENCENT_SMS_SECRET_ID` / `TENCENT_SMS_SECRET_KEY`，除非设置了 `DNSPOD_SECRET_ID` / `DNSPOD_SECRET_KEY`。CAM 用户需要 `CreateRecord`、`DescribeRecordList`、`ModifyRecord` 和 `DeleteRecord`。本地和测试环境不要设置 `SCHOOL_DNS_AUTO`。
4. 若生产设置了 `ALLOWED_HOSTS`，应用也会接受 `*.mindspringedu.com`。Nginx Proxy Manager 主机必须传递 `Host $host`。
5. 在 COS CORS 中，在 `https://www.mindspringedu.com` 之外允许 `https://*.mindspringedu.com`。
6. 在课程 CDN 上允许相同的学校源，若 CDN 控制台支持通配符源也可以使用通配符。

## 管理

组织管理 → 编辑 → 其他设置 → 学校域名 只存储前缀（`yannan`）。在 `SCHOOL_DNS_AUTO=true` 时保存会创建指向 `www.mindspringedu.com` 的 CNAME。清空该字段会删除本应用创建的记录。

保留前缀包括 `www`、`mg`、`test`、`bayi`、`dify`、`media`、`course`、`cosbucket` 和 `ossbucket`。

## 学校主机的行为

- 登录页加载 `GET /api/config/school-host`，并为该学校填入邀请码。
- 保存该学校主机后，邀请文案使用 `https://yannan.mindspringedu.com`。
- 临时图片、智绘资源、PWA manifest 以及客户端包链接都留在教师打开的学校主机上。
- MindMate 会把 `www` 和学校主机上的临时图片改写为页面源上的 `/api/temp_images/...`。图片代理从本进程读取这些文件。
- 微信二维码仍回调到 `EXTERNAL_BASE_URL`（`www`），因为微信只允许一个回调域名。回调随后向学校主机发送一次性票据，由学校主机设置该主机的 Cookie。
- 钉钉 JS 完成流程留在学校主机上。钉钉 GET 回退使用与微信相同的学校主机票据。
- Cookie 留在教师打开的主机上。`yannan` 上的会话不是 `www` 会话。
- 支付宝 `return_url` 留在 `EXTERNAL_BASE_URL`。支付通知在服务端完成。教师再次打开学校主机后，学校主机会话仍然有效。
