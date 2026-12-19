# 校外登录对接说明（发给学校技术）

把下面整段复制给对方技术即可。把【学校简称】【学校全称】【我们的域名】换成实际值。学校简称用小写英文，例如 `yannan`。

---

老师您好，我们这边对接【学校全称】免登录，流程如下：

1. 用户在贵校平台点击进入 MindGraph 时，请把浏览器跳转到：  
   `https://【我们的域名】/sso/【学校简称】?token=一次性登录凭证`

2. 我们收到 token 后，会立刻请求贵校提供的用户信息接口，确认这个人是谁。

3. 请提供一个 HTTPS 接口，用这个 token 能查到当前用户。返回 JSON 即可，至少包含：
   - **稳定用户 id**（同一个人每次都一样，不要用会变的昵称当 id）
   - **姓名或昵称**（用于显示，避免用户再手动填写）

   示例：
   ```json
   {
     "userId": "12345",
     "name": "张老师"
   }
   ```
   字段名用 `userId` / `id`、`name` / `nickName` / `realName` 都可以。如果外面再包一层 `data` 也可以。

4. token 请尽量短时有效，最好用一次就失效。接口请校验 token，无效时不要返回用户信息。

5. 请把这几样发给我们：
   - 用户信息接口地址
   - 请求方法：GET 还是 POST
   - token 怎么传：放在 Header（`Authorization: Bearer token`）、URL 参数，还是自定义 Header
   - 一份测试 token，以及该 token 对应的用户 id 和姓名

第一次从贵校平台跳转成功后，我们会记住这台电脑。之后用户再打开，一般不用重新登录。

如果只能跳转、不能提供用户信息接口，我们无法确认 token 对应的是哪位老师，也就做不到可靠免登录。

---

## 我们这边收到回复后要做的事

1. 复制 [`school_sso_adapter_template.md`](school_sso_adapter_template.md) 里的 adapter，填该校 slug、名称和接口。
2. 把 adapter 追加到 `registry.py` 的 `_ADAPTERS`。
3. 在 `zh/auth.ts` 增加学校名称；需要特殊提示时再加 toast/hint key。
4. 在 `.env` 写入该校接口地址、请求方法和学校组织代码。
5. 用对方提供的测试 token 走一次 `/sso/【学校简称】?token=`。
