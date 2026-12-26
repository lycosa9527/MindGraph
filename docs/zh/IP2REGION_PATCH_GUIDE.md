# IP2Region 数据库补丁指南

**中文** · [English](../IP2REGION_PATCH_GUIDE.md)

## 概述

ip2region 在 GitHub 的 `data/fix` 文件夹中提供补丁和修复。这些补丁包含对 IP 地理位置数据的更正和更新，需要应用后才能保持数据库准确。

## 补丁位置

- **GitHub**：https://github.com/lionsoul2014/ip2region/tree/master/data/fix
- **格式**：包含 IP 位置更正的文本文件

## 补丁如何工作

### 补丁文件格式

补丁通常采用以下格式之一：

1. **管道分隔格式**：
   ```
   IP|Country|Region|Province|City|ISP
   1.2.3.4|中国|0|北京|北京|0
   ```

2. **制表符分隔格式**：
   ```
   IP<TAB>Location
   1.2.3.4<TAB>中国|北京|北京
   ```

### 应用补丁

有几种应用补丁的方式：

#### 方法 1：使用 ip2region Maker 工具（推荐）

ip2region 在 `maker/` 文件夹中提供数据编辑工具：

1. **Golang 编辑器**（支持 IPv4 和 IPv6）：
   ```bash
   cd ip2region/maker/golang
   # Use the editor to apply patches and rebuild xdb
   ```

2. **Java 编辑器**（仅 IPv4）：
   ```bash
   cd ip2region/maker/java
   # Use the editor to apply patches
   ```

3. **C++ 编辑器**（支持 IPv4 和 IPv6）：
   ```bash
   cd ip2region/maker/cpp
   # Use the editor to apply patches
   ```

#### 方法 2：等待更新后的发行版

- ip2region 会定期发布更新后的 xdb 文件
- 下载最新的 `ip2region_v4.xdb` 和 `ip2region_v6.xdb`
- 替换现有数据库文件

#### 方法 3：手动应用补丁

1. 从以下地址下载补丁文件：https://github.com/lionsoul2014/ip2region/tree/master/data/fix
2. 按你的使用场景审阅补丁
3. 使用 ip2region maker 工具应用补丁
4. 重建 xdb 数据库文件

## 自动检查补丁

我们提供一个脚本用于检查并下载补丁：

```bash
python scripts/apply_ip2region_patches.py
```

该脚本会：
- 从 GitHub 获取补丁文件
- 下载到 `data/ip2region_patches/`
- 记录补丁以供参考
- 提供应用补丁的说明

## 当前实现

我们的系统：
- ✅ 从 `data/ip2region_v4.xdb` 和 `data/ip2region_v6.xdb` 加载 xdb 数据库
- ✅ 同时支持 IPv4 和 IPv6
- ✅ 检查数据库年龄，过期时发出警告
- ⚠️ 补丁需要使用 ip2region 工具手动应用

## 建议

1. **定期更新**：每月或在补丁发布时更新数据库
2. **关注补丁**：定期检查 fix 文件夹中的重要更正
3. **使用 Maker 工具**：使用官方 ip2region maker 工具应用补丁，效果最好
4. **备份**：应用补丁前始终备份数据库文件

## 参考

- ip2region 仓库：https://github.com/lionsoul2014/ip2region
- 数据修复文件夹：https://github.com/lionsoul2014/ip2region/tree/master/data/fix
- Maker 工具：https://github.com/lionsoul2014/ip2region/tree/master/maker
- 官方社区：https://ip2region.net
