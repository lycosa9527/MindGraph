# 个人知识库

**中文** · [English](../PERSONAL_KNOWLEDGE.md)

个人知识库（Knowledge Space）把每位教师的文件夹存成阿里云 OSS 上的 markdown。阿里云 VibeFlow 监视 `vibeflow/source/` 并建立检索索引。MindGraph 不安装、也不连接本地向量服务。

开关：`FEATURE_KNOWLEDGE_SPACE`（默认 `False`）。打开后必须有 Celery，见 [CELERY_SETUP.md](CELERY_SETUP.md)。已停用的 Qdrant 说明：[QDRANT_SETUP.md](QDRANT_SETUP.md)。可选切分参数：[ops/env-advanced.md](ops/env-advanced.md#knowledge-rag)。

## 存储位置

| 层 | 位置 | 作用 |
|----|------|------|
| 原始上传 | `KNOWLEDGE_STORAGE_DIR`（默认 `./storage/knowledge_documents`） | 本地抽取源 |
| markdown 对象 | OSS `vibeflow/source/{owner}/{user}/{package}/{document}/` | VibeFlow 监视根 |
| 目录清单 | OSS `{owner}/knowledge/toc/{user}/{package}/{document}.json` | 监视根之外的大纲 |
| 暂存修订 | OSS `{owner}/knowledge/revisions/...` | 发布栅栏 |
| 元数据 | PostgreSQL | 文件夹、文档、配额、RLS |

`{owner}` 是 `OSS_KEY_PREFIX` 的第一段（备份前缀为 `dev_roy/backups` 时即为 `dev_roy`）。本地对象必须落在 `vibeflow/source/dev_roy/...`，不能放在 `dev_roy/vibeflow/source/`，也不能放在备份前缀下。

个人检索覆盖三种文件夹来源：`knowledge_space`、`canvas`（文档总结）、`chrome_extension`。文档总结抽出的文件不计入文件夹配额。

## 环境变量

在 `.env` 中设置（见 [`env.example`](../../env.example) 的阿里云 OSS 与个人知识库段）：

```bash
FEATURE_KNOWLEDGE_SPACE=True
OSS_ACCESS_KEY_ID=
OSS_ACCESS_KEY_SECRET=
OSS_BUCKET=
OSS_REGION=cn-beijing
OSS_ENDPOINT=https://oss-cn-beijing.aliyuncs.com
OSS_KEY_PREFIX=dev_roy/backups
KNOWLEDGE_STORAGE_DIR=./storage/knowledge_documents
MAX_DOCUMENTS_PER_USER=30
MAX_FILE_SIZE=52428800
MAX_STORAGE_PER_USER=1572864000
MAX_CHUNKS_PER_USER=1000
FILE_CENTER_WIKI_COMPILE=true
```

使用仅授权该 bucket 的 RAM 用户密钥。VibeFlow 指向同一 bucket 和 `vibeflow/source/` 前缀。

## 入库

1. 教师把文件上传到知识库文件夹，或由文档总结 / Chrome 扩展附上来源。
2. Celery 抽取文本、切分章节并写出 markdown 片段。
3. MindGraph 把这些片段上传到 VibeFlow 监视前缀，并写入目录清单。
4. 该文件夹内每个文件都有可用版本后，检索才就绪。

个人 RAG 需要整个文件夹就绪。未齐的文件夹保持关闭。

## 检索

每个思维导图分支跑两条通道：

- 大纲：目录清单中的编号章节及其子节
- 向量：VibeFlow 相似键查询

用倒数排名融合（`k=60`）合并两路结果。不调用 DashScope 重排模型。上下文有上限（`MAX_PERSONAL_CONTEXT_CHARS`），提示词要求保留原文中的数字、日期和专名。

## 配额

默认：三个文件夹，每夹十个文件，每用户三十个文档。`MAX_FILE_SIZE` 为 50 MiB。`MAX_STORAGE_PER_USER` 约 1.5 GiB。

## 检查

```bash
conda activate mindgraph
python -m services.infrastructure.utils.launch_commands
```

个人知识库一段应报告 OSS markdown 供 VibeFlow 使用，且没有本地向量服务。试传一份文件后，确认对象出现在 `vibeflow/source/{owner}/` 下。
