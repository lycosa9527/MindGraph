"""
Response Models
===============

Pydantic models for API response validation and documentation.

Author: lycosa9527
Made by: MindSpring Team

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from typing import Optional, Dict, Any, List
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class ErrorResponse(BaseModel):
    """Standard error response"""

    error: str = Field(..., description="Error message")
    error_type: Optional[str] = Field(None, description="Type of error")
    context: Optional[Dict[str, Any]] = Field(None, description="Additional error context")
    timestamp: Optional[float] = Field(None, description="Error timestamp")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "error": "Invalid diagram type",
                "error_type": "validation",
                "timestamp": 1696800000.0,
            }
        }
    )


class GenerateResponse(BaseModel):
    """Response model for /api/generate endpoint"""

    success: bool = Field(..., description="Whether generation succeeded")
    spec: Optional[Dict[str, Any]] = Field(None, description="Generated diagram specification")
    diagram_type: Optional[str] = Field(None, description="Detected/used diagram type")
    language: Optional[str] = Field(None, description="Language used")
    is_learning_sheet: Optional[bool] = Field(False, description="Whether this is a learning sheet")
    hidden_node_percentage: Optional[float] = Field(0.0, description="Percentage of nodes hidden for learning")
    error: Optional[str] = Field(None, description="Error message if failed")
    error_type: Optional[str] = Field(None, description="Machine-readable error category")
    show_guidance: Optional[bool] = Field(None, description="Whether UI should show prompt guidance")
    structure_mode: Optional[str] = Field(None, description="free or fixed structure from requirements extraction")
    warning: Optional[str] = Field(None, description="Warning message if partial recovery occurred")
    recovery_warnings: Optional[List[str]] = Field(None, description="Detailed recovery warnings")
    use_default_template: Optional[bool] = Field(
        False, description="Whether to use default template (prompt-based generation)"
    )
    extracted_topic: Optional[str] = Field(None, description="Extracted topic from prompt")
    cached: Optional[bool] = Field(
        False,
        description="True when this spec was served from the organization result cache",
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "spec": {
                    "type": "concept_map",
                    "focus_question": "Photosynthesis",
                    "nodes": [
                        {
                            "id": "focus-question",
                            "type": "topic",
                            "text": "Focus question: Photosynthesis",
                        }
                    ],
                    "connections": [],
                },
                "diagram_type": "concept_map",
                "language": "zh",
            }
        }
    )


class HealthResponse(BaseModel):
    """Response model for /health endpoint"""

    status: str = Field(..., description="Health status")
    version: str = Field(..., description="Application version")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "ok",
                "version": "4.9.0",  # Example only - actual version from config.VERSION
            }
        }
    )


class StatusResponse(BaseModel):
    """Response model for status endpoint"""

    status: str = Field(..., description="Status message")
    timestamp: Optional[float] = Field(None, description="Response timestamp")


# ============================================================================
# HEALTH CHECK RESPONSE MODELS
# ============================================================================


class ModelHealthStatus(BaseModel):
    """Health status for a single LLM model"""

    status: str = Field(..., description="Health status: healthy or unhealthy")
    latency: Optional[float] = Field(None, description="Response latency in seconds")
    error: Optional[str] = Field(None, description="Error message if unhealthy")
    error_type: Optional[str] = Field(None, description="Type of error (connection_error, timeout, etc.)")
    note: Optional[str] = Field(None, description="Additional notes about the service")


class LLMHealthResponse(BaseModel):
    """Response model for LLM health check endpoint"""

    status: str = Field(..., description="Overall status: success or error")
    health: Dict[str, Any] = Field(..., description="Health data for all models")
    circuit_states: Dict[str, str] = Field(..., description="Circuit breaker states for each model")
    timestamp: int = Field(..., description="Unix timestamp of health check")
    degraded: Optional[bool] = Field(None, description="True if some models are unhealthy")
    unhealthy_count: Optional[int] = Field(None, description="Number of unhealthy models")
    healthy_count: Optional[int] = Field(None, description="Number of healthy models")
    total_models: Optional[int] = Field(None, description="Total number of models checked")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "success",
                "health": {
                    "available_models": ["qwen", "qwen-turbo"],
                    "qwen": {"status": "healthy", "latency": 0.8},
                    "qwen-turbo": {"status": "healthy", "latency": 0.34},
                },
                "circuit_states": {"qwen": "closed", "qwen-turbo": "closed"},
                "timestamp": 1642012345,
                "degraded": False,
                "unhealthy_count": 0,
                "healthy_count": 2,
                "total_models": 2,
            }
        }
    )


class DatabaseHealthResponse(BaseModel):
    """Response model for database health check endpoint"""

    status: str = Field(..., description="Health status: healthy or unhealthy")
    database_healthy: bool = Field(..., description="Whether database integrity check passed")
    database_message: str = Field(..., description="Health check message")
    database_stats: Dict[str, Any] = Field(default_factory=dict, description="Database statistics")
    timestamp: int = Field(..., description="Unix timestamp of health check")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "healthy",
                "database_healthy": True,
                "database_message": "Database integrity check passed",
                "database_stats": {
                    "path": "data/mindgraph.db",
                    "size_mb": 2.5,
                    "total_rows": 650,
                },
                "timestamp": 1642012345,
            }
        }
    )


# ============================================================================
# DIAGRAM STORAGE RESPONSE MODELS
# ============================================================================


class DiagramResponse(BaseModel):
    """Response model for a single diagram"""

    id: str = Field(..., description="Diagram UUID")
    title: str = Field(..., description="Diagram title")
    diagram_type: str = Field(..., description="Type of diagram")
    spec: Dict[str, Any] = Field(..., description="Diagram specification")
    language: str = Field(..., description="Language code")
    thumbnail: Optional[str] = Field(None, description="Base64 encoded thumbnail")
    knowledge_package_id: Optional[int] = Field(
        None,
        description="Personal knowledge folder linked to this diagram. Null means generation does not use one.",
    )
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")
    library_saved_at: Optional[datetime] = Field(
        None,
        description="When the owner added this diagram to My library. Null means recent records only.",
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": "550e8400-e29b-41d4-a716-446655440000",
                "title": "My Mind Map",
                "diagram_type": "mind_map",
                "spec": {"topic": "Central Topic", "children": []},
                "language": "zh",
                "thumbnail": None,
                "created_at": "2026-01-07T12:00:00",
                "updated_at": "2026-01-07T12:00:00",
            }
        }
    )


class DiagramListItem(BaseModel):
    """List item for diagram gallery view"""

    id: str = Field(..., description="Diagram UUID")
    title: str = Field(..., description="Diagram title")
    diagram_type: str = Field(..., description="Type of diagram")
    thumbnail: Optional[str] = Field(None, description="Base64 encoded thumbnail")
    updated_at: datetime = Field(..., description="Last update timestamp")
    is_pinned: bool = Field(False, description="Whether diagram is pinned to top")
    workshop_active: bool = Field(False, description="Whether diagram has a live collab session")
    folder_id: Optional[str] = Field(None, description="Archive folder UUID, if assigned")
    library_saved_at: Optional[datetime] = Field(
        None,
        description="When the owner added this diagram to My library. Null means recent records only.",
    )
    is_learning_sheet: bool = Field(False, description="True when the saved spec is a learning sheet")
    source_channel: Optional[str] = Field(None, description="Provenance channel")
    shared: bool = Field(False, description="True when this diagram is in more than one library")
    share_role: str = Field("owner", description="owner or recipient")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": "550e8400-e29b-41d4-a716-446655440000",
                "title": "My Mind Map",
                "diagram_type": "mind_map",
                "thumbnail": None,
                "updated_at": "2026-01-07T12:00:00",
                "is_pinned": False,
                "folder_id": None,
            }
        }
    )


class DiagramFolderItem(BaseModel):
    """User-owned archive folder for saved diagrams."""

    id: str = Field(..., description="Folder UUID")
    name: str = Field(..., description="Folder display name")
    style: str = Field("blue", description="Folder artwork color")
    sort_order: int = Field(0, description="User-defined ordering")
    diagram_count: int = Field(0, description="Number of diagrams in this folder")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")


class DiagramFolderListResponse(BaseModel):
    """List of diagram archive folders."""

    folders: List[DiagramFolderItem] = Field(default_factory=list)


class LibraryLearningSheetItem(BaseModel):
    """Saved learning-sheet PDF or DOCX in My library."""

    id: str = Field(..., description="Learning sheet UUID")
    title: str = Field(..., description="Display title")
    filename: str = Field(..., description="Download filename")
    file_format: str = Field(..., description="pdf or docx")
    byte_size: int = Field(..., description="File size in bytes")
    diagram_id: Optional[str] = Field(None, description="Source diagram UUID")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")


class LibraryLearningSheetListResponse(BaseModel):
    """List of saved learning-sheet files."""

    sheets: List[LibraryLearningSheetItem] = Field(default_factory=list)


class LibraryConversationClipMessage(BaseModel):
    """One stored turn in a conversation excerpt."""

    role: str = Field(..., description="user or assistant")
    content: str = Field(..., description="Visible message text")


class LibraryConversationClipItem(BaseModel):
    """Saved MindMate conversation excerpt in My library."""

    id: str = Field(..., description="Conversation excerpt UUID")
    title: str = Field(..., description="Display title")
    message_count: int = Field(..., description="Number of stored turns")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")


class LibraryConversationClipDetail(LibraryConversationClipItem):
    """Conversation excerpt with stored turns."""

    messages: List[LibraryConversationClipMessage] = Field(default_factory=list)


class LibraryConversationClipListResponse(BaseModel):
    """List of saved conversation excerpts."""

    clips: List[LibraryConversationClipItem] = Field(default_factory=list)


class LibraryCourseResourceItem(BaseModel):
    """Saved WorkBuddy HTML course site in My library."""

    id: str = Field(..., description="Course resource UUID")
    title: str = Field(..., description="Display title")
    filename: str = Field(..., description="Upload filename")
    byte_size: int = Field(..., description="Unpacked size in bytes")
    share_token: str = Field(..., description="Share-link token")
    share_path: str = Field(..., description="App-host path for the share link")
    share_expires_at: Optional[datetime] = Field(None, description="Share-link expiry, if set")
    share_max_viewers: Optional[int] = Field(None, description="Unique viewer cap, if set")
    share_viewer_count: int = Field(0, description="Unique signed-in viewers so far")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")


class LibraryCourseResourceListResponse(BaseModel):
    """List of saved course resources."""

    items: List[LibraryCourseResourceItem] = Field(default_factory=list)


class DiagramFolderResponse(BaseModel):
    """Single diagram archive folder."""

    id: str = Field(..., description="Folder UUID")
    name: str = Field(..., description="Folder display name")
    style: str = Field("blue", description="Folder artwork color")
    sort_order: int = Field(0, description="User-defined ordering")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")


class MindmateFolderItem(BaseModel):
    """User-owned archive folder for MindMate conversations."""

    id: str = Field(..., description="Folder UUID")
    name: str = Field(..., description="Folder display name")
    style: str = Field("blue", description="Folder artwork color")
    sort_order: int = Field(0, description="User-defined ordering")
    conversation_count: int = Field(0, description="Number of conversations in this folder")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")


class MindmateFolderAssignment(BaseModel):
    """Conversation placed in a MindMate folder."""

    conversation_id: str = Field(..., description="Dify conversation id")
    folder_id: str = Field(..., description="Folder UUID")


class MindmateFolderListResponse(BaseModel):
    """MindMate folders plus conversation assignments."""

    folders: List[MindmateFolderItem] = Field(default_factory=list)
    assignments: List[MindmateFolderAssignment] = Field(default_factory=list)


class MindmateFolderResponse(BaseModel):
    """Single MindMate archive folder."""

    id: str = Field(..., description="Folder UUID")
    name: str = Field(..., description="Folder display name")
    style: str = Field("blue", description="Folder artwork color")
    sort_order: int = Field(0, description="User-defined ordering")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")


class DiagramListResponse(BaseModel):
    """Response model for diagram list with pagination"""

    diagrams: List[DiagramListItem] = Field(default_factory=list, description="List of diagrams")
    total: int = Field(..., description="Total number of diagrams")
    page: int = Field(..., description="Current page number")
    page_size: int = Field(..., description="Number of items per page")
    has_more: bool = Field(..., description="Whether there are more pages")
    max_diagrams: int = Field(0, description="Maximum diagrams allowed per user (0 = unlimited)")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "diagrams": [
                    {
                        "id": "550e8400-e29b-41d4-a716-446655440000",
                        "title": "My Mind Map",
                        "diagram_type": "mind_map",
                        "thumbnail": None,
                        "updated_at": "2026-01-07T12:00:00",
                    }
                ],
                "total": 1,
                "page": 1,
                "page_size": 10,
                "has_more": False,
                "max_diagrams": 0,
            }
        }
    )


# ============================================================================
# KNOWLEDGE SPACE RESPONSE MODELS
# ============================================================================


class DocumentResponse(BaseModel):
    """Response model for a single document."""

    id: int
    file_name: str
    file_type: str
    file_size: int
    status: str
    chunk_count: int
    error_message: Optional[str] = None
    processing_progress: Optional[str] = None
    processing_progress_percent: int = 0
    chunking_engine: Optional[str] = None
    chunking_mode: Optional[str] = None
    rag_status: Optional[str] = None
    wiki_status: Optional[str] = None
    extract_char_count: Optional[int] = None
    ingest_source: Optional[str] = None
    created_at: str
    updated_at: str


class DocumentListResponse(BaseModel):
    """Response model for a list of documents."""

    documents: List[DocumentResponse]
    total: int


class KnowledgeSpaceSettingsResponse(BaseModel):
    """Effective Knowledge Space settings for the current user."""

    default_method: str
    top_k: int
    score_threshold: float
    chunk_size: int
    chunk_overlap: int
    vector_weight: float
    keyword_weight: float
    reranking_mode: str
    wiki_compile_enabled: bool
    chunking_engine: str
    has_user_overrides: bool


class KnowledgeSpaceSettingsUpdateResponse(BaseModel):
    """Response after updating Knowledge Space settings."""

    settings: KnowledgeSpaceSettingsResponse
    reindex_required: bool


class BatchResponse(BaseModel):
    """Response model for batch upload operations."""

    batch_id: int
    status: str
    total_count: int
    completed_count: int
    failed_count: int
    created_at: str
    updated_at: str


class PackageResponse(BaseModel):
    """Response model for a File Center package (named DocumentBatch)."""

    id: int
    name: Optional[str] = None
    diagram_id: Optional[str] = None
    source: Optional[str] = None
    status: str
    document_count: int = 0
    completed_count: int = 0
    processing_count: int = 0
    failed_count: int = 0
    personal_rag_ready: bool = Field(
        default=False, description="Every file in this personal folder has a usable version."
    )
    rag_status: str = "empty"
    wiki_page_count: int = 0
    wiki_status: str = "none"
    created_at: str
    updated_at: str


class PackageListResponse(BaseModel):
    """Response model for a list of packages."""

    packages: List[PackageResponse]
    total: int
    wiki_compile_enabled: bool = False


class PackageDetailResponse(BaseModel):
    """Response model for a package and its sources."""

    package: PackageResponse
    documents: List[DocumentResponse]


# ============================================================================
# DIAGRAM SNAPSHOT RESPONSE MODELS
# ============================================================================


class SnapshotMetadata(BaseModel):
    """Lightweight metadata for a single diagram snapshot (no spec)."""

    id: int = Field(..., description="Snapshot primary key")
    version_number: int = Field(..., description="Version number within the diagram (1–10)")
    created_at: datetime = Field(..., description="When the snapshot was taken")
    title: Optional[str] = Field(
        default=None,
        description="Optional user-facing label; null falls back to Snapshot {n}",
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": 1,
                "version_number": 1,
                "created_at": "2026-03-24T10:00:00",
                "title": "Draft before review",
            }
        }
    )


class SnapshotListResponse(BaseModel):
    """List of snapshot metadata for a diagram."""

    snapshots: List[SnapshotMetadata] = Field(
        default_factory=list,
        description="Snapshots ordered by version_number ascending",
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "snapshots": [
                    {"id": 1, "version_number": 1, "created_at": "2026-03-24T10:00:00"},
                    {"id": 2, "version_number": 2, "created_at": "2026-03-24T10:05:00"},
                ]
            }
        }
    )


class SnapshotRecallResponse(BaseModel):
    """Full spec returned when recalling a snapshot."""

    version_number: int = Field(..., description="The version that was recalled")
    spec: Dict[str, Any] = Field(..., description="Diagram specification at that version")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "version_number": 1,
                "spec": {"topic": "Central Topic", "children": []},
            }
        }
    )
