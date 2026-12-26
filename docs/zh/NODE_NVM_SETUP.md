# 通过 nvm 安装 Node.js（Ubuntu）

**中文** · [English](../NODE_NVM_SETUP.md)

当系统自带的 `npm` 损坏时（例如 `MODULE_NOT_FOUND: promise-retry`），安装一套干净的 Node.js 工具链。

**策略：** 使用**最新**的 Node.js 和**最新**的 npm（本地开发、服务器和 CI 均如此）。在新机器上搭建环境或需要刷新版本时，重新执行下面的升级命令。

## 前置条件

- Ubuntu shell 访问权限（SSH 或本机）
- 已安装 `curl`

## 步骤

### 1. 检查当前状态

```bash
node -v 2>/dev/null || echo "no node"
npm -v 2>/dev/null || echo "npm broken"
which node npm
```

如果 `npm` 失败，在 nvm 安装完成之前不要运行 `npm install -g`。

### 2. 移除损坏的 apt Node（建议）

```bash
sudo apt remove -y nodejs npm 2>/dev/null || true
sudo apt autoremove -y
```

### 3. 安装 nvm

**默认（GitHub）：**

```bash
curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.3/install.sh | bash
export NVM_DIR="$HOME/.nvm"
[ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh"
nvm --version
```

**镜像（Gitee — GitHub 较慢或被拦截时）：** 从 Gitee 克隆 nvm；通过 npmmirror 下载 Node 二进制文件。**不要**把 MindGraph 的 `npm` 指向 npmmirror（见第 5 步）。

Gitee 的 raw URL 会重定向 — 请使用 **`curl -fsSL`**（`-L` 会跟随重定向；不加时 bash 会执行一段 409 字节的 HTML 页面，并以 `line 1: a: No such file or directory` 失败）：

```bash
export NVM_SOURCE=https://gitee.com/mirrors/nvm.git
export NVM_NODEJS_ORG_MIRROR=https://npmmirror.com/mirrors/node
curl -fsSL https://gitee.com/mirrors/nvm/raw/master/install.sh | bash
export NVM_DIR="$HOME/.nvm"
[ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh"
nvm --version
```

**Git 回退**（curl 仍然失败时）：

```bash
export NVM_DIR="$HOME/.nvm"
export NVM_NODEJS_ORG_MIRROR=https://npmmirror.com/mirrors/node
git clone https://gitee.com/mirrors/nvm.git "$NVM_DIR"
cd "$NVM_DIR" && git checkout v0.40.3
grep -q 'nvm.sh' ~/.bashrc || cat >> ~/.bashrc <<'EOF'
export NVM_DIR="$HOME/.nvm"
[ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh"
EOF
. "$NVM_DIR/nvm.sh"
nvm --version
```

如果经常使用镜像环境变量，把它们加入 `~/.bashrc`：

```bash
export NVM_NODEJS_ORG_MIRROR=https://npmmirror.com/mirrors/node
```

### 4. 安装最新的 Node 和 npm

```bash
nvm install node
nvm use node
nvm alias default node
npm install -g npm@latest
node -v
npm -v
which node npm
```

`which npm` 应指向 `~/.nvm/` 下的路径，而不是 `/usr/lib/node_modules/npm`。

### 5. MindGraph 前端

```bash
cd ~/MindGraph/frontend
npm install
```

`frontend/.npmrc` 固定为 **`registry=https://registry.npmjs.org`**。重新生成 `package-lock.json` 时，不要把项目 registry 切换到 npmmirror（或其他镜像）— 混合来源的 lockfile 会在 npm 12+ 上导致 `npm install` 失败（`EALLOWREMOTE`），因为机器上的 registry 与 lockfile 中的 `resolved` URL 不一致。

`frontend/package.json` 包含一份 **`allowScripts`** 允许列表（固定版本），用于会运行 install/postinstall 脚本的依赖（`esbuild`、`vue-demi`、`core-js`，以及 macOS 上可选的 `fsevents`）。这满足 npm 11+ 的安装脚本策略，并避免 `npm warn allow-scripts` 噪音。

如果在 `git pull` 之后仍看到 allow-script 警告，要么是工作树落后，要么是依赖升级新增了带脚本的包。按下面处理：

```bash
cd ~/MindGraph/frontend
npm approve-scripts --allow-scripts-pending   # list unreviewed (npm >= 11.16)
npm approve-scripts esbuild vue-demi core-js  # or: npm approve-scripts --all
git diff package.json                         # commit updated allowScripts if changed
```

没有 `npm approve-scripts` 时（较旧的 npm 11.x），打开 `package-lock.json`，搜索 `"hasInstallScript": true`，并在 `package.json` 的 `allowScripts` 下加入对应的 `"name@version": true` 条目。

需要生产构建时再运行 `npm run build`。

**仅限 WSL 的 `node_modules`：** 始终在 WSL 内、于 `~/MindGraph/frontend` 运行 `npm install`。不要复用 Windows 检出目录 `/mnt/c` 上的 `node_modules` — 原生包（`esbuild`、`@rolldown/binding-*`）与平台相关，跨平台复制会损坏。

**在 `/mnt/c` 上做 WSL 开发：** 如果仓库位于 `/mnt/c/...`，Vite 更新 `node_modules/.vite` 时 `npm run dev` 可能以 `EACCES` 失败。[`vite.config.ts`](../../frontend/vite.config.ts) 在 Linux 上、项目根位于 `/mnt/` 时，会把优化器缓存重定向到 `~/.cache/mindgraph-vite`。如有需要，可用 `VITE_CACHE_DIR=/path/to/cache` 覆盖。为获得最佳性能，优先在 `~/` 下使用原生 WSL 克隆。

**Vite 8 HMR（热重载）：** 升级到 Vite 8 后，开发服务器使用 `host: 0.0.0.0` 以便局域网/WSL 访问。浏览器无法打开 `ws://0.0.0.0`，因此当你在同一台机器上使用 `http://localhost:41732` 时，[`vite.config.ts`](../../frontend/vite.config.ts) 会把 `server.hmr.host` 设为 `localhost`。如果终端日志出现 `[vite] hmr update` 但浏览器没有变化，打开 DevTools → Console 查找 WebSocket 错误；拉取此修复后重启 `npm run dev`。

| 现象 | 处理 |
| --- | --- |
| 终端里 HMR 正常，浏览器卡住 | 使用 `http://localhost:41732`（地址栏不要写 `0.0.0.0`）；从另一台设备测试时，把 `VITE_HMR_HOST` 设为局域网 IP |
| 从 Windows/Cursor 保存，WSL `/mnt/c` 终端没有输出 | 已通过轮询自动启用；可用 `VITE_USE_POLLING=1` 强制开启 |
| 调试循环依赖 / 整页重载 | `npm run dev -- --debug hmr` |

**CLI 脚本：** 前端维护脚本使用 **Node 原生类型剥离**（`node scripts/foo.ts`）运行。不使用 `tsx` 包。语言包中的相对导入使用显式 `.ts` 后缀，以符合 Node ESM。

**DEP0205 检查：** 安装后确认没有已弃用的 `module.register()` 警告：

```bash
npm run check:dep0205
```

需要 Node **≥ 22.18**（类型剥离；建议 Node 26）。见 `frontend/.nvmrc` 以及 `frontend/package.json` 中的 `engines`。

### 6. 新的 shell

nvm 安装程序会向 `~/.bashrc` 写入若干行。打开新会话并验证：

```bash
node -v && npm -v
```

## 保持最新

在已有 nvm 环境上：

```bash
nvm install node
nvm use node
nvm alias default node
npm install -g npm@latest
node -v && npm -v
```

## 行尾（WSL + Windows / `/mnt/c`）

仓库存储 **LF**（见 `.gitattributes`、`frontend/prettier.config.js`、`.editorconfig`）。
Prettier/ESLint 出现 `Delete ␍` 错误，表示你的**工作副本**是 CRLF — 不是仓库本身有问题。

**原因：** Windows Git 设置了 `core.autocrlf=true`，和/或 Cursor 在 `C:` / `/mnt/c` 上以 CRLF 保存。

**一次性机器设置**（每个克隆执行一次）：

```bash
# Stop Git from converting LF → CRLF on checkout
git config core.autocrlf false

# Refresh working tree from the LF git index (only if you have no uncommitted edits you need)
# git restore frontend/
```

如果有本地改动，在不改代码的情况下规范化行尾（WSL）：

```bash
sudo apt install -y dos2unix
find frontend \( -name '*.ts' -o -name '*.vue' -o -name '*.js' -o -name '*.css' -o -name '*.scss' \) -exec dos2unix {} +
find frontend/tests -name '*.ts' -exec dos2unix {} +
```

**日常：** `.vscode/settings.json` 和 `.editorconfig` 会强制编辑器以 LF 保存。
**不要**依赖 `npm run lint:fix` 批量转换整棵树 — 先一次性修好 Git 和编辑器，然后 `npm run check` 应能通过。

| 检查 | 期望 |
|-------|----------|
| `git config core.autocrlf` | `false` |
| `git ls-files --eol frontend/src/App.vue` | `i/lf  w/lf` |
| 在 WSL 中运行 `npm run check` | 没有 `Delete ␍` 错误 |

## 成功检查清单

| 检查 | 期望 |
|-------|----------|
| `node -v` | 当前 Node 发行版（不是旧的 apt 包） |
| `npm -v` | 当前 npm，无错误 |
| `which npm` | 路径位于 `~/.nvm/` 下 |
| 在 `frontend/` 中运行 `npm install` | 无错误完成 |
| 在 `frontend/` 中运行 `npm install` | 没有 `allow-scripts` 警告（或已更新 `allowScripts`） |

## 故障排除

| 问题 | 处理 |
|---------|-----|
| `nvm: command not found` | 执行第 3 步中的 export/load 行，或注销后重新登录 |
| `node` 仍来自 `/usr/bin` | 重复第 2 步；确认 `which node` 显示 nvm |
| 全局 npm 升级仍然失败 | 先修好第 4 步；在 `npm install -g npm@latest` 之前确保 `npm -v` 可用 |
| 安装后出现 `npm warn allow-scripts` | 拉取最新的 `frontend/package.json`，或运行 `npm approve-scripts` / 更新 `allowScripts`（见第 5 步） |
| `EALLOWREMOTE` / 拒绝 registry tarball URL | 确保 Node ≥26，并拉取最新的 `frontend/package-lock.json` + `frontend/.npmrc`。不要为本仓库设置全局 npmmirror registry。仅作临时解除：`npm install --allow-remote=all` |
| `libatomic.so.1: cannot open shared object file` | `sudo apt update && sudo apt install -y libatomic1`（Ubuntu/WSL 上的 Node 26） |
