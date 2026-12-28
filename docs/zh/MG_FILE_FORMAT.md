# `.mg` 图示交换格式

**中文** · [English](../MG_FILE_FORMAT.md)

`.mg` 是经过混淆的 JSON 图示 spec。密钥在浏览器中由固定标签派生。

事实来源：[`frontend/src/utils/mgInterchange.ts`](../../frontend/src/utils/mgInterchange.ts)。

从仓库根目录解码：

```bash
python scripts/decode_mg_file.py path.mg
```

CLI 只接受 **v1.1** 和 **v2.0**。浏览器导入器还接受旧版 **MG1**。

## 线路布局

密钥材料（所有版本）：UTF-8 标签 `MindGraph.MG.interchange.v1` 的 SHA-256，前 32 字节，AES-256-GCM。IV 为 12 字节。GCM 认证标签是密文 blob 的最后 16 字节。

| 版本 | 头部 | 正文 |
|---------|--------|------|
| v1.1 单语导出 | ASCII `MG`，主版本 `0x01`，次版本 `0x01`（4 字节） | 12 字节 IV，然后是包含认证标签的密文 |
| v2.0 双语导出 | ASCII `MG`，主版本 `0x02`，次版本 `0x00` | 相同的 IV 和密文布局，相同的密钥 |
| v1.0 旧版 | ASCII `MG1`（3 字节） | IV，然后是密文。仅导入 |

`.mg` 文件内的明文 JSON 会被拒绝。

编解码器中的显示标签：`MG_INTERCHANGE_VERSION_LABEL`（`1.1`）和 `MG_V2_VERSION_LABEL`（`2.0`）。

## JSON 载荷

解密后的正文是图示 spec。可选的 `llm_results` 保存其他模型的图示。打开的画布是所选模型的图示，因此文件仍是每个模型一份 spec。

该字段不改变线路版本。**v1.1** 和 **v2.0** 仍表示打开的画布是单语还是双语。两个版本使用相同密钥，导入接受任一版本。只绘制 `nodes` 的旧应用仍能打开该文件。它不会恢复模型菜单。

每种图示（包括概念图）都使用同一套持久化结构：`type`、`nodes` 和 `connections`。概念图文件的 `type` 为 `concept_map`，还可以带有 `focus_question`。画布导入会核对类型：概念图 `.mg` 不能导入到其他图示类型，概念图画布也会拒绝其他类型的 `.mg`。
