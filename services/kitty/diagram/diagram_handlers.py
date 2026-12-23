"""Handlers for update_center / update_node voice actions.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from typing import Any, Dict, Optional

from fastapi import WebSocket

from services.kitty.context.messaging import (
    parse_double_bubble_target,
    safe_websocket_send,
    send_kitty_diagram_update,
)
from services.kitty.diagram.diagram_utils import (
    child_node_live_id,
    cleaned_node_id,
    live_context_node_lists,
)
from services.kitty.routing.one_sentence_edit_heuristics import edit_labels_overlap
from services.kitty.session.agent_state import kitty_agent_manager
from services.kitty.session.ops import get_agent_session_id
from services.kitty.session.runtime_state import logger, voice_sessions


async def _handle_update_center_action(
    websocket: WebSocket,
    voice_session_id: str,
    command: Dict[str, Any],
    session_context: Dict[str, Any],
    target: Optional[str],
) -> bool:
    """
    Handle update_center action to reduce complexity in execute_diagram_update.

    Returns:
        True if update was executed successfully, False otherwise
    """
    # CRITICAL: Get diagram_type directly from voice_sessions (source of truth)
    # This ensures we have the correct diagram type even if session wasn't updated yet
    diagram_type = None
    if voice_session_id in voice_sessions:
        diagram_type = voice_sessions[voice_session_id].get("diagram_type")
    if not diagram_type:
        # Fallback: try to get from context
        diagram_type = session_context.get("diagram_type")
    if not diagram_type:
        logger.warning("[VOIC] Could not determine diagram_type for update_center action, defaulting to circle_map")
        diagram_type = "circle_map"

    logger.debug(
        "[VOIC] Executing update_center for diagram_type=%s, target=%s",
        diagram_type,
        target,
    )

    # Build updates dict based on diagram type
    # CRITICAL: Check for diagram-specific fields first, then fallback to target/new_text
    updates = {}

    if diagram_type == "double_bubble_map":
        # Double bubble map: use left/right from command if available
        left = command.get("left")
        right = command.get("right")
        if left and right:
            updates = {"left": left, "right": right}
            logger.info("Updating double bubble map: left=%s, right=%s", left, right)
        elif target:
            # CRITICAL: Parse target text to extract left/right for double bubble maps
            # Common patterns: "A和B", "A vs B", "A and B", "A/B", "A与B"
            parsed = parse_double_bubble_target(target)
            if parsed and parsed.get("left") and parsed.get("right"):
                updates = {"left": parsed["left"], "right": parsed["right"]}
                logger.info(
                    "Parsed double bubble map target '%s' -> left=%s, right=%s",
                    target,
                    parsed["left"],
                    parsed["right"],
                )
            else:
                # If parsing fails, log warning and return False (don't use invalid update)
                logger.warning(
                    "Double bubble map update_center: could not parse target '%s' "
                    "into left/right fields. Expected format: 'A和B' or 'A vs B'",
                    target,
                )
                await safe_websocket_send(
                    websocket,
                    {
                        "type": "error",
                        "error": (
                            f"Double bubble map requires two topics separated by '和', 'vs', or 'and'. Got: {target}"
                        ),
                    },
                )
                return False
        else:
            logger.warning("Double bubble map update_center: missing both left/right and target")
            return False
    elif diagram_type == "flow_map":
        title = command.get("title") or target or command.get("new_text")
        if title:
            updates = {"title": title}
            logger.info("Updating flow map title: %s", title)
        else:
            logger.warning("Flow map update_center: missing title/target/new_text")
            return False
    elif diagram_type == "multi_flow_map":
        event = command.get("event") or target or command.get("new_text")
        if event:
            updates = {"event": event}
            logger.info("Updating multi-flow map event: %s", event)
        else:
            logger.warning("Multi-flow map update_center: missing event/target/new_text")
            return False
    elif diagram_type == "brace_map":
        whole = command.get("whole") or target or command.get("new_text")
        if whole:
            updates = {"whole": whole}
            logger.info("Updating brace map whole: %s", whole)
        else:
            logger.warning("Brace map update_center: missing whole/target/new_text")
            return False
    elif diagram_type == "bridge_map":
        dimension = command.get("dimension") or target or command.get("new_text")
        if dimension:
            updates = {"dimension": dimension}
            logger.info("Updating bridge map dimension: %s", dimension)
        else:
            logger.warning("Bridge map update_center: missing dimension/target/new_text")
            return False
    else:
        # Default: most diagrams use new_text
        new_text = target or command.get("new_text")
        if new_text:
            updates = {"new_text": new_text}
            logger.info("Updating center to: %s", new_text)
        else:
            logger.warning(
                "Default diagram update_center: missing target/new_text for %s",
                diagram_type,
            )
            return False

    await send_kitty_diagram_update(
        websocket,
        voice_session_id,
        {"type": "diagram_update", "action": "update_center", "updates": updates},
    )

    # CRITICAL: Update session context immediately
    if "diagram_data" not in session_context:
        session_context["diagram_data"] = {}

    # Update diagram data based on diagram type
    if diagram_type == "double_bubble_map":
        if "left" in updates and "right" in updates:
            session_context["diagram_data"]["left"] = updates["left"]
            session_context["diagram_data"]["right"] = updates["right"]
    elif diagram_type == "flow_map":
        if "title" in updates:
            session_context["diagram_data"]["title"] = updates["title"]
    elif diagram_type == "multi_flow_map":
        if "event" in updates:
            session_context["diagram_data"]["event"] = updates["event"]
    elif diagram_type == "brace_map":
        if "whole" in updates:
            session_context["diagram_data"]["whole"] = updates["whole"]
    elif diagram_type == "bridge_map":
        if "dimension" in updates:
            session_context["diagram_data"]["dimension"] = updates["dimension"]
    else:
        # Default: most diagrams use center.text
        if "center" not in session_context["diagram_data"]:
            session_context["diagram_data"]["center"] = {}
        if "new_text" in updates:
            session_context["diagram_data"]["center"]["text"] = updates["new_text"]
        elif target:
            session_context["diagram_data"]["center"]["text"] = target

    # Update agent state and instructions
    # CRITICAL: Agent is scoped to diagram_session_id, not voice_session_id
    agent_session_id = get_agent_session_id(voice_session_id)
    agent = kitty_agent_manager.get_or_create(agent_session_id)
    diagram_data = session_context.get("diagram_data", {})
    diagram_data["diagram_type"] = voice_sessions[voice_session_id].get("diagram_type")
    agent.update_diagram_state(diagram_data)

    # Log the actual updated value based on diagram type
    if diagram_type == "double_bubble_map":
        logger.debug(
            "Center updated: left=%s, right=%s",
            updates.get("left"),
            updates.get("right"),
        )
    elif diagram_type == "flow_map":
        logger.debug("Center updated: title=%s", updates.get("title"))
    elif diagram_type == "multi_flow_map":
        logger.debug("Center updated: event=%s", updates.get("event"))
    elif diagram_type == "brace_map":
        logger.debug("Center updated: whole=%s", updates.get("whole"))
    elif diagram_type == "bridge_map":
        logger.debug("Center updated: dimension=%s", updates.get("dimension"))
    else:
        logger.debug("Center updated: %s", updates.get("new_text") or target)
    return True


async def _handle_update_node_action(
    websocket: WebSocket,
    voice_session_id: str,
    command: Dict[str, Any],
    session_context: Dict[str, Any],
    target: str,
    node_index: Optional[int],
    node_identifier: Optional[str],
) -> bool:
    """
    Handle update_node action to reduce complexity in execute_diagram_update.

    Returns:
        True if update was executed successfully, False otherwise
    """
    # Resolve node by index or by target text (node_identifier)
    resolved_node_id = cleaned_node_id(command.get("node_id"))
    resolved_node_index = node_index
    diagram_type = str(voice_sessions[voice_session_id].get("diagram_type") or "circle_map")

    node_lists = live_context_node_lists(session_context)
    nodes = node_lists[0] if node_lists else []

    # If we have node_index, use it
    if resolved_node_index is not None:
        if 0 <= resolved_node_index < len(nodes):
            node = nodes[resolved_node_index]
            live_id = child_node_live_id(node, resolved_node_index, diagram_type)
            if live_id:
                resolved_node_id = live_id
        else:
            logger.warning("Node index %d out of bounds", resolved_node_index)
            return False
    # Otherwise, try to resolve by node_identifier (target text)
    elif node_identifier and not resolved_node_id:
        for candidate_nodes in node_lists:
            for idx, node in enumerate(candidate_nodes):
                node_text = (node.get("text") or node.get("label")) if isinstance(node, dict) else str(node)
                if node_text and edit_labels_overlap(str(node_identifier), str(node_text)):
                    live_id = child_node_live_id(node, idx, diagram_type)
                    if not live_id:
                        continue
                    nodes = candidate_nodes
                    resolved_node_index = idx
                    resolved_node_id = live_id
                    logger.debug(
                        "Resolved update_node by identifier '%s' to node_index=%d",
                        node_identifier,
                        idx,
                    )
                    break
            if resolved_node_id:
                break

    if resolved_node_id and resolved_node_index is None:
        for candidate_nodes in node_lists:
            for idx, node in enumerate(candidate_nodes):
                if isinstance(node, dict) and str(node.get("id") or "") == str(resolved_node_id):
                    nodes = candidate_nodes
                    resolved_node_index = idx
                    break
            if resolved_node_index is not None:
                break

    if resolved_node_id:
        logger.info(
            "Updating node %d (%s) to: %s",
            resolved_node_index,
            resolved_node_id,
            target,
        )

        # Build update payload with diagram-specific fields
        update_payload = {"node_id": resolved_node_id, "new_text": target}

        # Add category if specified (for double bubble map, multi-flow map)
        category = command.get("category")
        if category:
            update_payload["category"] = category

        # Add left/right if specified (for bridge map analogies)
        left = command.get("left")
        right = command.get("right")
        if left and right:
            update_payload["left"] = left
            update_payload["right"] = right

        await send_kitty_diagram_update(
            websocket,
            voice_session_id,
            {
                "type": "diagram_update",
                "action": "update_nodes",
                "updates": [update_payload],
            },
        )

        # CRITICAL: Update session context immediately
        if resolved_node_index is not None and 0 <= resolved_node_index < len(nodes):
            node = nodes[resolved_node_index]
            if isinstance(node, dict):
                node["text"] = target
                if "label" in node:
                    node["label"] = target
            else:
                nodes[resolved_node_index] = target
        vue_nodes = session_context.get("diagram_data", {}).get("nodes", [])
        if isinstance(vue_nodes, list) and resolved_node_id:
            rid = str(resolved_node_id)
            for node in vue_nodes:
                if isinstance(node, dict) and str(node.get("id") or "") == rid:
                    node["text"] = target
                    break

        # Update agent state and instructions
        # CRITICAL: Agent is scoped to diagram_session_id, not voice_session_id
        agent_session_id = get_agent_session_id(voice_session_id)
        agent = kitty_agent_manager.get_or_create(agent_session_id)
        diagram_data = session_context.get("diagram_data", {})
        diagram_data["diagram_type"] = voice_sessions[voice_session_id].get("diagram_type")
        agent.update_diagram_state(diagram_data)

        logger.debug("Node updated: %d -> %s", resolved_node_index, target)
        return True

    logger.warning(
        "Could not resolve node for update: node_identifier=%s, node_index=%s",
        node_identifier,
        node_index,
    )
    return False
