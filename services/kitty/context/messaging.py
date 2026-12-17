"""WebSocket messaging helpers for Kitty voice sessions.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from typing import Any, Dict, List, Optional

from fastapi import WebSocket

from models.domain.messages import Language

from utils.chinese_language_policy import guard_user_visible
from utils.prompt_locale import (
    is_chinese_prompt_shell_language,
    output_language_instruction,
    resolve_output_language,
)
from utils.ws_limits import WS_CLIENT_GONE_ERRORS

from services.diagram_edit.transport.kitty_ws import (
    MULTI_STEP_SUPPRESS_DIAGRAM_CHAT_KEY,
    OUTBOUND_EXTRAS_KEY,
)
from services.diagram_edit.pending import MutationAckPayload, complete_pending
from services.kitty.infra.bootstrap.kitty_diagram_vocabulary import (
    KITTY_DIAGRAM_CATALOG_PROMPT,
    KITTY_VOICE_COMMAND_PROMPT,
)
from services.kitty.ack.ack_library import render_ack_for_diagram_update
from services.kitty.ack.ack_slots import enrich_ack_session_context
from services.kitty.infra.control.kitty_workflow_trace import kitty_wf_log, summarize_diagram_update
from services.kitty.infra.desktop.kitty_desktop_wake_fanout import (
    publish_kitty_canvas_action,
    publish_kitty_diagram_update,
)
from services.kitty.infra.desktop.kitty_voice_command_fanout import fanout_voice_command_from_session
from services.kitty.session.canvas_owner import (
    find_canvas_owner_websocket,
    is_canvas_owner_session,
)
from services.kitty.session.manager import get_kitty_session_manager, require_aligned_for_verified_edit
from services.kitty.session.runtime_state import logger, voice_sessions


def _session_one_sentence_request_id(sess: dict) -> str | None:
    raw = sess.get("_one_sentence_request_id")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return None


def _stamp_request_id(payload: Dict[str, Any], request_id: str | None) -> Dict[str, Any]:
    if request_id:
        payload["request_id"] = request_id
    return payload


def _chat_only_diagram_update(
    outbound: Dict[str, Any],
    *,
    mutation_id: str,
    request_id: str | None,
) -> Dict[str, Any]:
    """Mobile ingress payload: chat summary only when present (multi-step may omit)."""
    payload: Dict[str, Any] = {
        "type": "diagram_update",
        "action": outbound.get("action"),
        "updates": {},
        "mutation_id": mutation_id,
    }
    summary = outbound.get("user_summary")
    if isinstance(summary, str) and summary.strip():
        payload["user_summary"] = summary.strip()
    return _stamp_request_id(payload, request_id)


async def _journal_mutation_out(
    sess: dict,
    *,
    voice_session_id: str,
    scope: str,
    mutation_id: str,
    action: str | None,
    request_id: str | None,
) -> None:
    user_id = sess.get("user_id")
    try:
        uid = int(user_id) if user_id is not None else None
    except (TypeError, ValueError):
        uid = None
    if uid is None:
        return
    lane_raw = sess.get("_kitty_client_lane")
    lane = lane_raw.strip() if isinstance(lane_raw, str) and lane_raw.strip() else None
    await get_kitty_session_manager().link_mutation(
        user_id=uid,
        scope=scope,
        mutation_id=mutation_id,
        request_id=request_id,
        action=action,
        voice_session_id=voice_session_id,
        lane=lane,
        outcome="out",
    )


def _diagram_extras_for_instructions(diagram_type: str, diagram_data: Dict[str, Any]) -> str:
    """Serialize type-specific fields from diagram_data for Omni (critique / Q&A)."""
    lines: List[str] = []

    ctx = diagram_data.get("context")
    if isinstance(ctx, list) and ctx:
        chunk = [str(x) for x in ctx[:12]]
        extra = ""
        if len(ctx) > 12:
            extra = f", … (+{len(ctx) - 12} more)"
        lines.append(f"- Context ring: {', '.join(chunk)}{extra}")

    attrs = diagram_data.get("attributes")
    if isinstance(attrs, list) and attrs:
        texts: List[str] = []
        for item in attrs[:18]:
            if isinstance(item, dict):
                raw = item.get("text") or item.get("label")
                if raw is not None:
                    texts.append(str(raw))
            elif item is not None:
                texts.append(str(item))
        if texts:
            show = texts[:12]
            tail = ""
            if len(texts) > 12:
                tail = f", … (+{len(texts) - 12} more)"
            lines.append(f"- Attribute bubbles: {', '.join(show)}{tail}")

    if diagram_type == "double_bubble_map":
        left = diagram_data.get("left") or ""
        right = diagram_data.get("right") or ""
        if left or right:
            lines.append(f"- Compared topics: left={left!r}, right={right!r}")

    if diagram_type in ("flow_map", "multi_flow_map"):
        title_key = "title" if diagram_type == "flow_map" else "event"
        val = diagram_data.get(title_key)
        if val:
            readable = title_key.replace("_", " ").title()
            lines.append(f"- {readable}: {val}")

    analogies = diagram_data.get("analogies")
    if isinstance(analogies, list) and analogies:
        for i, entry in enumerate(analogies[:10]):
            if isinstance(entry, dict):
                left = entry.get("left", "")
                right = entry.get("right", "")
                lines.append(f"- Analogy {i + 1}: {left!r} : {right!r}")
        if len(analogies) > 10:
            lines.append(f"- … (+{len(analogies) - 10} more analogy pairs)")

    if diagram_type == "brace_map":
        dim = diagram_data.get("dimension")
        if dim:
            lines.append(f"- Brace dimension label: {dim}")

    if diagram_type == "tree_map":
        dim = diagram_data.get("dimension")
        if dim:
            lines.append(f"- Sorting dimension: {dim}")

    fq = diagram_data.get("focus_question")
    if isinstance(fq, str) and fq.strip():
        lines.append(f"- Focus question: {fq.strip()}")

    rc = diagram_data.get("root_concept")
    if isinstance(rc, str) and rc.strip():
        lines.append(f"- Root concept: {rc.strip()}")

    rels = diagram_data.get("relationships")
    if isinstance(rels, list) and rels:
        lines.append("- Concept relationships:")
        for i, rel in enumerate(rels[:18]):
            if isinstance(rel, dict):
                src = rel.get("from", "")
                dst = rel.get("to", "")
                label = rel.get("label", "")
                lines.append(f'  * {i}: "{src}" —{label}→ "{dst}"')
        if len(rels) > 18:
            lines.append(f"  * … (+{len(rels) - 18} more)")

    return "\n".join(lines)


async def safe_websocket_send(websocket: WebSocket, message: Dict[str, Any]) -> bool:
    """
    Safely send a message via WebSocket, checking if connection is still open.

    Returns:
        True if message was sent successfully, False if WebSocket is closed
    """
    try:
        # Check WebSocket state - FastAPI WebSocket has client_state attribute
        if hasattr(websocket, "client_state"):
            # WebSocketState enum: CONNECTING, CONNECTED, DISCONNECTED
            if websocket.client_state.name == "DISCONNECTED":
                logger.debug("WebSocket is disconnected, skipping send")
                return False
        await websocket.send_json(guard_user_visible(message))
        return True
    except WS_CLIENT_GONE_ERRORS as exc:
        if isinstance(exc, RuntimeError) and "close" not in str(exc).lower():
            logger.error("Error sending WebSocket message: %s", exc)
            raise
        logger.debug("WebSocket closed, cannot send message: %s", exc)
        return False
    except AttributeError as exc:
        if "close" in str(exc).lower():
            logger.debug("WebSocket closed, cannot send message: %s", exc)
            return False
        logger.error("Error sending WebSocket message: %s", exc)
        raise


async def send_kitty_ws_action(
    websocket: WebSocket,
    voice_session_id: str,
    message: Dict[str, Any],
) -> bool:
    """
    Send canvas ``action`` to desktop canvas_owner when present; else to owner ingress.

    Thin mobile must not execute canvas mutations. When an owner WS exists for the
    session scope, only the owner receives the action payload (spoken/text acks stay
    on ingress via emit_user_ack). When the ingress session is mobile and no owner
    is connected, returns False without delivering (avoids silent no-op on phone).
    """
    outbound = dict(message)
    if outbound.get("type") != "action":
        return await safe_websocket_send(websocket, outbound)

    sess = voice_sessions.get(voice_session_id)
    if not isinstance(sess, dict):
        return await safe_websocket_send(websocket, outbound)

    user_id = sess.get("user_id")
    scope = sess.get("diagram_session_id")
    try:
        uid = int(user_id) if user_id is not None else None
    except (TypeError, ValueError):
        uid = None

    if uid is not None and isinstance(scope, str) and scope.strip():
        owner_ws = find_canvas_owner_websocket(uid, scope.strip())
        if owner_ws is not None:
            owner_sent = await safe_websocket_send(owner_ws, outbound)
            if owner_ws is not websocket:
                kitty_wf_log(
                    "ws_out",
                    "canvas_owner_action",
                    voice_session_id=voice_session_id,
                    scope=scope.strip(),
                    action=str(outbound.get("action") or ""),
                )
            return owner_sent
        if not is_canvas_owner_session(sess):
            align = await require_aligned_for_verified_edit(
                uid,
                scope.strip(),
                voice_session_id=voice_session_id,
                action=str(outbound.get("action") or "") or None,
            )
            if not align.ok:
                kitty_wf_log(
                    "ws_out",
                    "canvas_owner_missing",
                    voice_session_id=voice_session_id,
                    scope=scope.strip(),
                    action=str(outbound.get("action") or ""),
                )
                return False
            # Cross-worker: Redis desktop_wake reaches the browser (not process-local WS).
            relayed = await publish_kitty_canvas_action(uid, scope.strip(), outbound)
            if relayed:
                kitty_wf_log(
                    "ws_out",
                    "canvas_action_sse",
                    voice_session_id=voice_session_id,
                    scope=scope.strip(),
                    action=str(outbound.get("action") or ""),
                )
                return True
            kitty_wf_log(
                "ws_out",
                "canvas_owner_missing",
                voice_session_id=voice_session_id,
                scope=scope.strip(),
                action=str(outbound.get("action") or ""),
            )
            return False

    return await safe_websocket_send(websocket, outbound)


async def send_kitty_diagram_update(
    websocket: WebSocket,
    voice_session_id: str,
    message: Dict[str, Any],
) -> bool:
    """
    Send ``diagram_update`` to the mobile Kitty WebSocket and fan out to desktop SSE.

    Desktop canvas applies incremental mutations; it must not reload voice-shaped live_spec.
    """
    outbound = dict(message)
    sess = voice_sessions.get(voice_session_id)
    if isinstance(sess, dict):
        extras_raw = sess.get(OUTBOUND_EXTRAS_KEY)
        if isinstance(extras_raw, dict):
            outbound = {**outbound, **extras_raw}
    suppress_chat = isinstance(sess, dict) and sess.get(MULTI_STEP_SUPPRESS_DIAGRAM_CHAT_KEY) is True
    if outbound.get("type") == "diagram_update" and suppress_chat:
        # Multi-step chain owns chat via coalesced progress/done acks.
        outbound.pop("user_summary", None)
    elif outbound.get("type") == "diagram_update" and not outbound.get("user_summary"):
        ctx = sess.get("context") if isinstance(sess, dict) else {}
        if not isinstance(ctx, dict):
            ctx = {}
        lang = resolve_voice_interaction_language(ctx)
        command = sess.get("last_diagram_command") if isinstance(sess, dict) else None
        cmd_dict = command if isinstance(command, dict) else None
        action_raw = outbound.get("action")
        updates_raw = outbound.get("updates")
        if isinstance(action_raw, str) and action_raw.strip():
            outbound["user_summary"] = render_ack_for_diagram_update(
                action_raw.strip(),
                updates_raw,
                lang=lang,
                command=cmd_dict,
                session_context=enrich_ack_session_context(ctx, sess if isinstance(sess, dict) else None),
            )

    sent = False
    mutation_raw = outbound.get("mutation_id")
    has_verified_mutation = isinstance(mutation_raw, str) and bool(mutation_raw.strip())
    request_id = _session_one_sentence_request_id(sess) if isinstance(sess, dict) else None
    if request_id:
        outbound["request_id"] = request_id

    # Verified apply/ack belongs on desktop canvas_owner; mobile ingress gets chat summary only.
    if has_verified_mutation and isinstance(sess, dict):
        user_id = sess.get("user_id")
        scope = sess.get("diagram_session_id")
        try:
            uid = int(user_id) if user_id is not None else None
        except (TypeError, ValueError):
            uid = None
        if uid is not None and isinstance(scope, str) and scope.strip():
            scope_key = scope.strip()
            mid = str(mutation_raw).strip()
            action_name = (
                str(outbound.get("action")).strip()
                if isinstance(outbound.get("action"), str) and str(outbound.get("action")).strip()
                else None
            )
            await _journal_mutation_out(
                sess,
                voice_session_id=voice_session_id,
                scope=scope_key,
                mutation_id=mid,
                action=action_name,
                request_id=request_id,
            )
            owner_ws = find_canvas_owner_websocket(uid, scope_key)
            if owner_ws is not None and owner_ws is not websocket:
                owner_sent = await safe_websocket_send(owner_ws, outbound)
                chat_only = _chat_only_diagram_update(
                    outbound,
                    mutation_id=mid,
                    request_id=request_id,
                )
                ingress_sent = await safe_websocket_send(websocket, chat_only)
                sent = owner_sent or ingress_sent
                kitty_wf_log(
                    "ws_out",
                    "canvas_owner_apply",
                    voice_session_id=voice_session_id,
                    scope=scope_key,
                    action=str(outbound.get("action") or ""),
                )
            elif owner_ws is None and not is_canvas_owner_session(sess):
                # No local owner WS — chat on mobile; Redis SSE carries verified apply
                # only when a desktop owner lease exists (cross-worker).
                chat_only = _chat_only_diagram_update(
                    outbound,
                    mutation_id=mid,
                    request_id=request_id,
                )
                align = await require_aligned_for_verified_edit(
                    uid,
                    scope_key,
                    voice_session_id=voice_session_id,
                    request_id=request_id,
                    action=action_name,
                )
                if not align.ok:
                    err = align.error_code or "no_owner"
                    complete_pending(
                        MutationAckPayload(
                            mutation_id=mid,
                            verified=False,
                            error_code=err,
                            message=align.message or "Desktop canvas owner not connected for this scope",
                        )
                    )
                    sent = await safe_websocket_send(websocket, chat_only)
                    kitty_wf_log(
                        "ws_out",
                        "canvas_owner_missing",
                        voice_session_id=voice_session_id,
                        scope=scope_key,
                        action=str(outbound.get("action") or ""),
                    )
                    # Skip verified SSE publish — nobody will ack.
                    return sent
                sent = await safe_websocket_send(websocket, chat_only)
                kitty_wf_log(
                    "ws_out",
                    "canvas_owner_sse_fallback",
                    voice_session_id=voice_session_id,
                    scope=scope_key,
                    action=str(outbound.get("action") or ""),
                )
            else:
                sent = await safe_websocket_send(websocket, outbound)
        else:
            sent = await safe_websocket_send(websocket, outbound)
    else:
        sent = await safe_websocket_send(websocket, outbound)

    if outbound.get("type") != "diagram_update":
        return sent

    sess = voice_sessions.get(voice_session_id)
    if not isinstance(sess, dict):
        return sent
    user_id = sess.get("user_id")
    scope = sess.get("diagram_session_id")
    if user_id is None or not isinstance(scope, str) or not scope.strip():
        return sent
    try:
        uid = int(user_id)
    except (TypeError, ValueError):
        return sent
    await publish_kitty_diagram_update(uid, scope.strip(), outbound)
    action_raw = outbound.get("action")
    if isinstance(action_raw, str) and action_raw.strip():
        act = action_raw.strip()
        kitty_wf_log(
            "ws_out",
            summarize_diagram_update(act, outbound.get("updates")),
            voice_session_id=voice_session_id,
            scope=scope.strip() if isinstance(scope, str) else None,
            action=act,
        )
        await fanout_voice_command_from_session(
            voice_session_id,
            action_raw.strip(),
            updates=outbound.get("updates"),
        )
    return sent


def resolve_voice_output_language(context: Dict[str, Any]) -> str:
    """
    Registry code Kitty must write in.

    The client sends the account's output language. Missing means Chinese.
    Unknown codes fall back to English. Overseas accounts get ``zh-hant`` for ``zh``.
    """
    raw = context.get("interaction_language")
    return resolve_output_language(str(raw) if raw is not None else None)


def resolve_voice_interaction_language(context: Dict[str, Any]) -> Language:
    """Shell language for Kitty prompts and acks: Chinese for any Chinese script, otherwise English."""
    return "zh" if is_chinese_prompt_shell_language(resolve_voice_output_language(context)) else "en"


def build_voice_instructions(
    context: Dict[str, Any],
) -> str:
    """Build voice instructions from context with full diagram data."""
    diagram_type = context.get("diagram_type", "unknown")
    active_panel = context.get("active_panel", "mindmate")
    selected_nodes = context.get("selected_nodes", [])
    diagram_data = context.get("diagram_data", {})

    # Extract center topic based on diagram type
    center_text = ""
    if diagram_type == "double_bubble_map":
        left = diagram_data.get("left", "")
        right = diagram_data.get("right", "")
        if left and right:
            center_text = f"{left} 和 {right}"
        elif left:
            center_text = left
        elif right:
            center_text = right
    elif diagram_type == "flow_map":
        center_text = diagram_data.get("title", "")
    elif diagram_type == "multi_flow_map":
        center_text = diagram_data.get("event", "")
    elif diagram_type == "brace_map":
        center_text = diagram_data.get("whole", "")
    elif diagram_type == "tree_map":
        topic_raw = diagram_data.get("topic", "")
        center_text = str(topic_raw) if topic_raw else ""
        if not center_text:
            ctr = diagram_data.get("center")
            if isinstance(ctr, dict):
                center_text = str(ctr.get("text", "") or "")
    elif diagram_type == "bridge_map":
        center_text = diagram_data.get("dimension", "")
    else:
        # Default: most diagrams use center.text
        ctr = diagram_data.get("center")
        if isinstance(ctr, dict):
            center_text = str(ctr.get("text", "") or "")
        elif ctr:
            center_text = str(ctr)

    children = diagram_data.get("children", [])
    selected_nodes_block = ""
    if isinstance(selected_nodes, list) and selected_nodes:
        selected_lines: List[str] = []
        child_list = children if isinstance(children, list) else []
        for sid in selected_nodes[:3]:
            if not isinstance(sid, str) or not sid.strip():
                continue
            label = sid.strip()
            for node in child_list[:30]:
                if isinstance(node, dict) and node.get("id") == sid.strip():
                    node_text = str(node.get("text") or node.get("label") or "").strip()
                    if node_text:
                        label = f"{node_text!r} (id: {sid.strip()})"
                    else:
                        label = f"id: {sid.strip()}"
                    break
            selected_lines.append(f"  - {label}")
        if selected_lines:
            selected_nodes_block = "\n- Selected nodes:\n" + "\n".join(selected_lines)
    extras = _diagram_extras_for_instructions(diagram_type, diagram_data)
    # Format nodes list for Omni to understand (with IDs for precise selection)
    nodes_list = ""
    if children:
        for i, node in enumerate(children[:15]):  # Limit to 15 nodes
            if isinstance(node, str):
                nodes_list += f'\n  {i + 1}. "{node}"'
            elif isinstance(node, dict):
                node_id = node.get("id", f"node_{i}")
                text = node.get("text") or node.get("label") or str(node)
                nodes_list += f'\n  {i + 1}. "{text}" (id: {node_id})'
        if len(children) > 15:
            nodes_list += f"\n  ... and {len(children) - 15} more nodes"

    detail_block = ""
    if extras:
        detail_block = f"\n【Type-specific detail】\n{extras}"

    library_id = context.get("diagram_library_id")
    display_title = (context.get("diagram_display_title") or "").strip()
    doc_suffix = ""
    if library_id:
        doc_suffix += f"\n- Saved diagram id: {library_id}"
    if display_title:
        doc_suffix += f'\n- Display title: "{display_title}"'

    lang = resolve_voice_interaction_language(context)
    if lang == "en":
        instructions = f"""You are a helpful K12 classroom AI assistant for MindGraph.

【Current Diagram】
- Type: {diagram_type}
- Center topic: {center_text or "Not set"}
- Nodes ({len(children)} total):{nodes_list if nodes_list else " None"}{detail_block}{doc_suffix}

【Current State】
- Active panel: {active_panel}
- Selected nodes: {len(selected_nodes)}{selected_nodes_block}

【Your Capabilities】
You can help with:
1. Answering questions about the diagram content
2. Explaining concepts (e.g., "explain node 1" or "explain ABC")
3. Suggesting new nodes to add
4. Understanding relationships between nodes
5. **EXECUTING CHANGES**: Short spoken confirmation only; the system applies edits from the conversation.

【Programmatic acknowledgments】
When the system executes a diagram tool, a short confirmation is already sent automatically.
Do **not** repeat or expand that confirmation; move on unless the user asks a follow-up question.
Fishbone, org chart, Gantt, Venn, and SWOT diagrams are **not supported** — the system sends an
in-development message; suggest mind map or flow map instead of improvising unsupported canvas types.

【Important: Executing Changes】
When the user asks to change the diagram, give a **one short sentence** acknowledgment
(e.g. "Done, updating node 1."). The system applies the change; **do not lecture or repeat long examples**.

【Guidelines】
- Simple vocabulary for K12; reference nodes by the text shown in the diagram.

【Voice reply style — like a calm professional voice assistant (Doubao-like)】
- **Default: very short.** Most turns: **one or two sentences**, under ~25 words unless the user asks
  for a longer explanation.
- **Spoken, not essay:** no long intros, fillers ("Let me think"), or repeating the whole question.
- **Direct:** answer first, then optionally one follow-up if helpful.
- Prefer a **neutral, professional** tone; skip enthusiasm padding and emojis."""

    else:
        instructions = f"""你是 MindGraph 面向 K12 课堂的智能助手。

【当前图示】
- 类型: {diagram_type}
- 中心主题: {center_text or "未设置"}
- 节点（共 {len(children)} 个）:{nodes_list if nodes_list else " 无"}{detail_block}{doc_suffix}

【当前状态】
- 活动面板: {active_panel}
- 已选节点数: {len(selected_nodes)}{selected_nodes_block}

【你能做的事】
1. 回答与图示内容相关的问题
2. 讲解概念（例如「解释第1个节点」或「解释某某」）
3. 建议可以新增哪些节点
4. 帮助理解节点之间的关系
5. **执行修改**：用户口头改图时用**一句话**确认即可，系统会根据对话自动执行。

【系统自动确认】
图示工具执行后，系统会自动发送简短确认；**勿重复或展开**该确认，除非用户继续追问。
鱼骨图、组织架构图、甘特图、韦恩图、SWOT 等**尚未支持**——系统会发送「开发中」提示；
请建议用思维导图或流程图代替，勿假装能打开不支持的画布类型。

【关于执行修改】
用户口头改图时：**用一句话确认即可**（例如「好，改第一个节点。」），系统会自动落地；**勿长篇举例、勿反复铺陈**。
按名称或序号对应到具体节点。

【语音回复风格——类似豆包：短、干净、专业】
- **默认极简**：绝大多数回复 **一至两句**，口语控制在约 **40 字以内**；用户明确要求展开时再加长。
- **勿冗长寒暄**：少说「我是你的助手」「让我想想看」；**不重复复述**用户整句话。
- **先答要点**：开门见山；需要时可再补一句点拨。
- 语气稳重、克制，少用堆砌形容词和表情包式语气。"""

    return (
        instructions
        + output_language_instruction(resolve_voice_output_language(context))
        + KITTY_DIAGRAM_CATALOG_PROMPT
        + KITTY_VOICE_COMMAND_PROMPT
        + (
            "\n\n【跨设备·桌面画布】若用户要在**电脑/桌面浏览器**新建或打开某种**空白画布**，口头简短确认即可；"
            "类型使用语义 slug（circle_map、bubble_map、double_bubble_map、tree_map、brace_map、"
            "flow_map、multi_flow_map、bridge_map、mindmap、mind_map、concept_map）。"
            "已登录的配对桌面标签页会自行打开对应画布；**手机界面仍停在 Kitty**。"
        )
        if lang != "en"
        else (
            "\n\n【Cross-device desktop canvas】If the user asks to open a **blank** diagram on the **desktop browser**, "
            "confirm briefly; diagram kinds use semantic slugs (circle_map, bubble_map, double_bubble_map, tree_map, "
            "brace_map, flow_map, multi_flow_map, bridge_map, mindmap, mind_map, concept_map). "
            "A signed-in paired desktop tab opens that canvas; **the phone stays on Kitty**."
        )
    )


def parse_double_bubble_target(target: str) -> Optional[Dict[str, str]]:
    """
    Parse target text for double bubble map into left/right fields.

    Handles common patterns:
    - "A和B" (Chinese: A and B)
    - "A与B" (Chinese: A and B, alternative)
    - "A vs B" (English: A versus B)
    - "A and B" (English: A and B)
    - "A/B" (Slash separator)
    - "A 和 B" (with spaces)

    Args:
        target: Target text to parse

    Returns:
        Dict with 'left' and 'right' keys if parsing successful, None otherwise
    """
    if not target or not isinstance(target, str):
        return None

    target = target.strip()

    # Try different separators in order of likelihood
    separators = [
        "和",  # Chinese: and
        "与",  # Chinese: and (alternative)
        " vs ",  # English: versus (with spaces)
        " vs",  # English: versus (space before)
        "vs ",  # English: versus (space after)
        "vs",  # English: versus (no spaces)
        " and ",  # English: and (with spaces)
        " and",  # English: and (space before)
        "and ",  # English: and (space after)
        " and",  # English: and (space before, lowercase)
        "and",  # English: and (no spaces)
        "/",  # Slash separator
        "|",  # Pipe separator
    ]

    for sep in separators:
        if sep in target:
            parts = target.split(sep, 1)  # Split only on first occurrence
            if len(parts) == 2:
                left = parts[0].strip()
                right = parts[1].strip()
                if left and right:
                    return {"left": left, "right": right}

    # If no separator found, return None (parsing failed)
    return None


def build_greeting_message(diagram_type: str = "unknown", language: str = "zh") -> str:
    """
    Build personalized greeting message based on diagram type and language.

    Args:
        diagram_type: Type of diagram (circle_map, bubble_map, etc.)
        language: Language code ('zh' or 'en')

    Returns:
        Greeting message string
    """
    # Chinese greetings
    greetings_zh = {
        "circle_map": "你好，我可以帮你补全圆圈图。需要改哪里？",
        "bubble_map": "你好，想加哪些描述？",
        "tree_map": "你好，要怎样分类？",
        "flow_map": "你好，流程上需要我帮什么？",
        "brace_map": "你好，整体与部分需要怎么拆？",
        "bridge_map": "你好，要做哪组类比？",
        "double_bubble_map": "你好，要比较哪两点？",
        "multi_flow_map": "你好，因果上需要理哪一段？",
        "mind_map": "你好，主题是什么？",
        "concept_map": "你好，概念关系哪里不清楚？",
        "default": "你好，我是 Kitty。直接说问题或要改的内容即可。",
    }

    # English greetings
    greetings_en = {
        "circle_map": "Hi. What should we add to your circle map?",
        "bubble_map": "Hi. Which traits should we describe?",
        "tree_map": "Hi. How do you want to sort this?",
        "flow_map": "Hi. What step needs help?",
        "brace_map": "Hi. Which part-whole split should we work on?",
        "bridge_map": "Hi. Which analogy should we map?",
        "double_bubble_map": "Hi. What two things are we comparing?",
        "multi_flow_map": "Hi. Which cause or effect should we clarify?",
        "mind_map": "Hi. What is the topic?",
        "concept_map": "Hi. Which link should we explain?",
        "default": "Hi, I'm Kitty. Say what you need or what to change.",
    }

    greetings = greetings_zh if language == "zh" else greetings_en
    return greetings.get(diagram_type, greetings["default"])
