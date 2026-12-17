"""
Library Page Mixin for MindGraph

Mixin class for page/image path operations.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from pathlib import Path
from typing import TYPE_CHECKING, Optional, cast

from services.library.image_path_resolver import resolve_page_image
from services.library.library_path_utils import resolve_library_path

if TYPE_CHECKING:
    from models.domain.library import LibraryDocument


class LibraryPageMixin:
    """Mixin for page/image path operations."""

    # Type annotations for expected attributes provided by classes using this mixin
    storage_dir: Path

    def get_page_image_path_from_document(
        self, document: Optional["LibraryDocument"], page_number: int
    ) -> Optional[Path]:
        """
        Get path to page image from document object (avoids duplicate DB query).

        Args:
            document: LibraryDocument instance (can be None)
            page_number: Page number (1-indexed)

        Returns:
            Path to image file, or None if not found or document doesn't use images
        """
        if not document:
            return None

        use_images = cast(bool, document.use_images)
        pages_dir_path = cast(Optional[str], document.pages_dir_path)
        if not use_images or not pages_dir_path:
            return None

        # Resolve pages directory path
        pages_dir = resolve_library_path(pages_dir_path, self.storage_dir, Path.cwd())

        if not pages_dir or not pages_dir.exists():
            return None

        # Resolve page image
        return resolve_page_image(pages_dir, page_number)
