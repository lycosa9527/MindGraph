"""
Market router helpers.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from fastapi import HTTPException, status

from config.settings import config


def markets_payments_enabled() -> bool:
    """Catalog/checkout APIs serve Markets and thinking-coin Alipay packs."""
    return bool(config.FEATURE_MARKETS or config.FEATURE_THINKING_COINS)


def require_markets_enabled() -> None:
    """Raise 404 unless Markets or thinking-coin checkout is enabled."""
    if not markets_payments_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
