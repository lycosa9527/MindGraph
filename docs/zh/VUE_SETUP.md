# Ubuntu 上的 Vue 前端安装指南

**中文** · [English](../VUE_SETUP.md)

## 前置条件

MindGraph 前端需要 **Node.js 26+**（`frontend/package.json` 的 `engines.node`，并在 `frontend/.nvmrc` 中固定）。使用 nvm 安装 Node：[NODE_NVM_SETUP.md](NODE_NVM_SETUP.md)。

## 安装

### 第 1 步：通过 nvm 安装 Node.js 26

按 [NODE_NVM_SETUP.md](NODE_NVM_SETUP.md) 操作，然后从仓库执行：

```bash
cd frontend
nvm use    # reads .nvmrc → 26
node --version   # Should show v26.x.x
npm --version
```

### 第 2 步：安装前端依赖

```bash
cd frontend
npm install
```

## 开发服务器

### 启动开发服务器

```bash
cd frontend
npm run dev
```

开发服务器默认运行在 `http://localhost:41732`（可用 `PORT` 覆盖）。端口被占用时会改用下一个端口。

### 代理配置

Vite 将 API 和 WebSocket 流量代理到后端。默认目标是 `http://localhost:9527`（可用 `VITE_BACKEND_HOST` 覆盖）。见 `frontend/vite.config.ts`。

| 路径 | 目标 |
|------|--------|
| `/api/*` | `http://localhost:9527`（已开启 WebSocket 升级） |
| `/static/*` | `http://localhost:9527` |
| `/health` | `http://localhost:9527` |

```bash
# Optional overrides
PORT=41732 VITE_BACKEND_HOST=http://localhost:9527 npm run dev
```

## 生产构建

### 为生产环境构建

```bash
cd frontend
npm run build
```

构建产物生成在 `frontend/dist/`。这些静态文件可由 nginx 或 FastAPI 后端提供。

### 预览生产构建

```bash
cd frontend
npm run preview
```

这会启动一个本地服务器，在部署前预览生产构建。

## 常用命令

```bash
# Start development server
npm run dev

# Build for production
npm run build

# Preview production build
npm run preview

# Run linter
npm run lint

# Fix linting issues
npm run lint:fix

# Format code
npm run format

# Check formatting
npm run format:check

# Full check (TypeScript + lint + format)
npm run check

# Fix all issues (lint + format)
npm run fix
```

## 使用 Nginx Proxy Manager 提供服务（推荐）

运行 `npm run build` 之后，FastAPI 后端会自动从 `frontend/dist/` 提供 Vue 前端。你只需配置 Nginx Proxy Manager 代理到后端。

### 第 1 步：构建前端

```bash
cd frontend
npm run build
```

### 第 2 步：启动后端

```bash
cd /path/to/MindGraph
nohup python3 run_server.py > output.log 2>&1 &
```

后端运行在端口 9527，同时提供 API 和前端。

检查是否正在运行：

```bash
# View logs
tail -f output.log

# Check process
ps aux | grep run_server

# Check port
ss -tlnp | grep 9527
```

停止服务器：

```bash
pkill -f run_server.py
```

### 第 3 步：配置 Nginx Proxy Manager

1. 打开 Nginx Proxy Manager 网页界面（通常是 `http://your-server:81`）

2. 进入 **Hosts** > **Proxy Hosts** > **Add Proxy Host**

3. 填写 **Details** 选项卡：

   | 字段 | 值 |
   |-------|-------|
   | Domain Names | `your-domain.com` |
   | Scheme | `http` |
   | Forward Hostname / IP | `127.0.0.1`（或你的服务器 IP） |
   | Forward Port | `9527` |
   | Cache Assets | 启用 |
   | Block Common Exploits | 启用 |
   | Websockets Support | **启用**（流式传输所必需） |

4. （可选）**SSL** 选项卡 — 使用 Let's Encrypt 启用 SSL：
   - 启用 **SSL**
   - 启用 **Force SSL**
   - 启用 **HTTP/2 Support**
   - 选择 **Request a new SSL Certificate**
   - 启用 **I Agree to the Let's Encrypt Terms of Service**

5. 点击 **Save**

### 第 4 步：验证部署

访问 `https://your-domain.com` — 应能看到 MindGraph 界面。

### 工作原理

```
Browser → Nginx Proxy Manager → FastAPI (port 9527)
                                    ├── /api/*     → API routes
                                    ├── /ws/*      → WebSocket
                                    ├── /static/*  → Static files
                                    └── /*         → Vue SPA (from dist/)
```

FastAPI 后端处理全部请求 — 不需要单独的静态文件服务器。

---

## 使用 Nginx 提供服务（备选）

适用于不使用 Nginx Proxy Manager 的生产部署：

### 第 1 步：安装 Nginx

```bash
sudo apt-get install nginx
```

### 第 2 步：配置 Nginx

创建 `/etc/nginx/sites-available/mindgraph`：

```nginx
server {
    listen 80;
    server_name your-domain.com;
    root /path/to/MindGraph/frontend/dist;
    index index.html;

    # Gzip compression
    gzip on;
    gzip_types text/plain text/css application/json application/javascript text/xml application/xml;

    # Frontend static files
    location / {
        try_files $uri $uri/ /index.html;
    }

    # Proxy API requests to backend
    location /api {
        proxy_pass http://127.0.0.1:9527;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        # MindMate SSE: Dify vision can be silent 60–220s+ before first token (DIFY_TIMEOUT default 300s)
        proxy_read_timeout 300s;
        proxy_send_timeout 300s;
        proxy_buffering off;
    }

    # WebSocket support
    location /ws {
        proxy_pass http://127.0.0.1:9527;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
    }

    # Static files from backend
    location /static {
        proxy_pass http://127.0.0.1:9527;
        proxy_set_header Host $host;
    }
}
```

### 第 3 步：启用站点

```bash
sudo ln -s /etc/nginx/sites-available/mindgraph /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl restart nginx
```

## 管理 Nginx 服务

```bash
# Start nginx
sudo systemctl start nginx

# Stop nginx
sudo systemctl stop nginx

# Restart nginx
sudo systemctl restart nginx

# Reload config without restart
sudo systemctl reload nginx

# Enable auto-start on boot
sudo systemctl enable nginx

# Check status
sudo systemctl status nginx
```

## 故障排除

### Node.js 版本过旧

如果 `node --version` 显示低于 26：

```bash
# Prefer nvm (see NODE_NVM_SETUP.md)
nvm install 26
nvm use 26
cd frontend && nvm use
```

### npm 权限错误

如果遇到 EACCES 权限错误：

```bash
# Fix npm permissions (recommended)
mkdir -p ~/.npm-global
npm config set prefix '~/.npm-global'
echo 'export PATH=~/.npm-global/bin:$PATH' >> ~/.bashrc
source ~/.bashrc
```

### 端口 41732 已被占用

如果端口 41732 已被占用，Vite 会选用下一个空闲端口（`strictPort` 为关闭）。要释放 41732：

```bash
sudo lsof -i :41732
kill -9 <PID>
```

可用 `PORT=41733 npm run dev` 覆盖。

### 构建因 TypeScript 错误失败

```bash
# Check for TypeScript errors
npm run check

# If errors exist, fix them before building
```

### 清除 Node Modules 并重新安装

如果遇到依赖问题：

```bash
cd frontend
rm -rf node_modules package-lock.json
npm install
```

## 查看前端日志

### 开发服务器日志

开发服务器把日志直接输出到终端。对于后台进程：

```bash
# Run dev server in background and log to file
npm run dev > dev.log 2>&1 &

# View logs
tail -f dev.log
```

### Nginx 访问日志

```bash
# Real-time access logs
sudo tail -f /var/log/nginx/access.log

# Real-time error logs
sudo tail -f /var/log/nginx/error.log
```
