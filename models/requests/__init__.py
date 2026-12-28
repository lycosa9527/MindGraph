"""
Request Models

Pydantic request models for API endpoints.
"""

from .requests_diagram import (
    GenerateRequest,
    EnhanceRequest,
    ExportPNGRequest,
    GeneratePNGRequest,
    GenerateDingTalkRequest,
    WebContentGenerateRequest,
    WebContentMindmapPngRequest,
    DiagramCreateRequest,
    DiagramUpdateRequest,
)
from .requests_assistant import (
    AIAssistantRequest,
    FrontendLogRequest,
)
from .requests_auth import (
    LoginRequest,
    LoginWithSMSRequest,
    RegisterRequest,
    RegisterWithSMSRequest,
    ChangePasswordRequest,
    ResetPasswordWithSMSRequest,
    SendSMSCodeRequest,
    SendSMSCodeSimpleRequest,
    VerifySMSCodeRequest,
    SendChangePhoneSMSRequest,
    ChangePhoneRequest,
)
from .requests_knowledge_space import (
    PackageCreateRequest,
    PackageUpdateRequest,
    PackageIngestTextRequest,
)

__all__ = [
    # Diagram Requests
    "GenerateRequest",
    "EnhanceRequest",
    "ExportPNGRequest",
    "GeneratePNGRequest",
    "GenerateDingTalkRequest",
    "WebContentGenerateRequest",
    "WebContentMindmapPngRequest",
    "DiagramCreateRequest",
    "DiagramUpdateRequest",
    # Assistant Requests
    "AIAssistantRequest",
    "FrontendLogRequest",
    # Auth Requests
    "LoginRequest",
    "LoginWithSMSRequest",
    "RegisterRequest",
    "RegisterWithSMSRequest",
    "ChangePasswordRequest",
    "ResetPasswordWithSMSRequest",
    "SendSMSCodeRequest",
    "SendSMSCodeSimpleRequest",
    "VerifySMSCodeRequest",
    "SendChangePhoneSMSRequest",
    "ChangePhoneRequest",
    # Knowledge Space Requests
    "PackageCreateRequest",
    "PackageUpdateRequest",
    "PackageIngestTextRequest",
]
