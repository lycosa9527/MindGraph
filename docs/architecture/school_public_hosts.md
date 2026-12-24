# School public hosts

**English** · [中文](../zh/architecture/school_public_hosts.md)

Each school can have one hostname under `mindspringedu.com`, such as `yannan.mindspringedu.com`. The same production MindGraph process serves every school host. `www`, `mg`, and `dify` stay exact Nginx Proxy Manager hosts. `test` and `bayi` stay on their own servers.

## Operator setup (once)

1. Keep the wildcard certificate `*.mindspringedu.com`.
2. In Nginx Proxy Manager, add a Proxy Host for `*.mindspringedu.com` that forwards to the same MindGraph port as `www`. Leave the exact `www`, `mg`, and `dify` hosts in place.
3. On the production `.env`, set `SCHOOL_DNS_AUTO=true`. DNSPod uses `TENCENT_SMS_SECRET_ID` / `TENCENT_SMS_SECRET_KEY` unless `DNSPOD_SECRET_ID` / `DNSPOD_SECRET_KEY` are set. The CAM user needs `CreateRecord`, `DescribeRecordList`, `ModifyRecord`, and `DeleteRecord`. Leave `SCHOOL_DNS_AUTO` unset on local and test.
4. If production sets `ALLOWED_HOSTS`, the app also accepts `*.mindspringedu.com`. The Nginx Proxy Manager host must pass `Host $host`.
5. In COS CORS, allow `https://*.mindspringedu.com` beside `https://www.mindspringedu.com`.
6. On the lesson CDN, allow the same school origins, or a wildcard origin if the CDN console supports it.

## Admin

组织管理 → 编辑 → 其他设置 → 学校域名 stores only the prefix (`yannan`). Saving with `SCHOOL_DNS_AUTO=true` creates a CNAME to `www.mindspringedu.com`. Clearing the field deletes the record this app created.

Reserved prefixes include `www`, `mg`, `test`, `bayi`, `dify`, `media`, `course`, `cosbucket`, and `ossbucket`.

## What the school host does

- The login page loads `GET /api/config/school-host` and fills the invitation code for that school.
- Invite copy uses `https://yannan.mindspringedu.com` when that school host is saved.
- Temp images, 智绘 assets, the PWA manifest, and client-bundle links stay on the school host the teacher opened.
- MindMate rewrites `www` and school-host temp images to `/api/temp_images/...` on the page origin. The image proxy reads those files from this process.
- WeChat QR still callbacks to `EXTERNAL_BASE_URL` (`www`), because WeChat allows one callback domain. The callback then sends a one-time ticket to the school host, which sets that host's cookies.
- DingTalk JS completion stays on the school host. The DingTalk GET fallback uses the same school-host ticket as WeChat.
- Cookies stay on the host the teacher opened. A session on `yannan` is not the `www` session.
- Alipay `return_url` stays on `EXTERNAL_BASE_URL`. Payment notify is server-side. The school-host session remains after the teacher opens the school host again.
