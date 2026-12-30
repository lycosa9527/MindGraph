"""
Central registry of all SQLAlchemy ORM models.

Importing this module ensures every table is registered on ``Base.metadata``.
Used by Alembic ``env.py`` for autogenerate and by ``config.database.init_db``
to guarantee model visibility before seeding.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from models.domain.auth import (
    Base,
    Organization,
    User,
    APIKey,
    UpdateNotification,
    UpdateNotificationDismissed,
)
from models.domain.user_api_token import UserAPIToken
from models.domain.token_usage import TokenUsage
from models.domain.thinking_coin import (
    ThinkingCoinCheckin,
    ThinkingCoinCoupon,
    ThinkingCoinDailyActivity,
    ThinkingCoinEarnTask,
    ThinkingCoinLedger,
    ThinkingCoinSetting,
    ThinkingCoinWallet,
)
from models.domain.diagrams import Diagram
from models.domain.diagram_folders import DiagramFolder
from models.domain.diagram_share_links import DiagramShareLink
from models.domain.diagram_shares import DiagramShare
from models.domain.library_conversation_clips import LibraryConversationClip
from models.domain.library_conversations import LibraryConversation, LibraryConversationBackfill
from models.domain.library_course_resources import LibraryCourseResource, LibraryCourseResourceViewer
from models.domain.library_learning_sheets import LibraryLearningSheet
from models.domain.library_teaching_designs import LibraryTeachingDesign
from models.domain.mindmate_folders import MindmateConversationFolder, MindmateFolder
from models.domain.diagram_snapshots import DiagramSnapshot
from models.domain.knowledge_space import (
    KnowledgeSpace,
    KnowledgeDocument,
    DocumentChunk,
    Embedding,
    ChunkAttachment,
    ChildChunk,
    DocumentBatch,
    DocumentVersion,
)
from models.domain.showcase import (
    ShowcaseCoverJob,
    ShowcasePost,
    ShowcasePostFavorite,
    ShowcasePostLike,
)
from models.domain.zhihui import ZhihuiConversation, ZhihuiGeneration
from models.domain.training import (
    TrainingCourse,
    TrainingCourseAsset,
    TrainingCourseCompletion,
    TrainingCourseStep,
)
from models.domain.certification import CertAttempt, CertCertificate, CertExam, CertQuestion
from models.domain.training_center import (
    TrainingCenterActivity,
    TrainingCenterChapter,
    TrainingCenterCourse,
    TrainingCenterJob,
    TrainingCenterLesson,
    TrainingCenterSettings,
    TrainingCenterWatch,
)
from models.domain.library_demo import UserLibraryDemo
from models.domain.user_dropdown import UserDropdownItem
from models.domain.clip_lesson import (
    ClipLesson,
    ClipLessonAnalysis,
    ClipLessonChapter,
    ClipLessonComment,
    ClipLessonSlice,
)
from models.domain.vod import VodFolder, VodMedia
from models.domain.learning_space import (
    GlassesWearerBind,
    LearningAssignment,
    LearningClass,
    LearningClassMembership,
    LearningPilotTeacher,
    LearningSheetCapture,
    LearningSheetToken,
    LearningSubmission,
)
from models.domain.mind_classroom import MindClassroomJob, MindClassroomSlide
from models.domain.showcase_admin import (
    ShowcaseAuditLog,
    ShowcaseFieldOption,
    ShowcaseStaffGrant,
)
from models.domain.school_zone import (
    SharedDiagram,
    SharedDiagramLike,
    SharedDiagramComment,
)
from models.domain.pinned_conversations import PinnedConversation
from models.domain.dashboard_activity import DashboardActivity
from models.domain.user_activity_log import UserActivityLog
from models.domain.user_usage_activity import UserUsageActivity
from models.domain.user_usage_stats import UserUsageStats
from models.domain.teacher_usage_config import TeacherUsageConfig
from models.domain.library import (
    LibraryDocument,
    LibraryDanmaku,
    LibraryDanmakuLike,
    LibraryDanmakuReply,
    LibraryBookmark,
)
from models.domain.workshop_chat import (
    ChatChannel,
    ChannelMember,
    ChatTopic,
    ChatMessage,
    DirectMessage,
    MessageReaction,
    StarredMessage,
    FileAttachment,
    UserTopicPreference,
)
from models.domain.feature_access_control import (
    FeatureAccessRule,
    FeatureAccessOrgGrant,
    FeatureAccessUserGrant,
)
from models.domain.canvas_input_device import CanvasInputDevice
from models.domain.client_shell_device import ClientShellDevice
from models.domain.device import Device
from models.domain.markets import (
    MarketEntitlement,
    MarketListing,
    MarketOrder,
    MarketPayment,
    MarketSubscription,
)
from models.domain.mindbot_config import OrganizationMindbotConfig
from models.domain.mindbot_usage import MindbotUsageEvent
from models.domain.dingtalk_staff_link import DingtalkStaffLink
from models.domain.organization_oauth_config import OrganizationOauthConfig
from models.domain.oauth_user_link import OauthUserLink
from models.domain.school_sso import OrganizationSchoolSsoConfig, SchoolSsoIdentity
from models.domain.generation_preview_link import GenerationPreviewLink
from models.domain.mindmate_export_job import MindmateExportJob
from models.domain.mindmate_seminar import (
    MindmateSeminarBackgroundFile,
    MindmateSeminarHighlight,
    MindmateSeminarMember,
    MindmateSeminarMessage,
    MindmateSeminarMinutesDraft,
    MindmateSeminarReadCursor,
    MindmateSeminarSession,
)
from models.domain.kitty_one_sentence import KittyOneSentenceSession, KittyOneSentenceTurn
from models.domain.error_event import ErrorEvent, ErrorGroup
from models.domain.admin_activity_log import AdminActivityLog

__all__ = [
    "Base",
    "Organization",
    "User",
    "APIKey",
    "UserAPIToken",
    "UpdateNotification",
    "UpdateNotificationDismissed",
    "TokenUsage",
    "ThinkingCoinCheckin",
    "ThinkingCoinCoupon",
    "ThinkingCoinDailyActivity",
    "ThinkingCoinEarnTask",
    "ThinkingCoinLedger",
    "ThinkingCoinSetting",
    "ThinkingCoinWallet",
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
    "DiagramSnapshot",
    "KnowledgeSpace",
    "KnowledgeDocument",
    "DocumentChunk",
    "Embedding",
    "ChunkAttachment",
    "ChildChunk",
    "DocumentBatch",
    "DocumentVersion",
    "ShowcasePost",
    "ShowcasePostLike",
    "ShowcasePostFavorite",
    "ShowcaseCoverJob",
    "ShowcaseStaffGrant",
    "ShowcaseFieldOption",
    "ShowcaseAuditLog",
    "ZhihuiConversation",
    "ZhihuiGeneration",
    "MindClassroomJob",
    "MindClassroomSlide",
    "SharedDiagram",
    "SharedDiagramLike",
    "SharedDiagramComment",
    "PinnedConversation",
    "DashboardActivity",
    "UserActivityLog",
    "UserUsageActivity",
    "UserUsageStats",
    "TeacherUsageConfig",
    "LibraryDocument",
    "LibraryDanmaku",
    "LibraryDanmakuLike",
    "LibraryDanmakuReply",
    "LibraryBookmark",
    "ChatChannel",
    "ChannelMember",
    "ChatTopic",
    "ChatMessage",
    "DirectMessage",
    "MessageReaction",
    "StarredMessage",
    "FileAttachment",
    "UserTopicPreference",
    "FeatureAccessRule",
    "FeatureAccessOrgGrant",
    "FeatureAccessUserGrant",
    "CanvasInputDevice",
    "ClientShellDevice",
    "Device",
    "MarketEntitlement",
    "MarketListing",
    "MarketOrder",
    "MarketPayment",
    "MarketSubscription",
    "OrganizationMindbotConfig",
    "MindbotUsageEvent",
    "DingtalkStaffLink",
    "OrganizationOauthConfig",
    "OauthUserLink",
    "SchoolSsoIdentity",
    "OrganizationSchoolSsoConfig",
    "GenerationPreviewLink",
    "MindmateExportJob",
    "MindmateSeminarSession",
    "MindmateSeminarMessage",
    "MindmateSeminarMember",
    "MindmateSeminarBackgroundFile",
    "MindmateSeminarHighlight",
    "MindmateSeminarMinutesDraft",
    "MindmateSeminarReadCursor",
    "KittyOneSentenceSession",
    "KittyOneSentenceTurn",
    "ErrorEvent",
    "ErrorGroup",
    "AdminActivityLog",
    "TrainingCourse",
    "TrainingCourseStep",
    "TrainingCourseAsset",
    "TrainingCourseCompletion",
    "CertQuestion",
    "CertExam",
    "CertAttempt",
    "CertCertificate",
    "TrainingCenterSettings",
    "TrainingCenterCourse",
    "TrainingCenterJob",
    "TrainingCenterLesson",
    "TrainingCenterChapter",
    "TrainingCenterWatch",
    "TrainingCenterActivity",
    "UserDropdownItem",
    "UserLibraryDemo",
    "ClipLesson",
    "ClipLessonAnalysis",
    "ClipLessonChapter",
    "ClipLessonComment",
    "ClipLessonSlice",
    "VodFolder",
    "VodMedia",
    "LearningPilotTeacher",
    "LearningClass",
    "LearningClassMembership",
    "LearningAssignment",
    "GlassesWearerBind",
    "LearningSheetCapture",
    "LearningSheetToken",
    "LearningSubmission",
]
