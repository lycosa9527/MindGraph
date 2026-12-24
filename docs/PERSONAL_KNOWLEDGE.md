# Personal knowledge / 个人知识库

**English** · [中文](zh/PERSONAL_KNOWLEDGE.md)

Personal knowledge (Knowledge Space) stores each teacher's folders as markdown on Aliyun OSS. Aliyun VibeFlow watches `vibeflow/source/` and builds the retrieval index. MindGraph does not install or connect to a local vector server.

Gate: `FEATURE_KNOWLEDGE_SPACE` (default `False`). Celery is required when the flag is on. See [CELERY_SETUP.md](CELERY_SETUP.md). Retired Qdrant notes: [QDRANT_SETUP.md](QDRANT_SETUP.md). Optional chunking knobs: [ops/env-advanced.md](ops/env-advanced.md#knowledge-rag).

## What is stored

| Layer | Where | Role |
|-------|--------|------|
| Original upload | `KNOWLEDGE_STORAGE_DIR` (default `./storage/knowledge_documents`) | Local extract source |
| Markdown objects | OSS `vibeflow/source/{owner}/{user}/{package}/{document}/` | VibeFlow watch root |
| Table of contents | OSS `{owner}/knowledge/toc/{user}/{package}/{document}.json` | Outline outside the watch root |
| Staged revision | OSS `{owner}/knowledge/revisions/...` | Publish fence |
| Metadata | PostgreSQL | Packages, documents, quotas, RLS |

`{owner}` is the first segment of `OSS_KEY_PREFIX` (`dev_roy` when the backup prefix is `dev_roy/backups`). Local files must land under `vibeflow/source/dev_roy/...`, never under `dev_roy/vibeflow/source/` and never under the backup prefix.

Personal retrieval covers three package sources: `knowledge_space`, `canvas` (Document Summary), and `chrome_extension`. Document Summary extracts do not count toward the folder quota.

## Environment

Set these in `.env` (see the Aliyun OSS and personal-knowledge blocks in [`env.example`](../env.example)):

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

Use a RAM user key scoped to the bucket. Point VibeFlow at the same bucket and the `vibeflow/source/` prefix.

## Ingest

1. The teacher uploads a file into a Knowledge Space folder, or Document Summary / the Chrome extension attaches a source.
2. Celery extracts text, splits sections, and writes markdown pieces.
3. MindGraph uploads those pieces to the VibeFlow watch prefix and writes the TOC manifest.
4. Retrieval is ready only when every file in that folder has a usable version.

A full folder is required for personal RAG. Partial folders stay closed.

## Retrieval

Each mind-map branch runs two channels:

- Outline: numbered section and its children from the TOC
- Vector: VibeFlow similar-key query

Reciprocal rank fusion (`k=60`) orders the two lists. No DashScope rerank model is called. Context is capped (`MAX_PERSONAL_CONTEXT_CHARS`) and the prompt keeps source numbers, dates, and proper names.

## Quotas

Default: three folders, ten files each, thirty documents per user. `MAX_FILE_SIZE` is 50 MiB. `MAX_STORAGE_PER_USER` is about 1.5 GiB.

## Checks

```bash
conda activate mindgraph
python -m services.infrastructure.utils.launch_commands
```

The personal-knowledge block should report OSS markdown for VibeFlow and no local vector server. After a test upload, confirm objects under `vibeflow/source/{owner}/`.
