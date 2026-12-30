"""Organization institution type inference and list payload."""

from __future__ import annotations

from types import SimpleNamespace
from typing import cast

from models.domain.auth import Organization
from utils.auth.org_institution_type import (
    infer_institution_type_from_text,
    org_institution_type_list_fields,
    resolve_org_institution_type,
)


def _org(**fields: object) -> Organization:
    """Detached organization stand-in."""
    defaults: dict[str, object] = {
        "name": "示范学校",
        "display_name": None,
        "institution_type": None,
    }
    defaults.update(fields)
    return cast(Organization, SimpleNamespace(**defaults))


def test_infer_institution_type_from_school_name() -> None:
    """Names that contain a catalog label are classified without a saved type."""
    assert infer_institution_type_from_text("杭州市学军小学") == "primary"
    assert infer_institution_type_from_text("深圳实验初中") == "junior"
    assert infer_institution_type_from_text("北京第四中学高中部") == "senior"
    assert infer_institution_type_from_text("九年一贯制学校") == "nine_year"
    assert infer_institution_type_from_text("市完全中学") == "complete_secondary"
    assert infer_institution_type_from_text("十二年一贯制学校") == "twelve_year"
    assert infer_institution_type_from_text("喀什市教育局") == "regional"
    assert infer_institution_type_from_text("省教育科学研究院") == "research"


def test_longer_school_labels_win_over_stage_words() -> None:
    """A nine-year school is not classified as a primary or junior school."""
    assert infer_institution_type_from_text("九年一贯制小学初中") == "nine_year"


def test_saved_institution_type_wins_over_name() -> None:
    """An admin-picked type is kept even when the name mentions another type."""
    org = _org(name="某某小学", institution_type="research")
    resolved, inferred = resolve_org_institution_type(org)
    assert resolved == "research"
    assert inferred is False


def test_list_fields_infer_when_type_empty() -> None:
    """List payload exposes an inferred institution type."""
    payload = org_institution_type_list_fields(_org(name="喀什地区第一小学"))
    assert payload["institution_type"] == "primary"
    assert payload["institution_type_inferred"] is True
    assert payload["institution_type_saved"] is None
