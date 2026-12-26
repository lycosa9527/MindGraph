# Uvicorn 多 worker 与 `resource_tracker` 警告

**中文** · [English](../../operations/UVICORN_RESOURCE_TRACKER.md)

## 现象

日志可能显示：

```text
multiprocessing/resource_tracker.py:170: UserWarning: resource_tracker: process died unexpectedly, relaunching.  Some resources might leak.
```

常常紧接在 Uvicorn 如下日志之后：

```text
[SRVR] Received SIGHUP, restarting processes.
```

## 根因（实际发生了什么）

1. **Uvicorn 的多进程监督器**（父进程）在收到 **SIGHUP** 时可以**重新加载 worker 进程**。
2. 作为该重载的一部分，worker 进程会被停止并替换。
3. Python 标准库的 **`multiprocessing.resource_tracker`** 可能把这些退出视为“意外”，并发出 **UserWarning**，即使关闭是由 Uvicorn 编排的。

这**不是** MindBot 路由或应用业务逻辑特有的问题；它是 **Uvicorn 的 worker 生命周期**与 **Python 的 resource tracker** 相互作用的结果（在许多部署的 **Python 3.13** 上尤其明显）。

## 在服务器上检查什么（“谁发送了 SIGHUP？”）

仓库无法看到你的生产信号。检查进程如何被监督：

| 来源 | 查找内容 |
|--------|------------------|
| **systemd** | 单元文件：`ExecReload=`、`KillSignal=`，或对 Uvicorn **父** PID 运行 `kill -HUP` 的包装脚本。默认 `systemctl reload` 仅在设置了 `ExecReload` 时有效。 |
| **Supervisor / PM2 / Docker** | 重载钩子、`kill -HUP`，或针对应用主进程的“优雅重载”功能。 |
| **运维人员 / 脚本** | 手动 `kill -HUP <pid>`、部署脚本，或向服务器发信号以“刷新” worker 的 cron 任务。 |
| **托管平台** | 映射为 SIGHUP 的平台特定重载。 |

**仓库内参考：** [`scripts/setup/mindgraph.service.template`](../../../scripts/setup/mindgraph.service.template) 发布时**没有** `ExecReload`，停止/重启使用 **`KillSignal=SIGTERM`**，以及 **`ExecStart=… main.py`** — 因此按该模板的标准安装**不会**鼓励 `systemctl reload`。请使用 `systemctl restart mindgraph`。

## 建议策略

1. **部署时优先完整重启**（例如 `systemctl restart mindgraph` 或编排器的等价操作），而不是向 Uvicorn 发送 **SIGHUP** 只重载 worker，**除非**你明确依赖基于 HUP 的 worker 刷新并接受警告噪音。
2. 如果你希望避免此警告并减少含糊的多进程清理，**不要**为**日常部署**向 MindGraph systemd 单元添加 `ExecReload=kill -HUP $MAINPID`（或类似项）。
3. 如果**必须**使用 HUP 重载（例如长期存活的父进程、快速替换 worker），除非观察到真实泄漏（fd 增长、信号量失控、OOM），否则把该消息视为**常常无害**。可考虑跟踪你确切 **3.13.x** 补丁级别上 CPython 对 `resource_tracker` 的修复。

## 无关日志行

**不要**与以下内容混淆：

- **`[TokenBuffer] Redis stream read failed`** — Redis/客户端问题，不是 `resource_tracker`。
- **数据库连接池与 `max_connections` 警告** — Postgres 容量；无关。

## 摘要

| 问题 | 答案 |
|----------|--------|
| MindGraph “坏了”吗？ | 没有 — 这是**监督器信号 + 标准库 multiprocessing** 行为。 |
| 什么会触发它？ | 常常是 **SIGHUP → Uvicorn worker 重启**。 |
| 我们应该做什么？ | 在生产中**找出谁发送 SIGHUP**；为可预测的关闭**优先使用 `restart`** 而不是 HUP 重载；如果 HUP 重载是有意的且应用保持健康，也可以**忽略**该警告。 |
