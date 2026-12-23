"""WorkBuddy canvas lock helpers that do not import the diagram bus.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

_NODE_EDIT_COMMANDS = frozenset(
    {
        "add_node",
        "update_node",
        "delete_node",
        "move_node",
        "copy_nodes",
        "cut_nodes",
        "paste_nodes",
        "collapse_node",
        "expand_node",
        "undo",
        "redo",
        "empty_node",
        "insert_action",
        "insert_icon",
        "insert_link",
        "insert_image",
        "insert_formula",
        "insert_summary",
        "delete_summary",
        "insert_association",
        "insert_line_break",
        "clear_adornments",
        "outline_edit",
        "format_painter_apply",
        "set_text_style",
        "set_node_shape",
        "set_node_style",
        "reset_node_style",
        "add_relationship",
        "update_relationship",
        "delete_relationship",
        "set_structure",
        "set_flow_structure",
        "toggle_flow_orientation",
        "set_appearance",
        "set_numbering_prefix",
        "set_numbering_nested",
        "set_branch_numbering",
        "set_content_level",
        "reset_template",
        "apply_recommendation",
        "import_spec",
        "import_mg",
        "update_center",
        "set_secondary_text",
    }
)


def command_blocked_during_practice(command: str) -> bool:
    """True when a node edit must wait until drag practice exits."""
    return command in _NODE_EDIT_COMMANDS
