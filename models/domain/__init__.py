"""
Domain Models

SQLAlchemy database models representing core domain entities.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from .auth import (
    Base,
    Organization,
    User,
    APIKey,
)
from .diagrams import Diagram
from .diagram_folders import DiagramFolder
from .diagram_share_links import DiagramShareLink
from .diagram_shares import DiagramShare
from .library_conversation_clips import LibraryConversationClip
from .library_conversations import LibraryConversation, LibraryConversationBackfill
from .library_course_resources import LibraryCourseResource, LibraryCourseResourceViewer
from .library_learning_sheets import LibraryLearningSheet
from .library_teaching_designs import LibraryTeachingDesign
from .mindmate_folders import MindmateConversationFolder, MindmateFolder
from .knowledge_space import (
    KnowledgeSpace,
    KnowledgeDocument,
    DocumentChunk,
    DocumentBatch,
    DocumentVersion,
    Embedding,
)
from .messages import Messages, Language, get_request_language
from .token_usage import TokenUsage
from .dashboard_activity import DashboardActivity
from .user_activity_log import UserActivityLog
from .user_usage_activity import UserUsageActivity
from .user_usage_stats import UserUsageStats
from .school_zone import (
    SharedDiagram,
    SharedDiagramLike,
    SharedDiagramComment,
)
from .library import (
    LibraryDocument,
    LibraryDanmaku,
    LibraryDanmakuLike,
    LibraryDanmakuReply,
)
from .pinned_conversations import PinnedConversation
from .env_settings import EnvSetting
from .zhihui import ZhihuiConversation, ZhihuiGeneration

__all__ = [
    # Base
    "Base",
    # Auth
    "Organization",
    "User",
    "APIKey",
    # Diagrams
    "Diagram",
    "DiagramFolder",
    "LibraryConversationClip",
    "LibraryConversation",
    "LibraryConversationBackfill",
    "LibraryCourseResource",
    "LibraryCourseResourceViewer",
    "LibraryLearningSheet",
    "LibraryTeachingDesign",
    "DiagramShare",
    "DiagramShareLink",
    "MindmateFolder",
    "MindmateConversationFolder",
    # Knowledge Space
    "KnowledgeSpace",
    "KnowledgeDocument",
    "DocumentChunk",
    "DocumentBatch",
    "DocumentVersion",
    "Embedding",
    # Messages
    "Messages",
    "Language",
    "get_request_language",
    # Token Usage
    "TokenUsage",
    # Dashboard
    "DashboardActivity",
    # User Activity / Usage Stats
    "UserActivityLog",
    "UserUsageActivity",
    "UserUsageStats",
    # Legacy org shared diagrams (School Zone tables; feature removed)
    "SharedDiagram",
    "SharedDiagramLike",
    "SharedDiagramComment",
    # Library
    "LibraryDocument",
    "LibraryDanmaku",
    "LibraryDanmakuLike",
    "LibraryDanmakuReply",
    # Pinned Conversations
    "PinnedConversation",
    # Env Settings
    "EnvSetting",
    # ZhiHui
    "ZhihuiConversation",
    "ZhihuiGeneration",
]
