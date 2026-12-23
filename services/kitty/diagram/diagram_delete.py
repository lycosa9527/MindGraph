"""Delete-node branch for voice diagram updates.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from typing import Any, Dict, Optional

from fastapi import WebSocket

from services.kitty.context.messaging import send_kitty_diagram_update
from services.kitty.diagram.diagram_utils import (
    child_node_live_id,
    cleaned_node_id,
    live_context_node_lists,
)
from services.kitty.routing.one_sentence_edit_heuristics import normalize_edit_label
from services.kitty.session.agent_state import kitty_agent_manager
from services.kitty.session.ops import get_agent_session_id
from services.kitty.session.runtime_state import logger, voice_sessions


async def voice_apply_delete_node_action(
    websocket: WebSocket,
    voice_session_id: str,
    command: Dict[str, Any],
    session_context: Dict[str, Any],
    target: Optional[str],
    node_index: Optional[Any],
    _node_identifier: Optional[Any],
) -> bool:
    """Handle delete_node with diagram-specific index and id resolution."""
    diagram_type = voice_sessions[voice_session_id].get("diagram_type")
    step_index = command.get("step_index")  # For flow_map substeps
    substep_index = command.get("substep_index")  # For flow_map substeps
    category_index = command.get("category_index")  # For tree_map items
    item_index = command.get("item_index")  # For tree_map items
    part_index = command.get("part_index")  # For brace_map subparts
    subpart_index = command.get("subpart_index")  # For brace_map subparts
    branch_index = command.get("branch_index")  # For mindmap children
    child_index = command.get("child_index")  # For mindmap children
    relationship_index = command.get("relationship_index")  # For concept_map relationships

    # Special handling for tree_map items
    if diagram_type == "tree_map" and category_index is not None and item_index is not None:
        logger.info("Deleting item at category %d, item %d", category_index, item_index)

        delete_payload = {"category_index": category_index, "item_index": item_index}

        await send_kitty_diagram_update(
            websocket,
            voice_session_id,
            {
                "type": "diagram_update",
                "action": "remove_nodes",
                "updates": [delete_payload],
            },
        )

        # Update session context
        diagram_data = session_context.get("diagram_data", {})
        children = diagram_data.get("children", [])

        if 0 <= category_index < len(children):
            category = children[category_index]
            if isinstance(category, dict) and isinstance(category.get("children"), list):
                if 0 <= item_index < len(category["children"]):
                    category["children"].pop(item_index)

        # Update agent state
        agent_session_id = get_agent_session_id(voice_session_id)
        agent = kitty_agent_manager.get_or_create(agent_session_id)
        diagram_data["diagram_type"] = diagram_type
        agent.update_diagram_state(diagram_data)
        logger.debug("Item deleted: category %d, item %d", category_index, item_index)
        return True

    # Special handling for brace_map subparts
    if diagram_type == "brace_map" and part_index is not None and subpart_index is not None:
        logger.info("Deleting subpart at part %d, subpart %d", part_index, subpart_index)

        delete_payload = {"part_index": part_index, "subpart_index": subpart_index}

        await send_kitty_diagram_update(
            websocket,
            voice_session_id,
            {
                "type": "diagram_update",
                "action": "remove_nodes",
                "updates": [delete_payload],
            },
        )

        # Update session context
        diagram_data = session_context.get("diagram_data", {})
        parts = diagram_data.get("parts", [])

        if 0 <= part_index < len(parts):
            part = parts[part_index]
            if isinstance(part, dict) and isinstance(part.get("subparts"), list):
                if 0 <= subpart_index < len(part["subparts"]):
                    part["subparts"].pop(subpart_index)

        # Update agent state
        agent_session_id = get_agent_session_id(voice_session_id)
        agent = kitty_agent_manager.get_or_create(agent_session_id)
        diagram_data["diagram_type"] = diagram_type
        agent.update_diagram_state(diagram_data)

        logger.debug("Subpart deleted: part %d, subpart %d", part_index, subpart_index)
        return True

    # Special handling for mindmap children
    if diagram_type == "mindmap" and branch_index is not None and child_index is not None:
        logger.info("Deleting child at branch %d, child %d", branch_index, child_index)

        delete_payload = {"branch_index": branch_index, "child_index": child_index}

        await send_kitty_diagram_update(
            websocket,
            voice_session_id,
            {
                "type": "diagram_update",
                "action": "remove_nodes",
                "updates": [delete_payload],
            },
        )

        # Update session context
        diagram_data = session_context.get("diagram_data", {})
        children = diagram_data.get("children", [])

        if 0 <= branch_index < len(children):
            branch = children[branch_index]
            if isinstance(branch, dict) and isinstance(branch.get("children"), list):
                if 0 <= child_index < len(branch["children"]):
                    branch["children"].pop(child_index)

        # Update agent state
        agent_session_id = get_agent_session_id(voice_session_id)
        agent = kitty_agent_manager.get_or_create(agent_session_id)
        diagram_data["diagram_type"] = diagram_type
        agent.update_diagram_state(diagram_data)
        logger.debug("Child deleted: branch %d, child %d", branch_index, child_index)
        return True

    # Special handling for concept_map relationships
    if diagram_type == "concept_map" and relationship_index is not None:
        logger.info("Deleting relationship at index %d", relationship_index)

        delete_payload = {"relationship_index": relationship_index}

        await send_kitty_diagram_update(
            websocket,
            voice_session_id,
            {
                "type": "diagram_update",
                "action": "remove_nodes",
                "updates": [delete_payload],
            },
        )

        # Update session context
        diagram_data = session_context.get("diagram_data", {})
        relationships = diagram_data.get("relationships", [])

        if 0 <= relationship_index < len(relationships):
            relationships.pop(relationship_index)

        # Update agent state
        agent_session_id = get_agent_session_id(voice_session_id)
        agent = kitty_agent_manager.get_or_create(agent_session_id)
        diagram_data["diagram_type"] = diagram_type
        agent.update_diagram_state(diagram_data)
        logger.debug("Relationship deleted: index %d", relationship_index)
        return True

    # Special handling for flow_map substeps
    if diagram_type == "flow_map" and step_index is not None and substep_index is not None:
        logger.info("Deleting substep at step %d, substep %d", step_index, substep_index)

        # Build delete payload with step_index and substep_index
        delete_payload = {"step_index": step_index, "substep_index": substep_index}

        await send_kitty_diagram_update(
            websocket,
            voice_session_id,
            {
                "type": "diagram_update",
                "action": "remove_nodes",
                "updates": [delete_payload],
            },
        )

        # Update session context
        diagram_data = session_context.get("diagram_data", {})
        steps = diagram_data.get("steps", [])
        substeps = diagram_data.get("substeps", [])

        if 0 <= step_index < len(steps):
            if isinstance(steps[step_index], str):
                step_name = steps[step_index]
            else:
                step_name = steps[step_index].get("text", "")

            # Find substeps entry for this step
            for entry in substeps:
                if isinstance(entry, dict) and entry.get("step") == step_name:
                    if isinstance(entry.get("substeps"), list) and 0 <= substep_index < len(entry["substeps"]):
                        entry["substeps"].pop(substep_index)
                        break

        # Update agent state
        agent_session_id = get_agent_session_id(voice_session_id)
        agent = kitty_agent_manager.get_or_create(agent_session_id)
        diagram_data["diagram_type"] = diagram_type
        agent.update_diagram_state(diagram_data)
        logger.debug("Substep deleted: step %d, substep %d", step_index, substep_index)
        return True

    # Resolve node by index or by target text
    resolved_node_id = cleaned_node_id(command.get("node_id"))
    resolved_node_index = node_index

    node_lists = live_context_node_lists(session_context)
    nodes = node_lists[0] if node_lists else []

    if not resolved_node_id and resolved_node_index is not None:
        diagram_type = str(voice_sessions[voice_session_id].get("diagram_type") or "circle_map")
        if isinstance(resolved_node_index, int) and 0 <= resolved_node_index < len(nodes):
            resolved_node_id = child_node_live_id(
                nodes[resolved_node_index],
                resolved_node_index,
                diagram_type,
            )

    # Also try to resolve by target text if we have it
    if not resolved_node_id and target:
        diagram_type = str(voice_sessions[voice_session_id].get("diagram_type") or "circle_map")
        want = normalize_edit_label(str(target))
        for candidate_nodes in node_lists:
            for idx, node in enumerate(candidate_nodes):
                node_text = node.get("text") or node.get("label") if isinstance(node, dict) else str(node)
                got = normalize_edit_label(str(node_text or ""))
                if not want or not got:
                    continue
                if got != want and want not in got and got not in want:
                    continue
                resolved_node_id = child_node_live_id(node, idx, diagram_type)
                if not resolved_node_id:
                    continue
                nodes = candidate_nodes
                resolved_node_index = idx
                break
            if resolved_node_id:
                break

    if resolved_node_id and resolved_node_index is None:
        rid = str(resolved_node_id)
        for candidate_nodes in node_lists:
            for idx, node in enumerate(candidate_nodes):
                if isinstance(node, dict) and str(node.get("id") or "") == rid:
                    nodes = candidate_nodes
                    resolved_node_index = idx
                    break
            if resolved_node_index is not None:
                break

    if resolved_node_id:
        diagram_type = voice_sessions[voice_session_id].get("diagram_type")

        # Build delete payload with diagram-specific fields
        delete_payload = resolved_node_id

        # For diagrams with categories, include category in delete payload
        # This helps frontend identify which category array to remove from
        category = command.get("category")
        if category and diagram_type in ["double_bubble_map", "multi_flow_map"]:
            # Send structured delete payload with category
            delete_payload = {"node_id": resolved_node_id, "category": category}

        if category:
            logger.info("Deleting node: %s (category: %s)", resolved_node_id, category)
        else:
            logger.info("Deleting node: %s", resolved_node_id)
        await send_kitty_diagram_update(
            websocket,
            voice_session_id,
            {
                "type": "diagram_update",
                "action": "remove_nodes",
                "updates": [delete_payload],
            },
        )

        # CRITICAL: Update session context immediately
        if resolved_node_index is not None and 0 <= resolved_node_index < len(nodes):
            nodes.pop(resolved_node_index)
            logger.debug("Node %d removed from session context", resolved_node_index)
        diagram_data = session_context.get("diagram_data", {})
        vue_nodes = diagram_data.get("nodes")
        if isinstance(vue_nodes, list):
            rid = str(resolved_node_id)
            diagram_data["nodes"] = [
                node for node in vue_nodes if not (isinstance(node, dict) and str(node.get("id") or "") == rid)
            ]

        # Update agent state and instructions
        # CRITICAL: Agent is scoped to diagram_session_id, not voice_session_id
        agent_session_id = get_agent_session_id(voice_session_id)
        agent = kitty_agent_manager.get_or_create(agent_session_id)
        diagram_data["diagram_type"] = voice_sessions[voice_session_id].get("diagram_type")
        agent.update_diagram_state(diagram_data)

        logger.debug("Node deleted: %s", resolved_node_id)
        return True
    logger.warning(
        "Could not resolve node_id for deletion: target=%s, node_index=%s",
        target,
        node_index,
    )
    return False
