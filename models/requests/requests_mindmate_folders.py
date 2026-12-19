"""Request models for MindMate conversation folders."""

from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

MindmateFolderStyle = Literal["blue", "orange", "green", "purple", "teal"]


class MindmateFolderCreateRequest(BaseModel):
    """Request model for creating a MindMate archive folder."""

    name: str = Field(..., min_length=1, max_length=100, description="Folder name")
    style: MindmateFolderStyle = Field(default="blue", description="Folder artwork color")


class MindmateFolderUpdateRequest(BaseModel):
    """Request model for renaming a MindMate archive folder or changing its color."""

    name: Optional[str] = Field(None, min_length=1, max_length=100, description="New folder name")
    style: Optional[MindmateFolderStyle] = Field(None, description="Folder artwork color")

    @model_validator(mode="after")
    def require_name_or_style(self) -> "MindmateFolderUpdateRequest":
        """Reject an empty patch."""
        if self.name is None and self.style is None:
            raise ValueError("name or style is required")
        return self


class MindmateMoveFolderRequest(BaseModel):
    """Move a conversation into a folder, or back to uncategorized."""

    folder_id: Optional[str] = Field(
        None,
        description="Target folder UUID; null removes the conversation from its folder",
    )
