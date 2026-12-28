# `.mg` diagram interchange

**English** · [中文](zh/MG_FILE_FORMAT.md)

`.mg` is an obfuscated JSON diagram spec. The key is derived in the browser from a fixed label.

Source of truth: [`frontend/src/utils/mgInterchange.ts`](../frontend/src/utils/mgInterchange.ts).

Decode from the repo root:

```bash
python scripts/decode_mg_file.py path.mg
```

The CLI accepts **v1.1** and **v2.0** only. The browser importer also accepts legacy **MG1**.

## Wire layout

Key material (all versions): SHA-256 of the UTF-8 label `MindGraph.MG.interchange.v1`, first 32 bytes, AES-256-GCM. IV is 12 bytes. The GCM auth tag is the last 16 bytes of the ciphertext blob.

| Version | Header | Body |
|---------|--------|------|
| v1.1 mono export | ASCII `MG`, major `0x01`, minor `0x01` (4 bytes) | 12-byte IV, then ciphertext including the auth tag |
| v2.0 bilingual export | ASCII `MG`, major `0x02`, minor `0x00` | Same IV and ciphertext layout, same key |
| v1.0 legacy | ASCII `MG1` (3 bytes) | IV, then ciphertext. Import only |

Plain JSON inside a `.mg` file is rejected.

Display labels in the codec: `MG_INTERCHANGE_VERSION_LABEL` (`1.1`) and `MG_V2_VERSION_LABEL` (`2.0`).

## JSON payload

The decrypted body is the diagram spec. Optional `llm_results` holds the other models' diagrams. The open canvas is the selected model's diagram, so the file stays one spec per model.

That field does not change the wire version. **v1.1** and **v2.0** still mean the open canvas is mono or bilingual. Both versions use the same key, and import accepts either. An older app that only draws `nodes` can still open the file. It will not restore the model menu.

Every diagram type, including concept maps, uses the same persist envelope: `type`, `nodes`, and `connections`. A concept map file sets `type` to `concept_map` and may also carry `focus_question`. Canvas import keeps that type: a concept-map `.mg` cannot be opened on another diagram type, and a concept-map canvas rejects other `.mg` types.
