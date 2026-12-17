"""Offline agreement events, checkout intents, and atomic entitlement grants."""

from collections.abc import Iterator
from datetime import datetime
from unittest.mock import AsyncMock, Mock, patch

import pytest
from alipay.aop.api.exception.Exception import RequestException, ResponseException
from sqlalchemy import create_engine, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from models.domain.auth import User
from models.domain.markets import MarketEntitlement, MarketListing, MarketSubscription
from repositories.markets_repo import MarketSubscriptionRepository
from services.markets import agreement_notify_process, alipay_agreement_sign, alipay_agreement_unsign
from services.markets.agreement_notify_process import apply_agreement_notify
from services.markets.alipay_agreement_sign import build_agreement_sign_form_html
from services.markets.alipay_agreement_unsign import unsign_agreement
from services.markets.alipay_settings import AlipayEnvConfig
from services.markets.entitlement_service import entitlement_expires_from_listing, grant_or_extend_entitlement
from services.markets.subscription_service import get_or_create_subscription_intent

_CONFIG = AlipayEnvConfig(
    app_id="app",
    app_private_key="unused",
    alipay_public_key="unused",
    sandbox=True,
    notify_base_url="https://example.com",
    sign_scene="INDUSTRY|DIGITAL_MEDIA",
    personal_product_code="CYCLE_PAY_AUTH_P",
)
_SIGN = {
    "app_id": _CONFIG.app_id,
    "notify_type": "dut_user_sign",
    "external_agreement_no": "intent-1",
    "agreement_no": "agreement-1",
    "status": "NORMAL",
}
_UNSIGN = {**_SIGN, "notify_type": "dut_user_unsign", "status": "UNSIGN"}


@pytest.fixture(name="store")
def _local_store() -> Iterator[Session]:
    """Exercise ORM updates and conflict handling in memory, without live infrastructure."""
    engine = create_engine("sqlite://")
    # Importing the API registers a process-wide PostgreSQL transaction listener.
    with engine.connect() as connection:
        driver = connection.connection.driver_connection
        assert driver is not None
        driver.create_function("set_config", 3, lambda _key, value, _local: value)
    metadata = MarketSubscription.metadata
    metadata.create_all(
        engine, tables=[metadata.tables[model.__tablename__] for model in (MarketSubscription, MarketEntitlement)]
    )
    with Session(engine, expire_on_commit=False) as session:
        yield session
    engine.dispose()


@pytest.fixture(name="db")
def _async_store(store: Session, monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    """Feed already-verified notifications into a local session; never contact Alipay."""
    monkeypatch.setattr(agreement_notify_process, "verify_async_notify", Mock(return_value=True))
    monkeypatch.setattr(agreement_notify_process, "unsign_agreement", Mock())
    session = AsyncMock(spec=AsyncSession)
    session.execute.side_effect = store.execute
    session.scalars.side_effect = store.scalars
    session.commit.side_effect = store.commit
    return session


@pytest.fixture(name="intent")
def _pending_intent(store: Session) -> MarketSubscription:
    """An unpaid, unsigned subscription awaiting agreement confirmation."""
    sub = MarketSubscription(id=1, user_id=2, listing_id=3, status="pending", external_agreement_no="intent-1")
    store.add(sub)
    store.commit()
    return sub


@pytest.mark.asyncio
async def test_sign_only_binds_and_cannot_extend_a_paid_period(
    db: AsyncMock, store: Session, intent: MarketSubscription
) -> None:
    """No free first period; repeated signing does not change a subsequent payment."""
    assert await apply_agreement_notify(db, _SIGN, _CONFIG) == "success"
    assert intent.status == "pending" and intent.alipay_agreement_id == "agreement-1"
    assert intent.started_at is None and intent.current_period_end is None
    assert store.scalar(select(MarketEntitlement.id)) is None
    lock_query = db.scalars.call_args.args[0]
    assert "FOR UPDATE" in str(lock_query.compile(dialect=postgresql.dialect()))

    intent.status = "past_due"
    intent.current_period_end = datetime(2026, 1, 1)
    store.commit()
    assert await apply_agreement_notify(db, _SIGN, _CONFIG) == "success"
    assert intent.status == "past_due" and intent.current_period_end == datetime(2026, 1, 1)
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_unsign_is_terminal_even_if_sign_arrives_later(
    db: AsyncMock, store: Session, intent: MarketSubscription
) -> None:
    """Keep paid expiry and the first cancellation timestamp across retries."""
    intent.status = "active"
    intent.current_period_end = datetime(2027, 1, 31)
    store.commit()
    assert await apply_agreement_notify(db, _UNSIGN, _CONFIG) == "success"
    cancelled = intent.cancelled_at
    assert cancelled is not None
    assert await apply_agreement_notify(db, _UNSIGN, _CONFIG) == "success"
    assert await apply_agreement_notify(db, _SIGN, _CONFIG) == "success"
    assert intent.status == "cancelled" and intent.cancelled_at == cancelled
    assert intent.current_period_end == datetime(2027, 1, 31)
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_late_sign_after_local_cancel_retries_remote_unsign_only_until_confirmed(
    db: AsyncMock, store: Session, intent: MarketSubscription
) -> None:
    """Do not leave a live mandate when a form completes after a local cancellation."""
    intent.status = "cancelled"
    intent.cancelled_at = datetime(2026, 2, 1)
    store.commit()
    with patch.object(agreement_notify_process, "unsign_agreement", side_effect=[RuntimeError(), None]) as unsign:
        assert await apply_agreement_notify(db, _SIGN, _CONFIG) == "fail"
        assert intent.alipay_agreement_id is None
        db.commit.assert_not_awaited()
        assert await apply_agreement_notify(db, _SIGN, _CONFIG) == "success"
        assert await apply_agreement_notify(db, _SIGN, _CONFIG) == "success"
        assert unsign.call_count == 2
        unsign.assert_called_with(cfg=_CONFIG, agreement_no="agreement-1")
    assert intent.status == "cancelled" and intent.cancelled_at == datetime(2026, 2, 1)
    assert intent.alipay_agreement_id == "agreement-1"


@pytest.mark.asyncio
async def test_agreement_identifiers_must_resolve_to_one_subscription(
    db: AsyncMock, store: Session, intent: MarketSubscription
) -> None:
    """Reject mismatched references rather than silently rebinding or cancelling."""
    intent.alipay_agreement_id = "agreement-1"
    other = MarketSubscription(
        id=2, user_id=4, listing_id=3, external_agreement_no="intent-2", alipay_agreement_id="agreement-2"
    )
    store.add(other)
    store.commit()
    for notice in (_SIGN, _UNSIGN):
        for agreement in ("agreement-2", "unknown"):
            assert await apply_agreement_notify(db, {**notice, "agreement_no": agreement}, _CONFIG) == "fail"
        assert await apply_agreement_notify(db, {**notice, "external_agreement_no": "unknown"}, _CONFIG) == "fail"
    db.commit.assert_not_awaited()
    assert intent.status == other.status == "pending"


@pytest.mark.asyncio
async def test_intent_locks_before_lookup_and_reuses_open_reference() -> None:
    """The parent row serializes first writers even when no intent exists yet."""
    db = AsyncMock(spec=AsyncSession)
    db.execute.return_value = Mock()
    user = User(id=7)
    listing = MarketListing(id=3)
    with patch.object(MarketSubscriptionRepository, "get_open_for_user_listing", return_value=None) as lookup:
        first = await get_or_create_subscription_intent(db, user=user, listing=listing)
        lock_query = db.execute.call_args.args[0]
        assert "FOR NO KEY UPDATE" in str(lock_query.compile(dialect=postgresql.dialect()))
        assert first.external_agreement_no and first.status == "pending"
        lookup.return_value = first
        assert await get_or_create_subscription_intent(db, user=user, listing=listing) is first
    db.add.assert_called_once_with(first)
    db.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_entitlements_are_monotonic_and_perpetual_access_is_never_downgraded(db: AsyncMock) -> None:
    """Exercise the actual upsert, including repeated and out-of-order grants."""
    start = datetime(2026, 1, 1)
    end = datetime(2026, 2, 1)
    for order_id, expires, expected_id, expected_end in (
        (1, start, 1, start),
        (2, end, 2, end),
        (1, start, 2, end),
        (2, end, 2, end),
        (3, None, 3, None),
        (4, end, 3, None),
    ):
        row = await grant_or_extend_entitlement(
            db, user_id=2, listing_id=3, expires_at=expires, order_id=order_id, subscription_id=1 if expires else None
        )
        assert (row.id, row.order_id, row.expires_at) == (1, expected_id, expected_end)
        assert row.subscription_id == (1 if expected_end else None)
    with pytest.raises(ValueError, match="finite"):
        await grant_or_extend_entitlement(db, user_id=2, listing_id=3, subscription_id=1, expires_at=None)
    db.commit.assert_not_awaited()


@pytest.mark.parametrize("days", [False, True, -1, "0", "not a duration", 10**12])
def test_malformed_access_days_do_not_grant_lifetime_access(days: object) -> None:
    """An invalid limited-access SKU must not become a perpetual purchase."""
    with pytest.raises(ValueError, match="access_days"):
        entitlement_expires_from_listing(MarketListing(extra_json={"access_days": days}), paid_at=datetime(2026, 1, 1))


@pytest.mark.parametrize(
    "response",
    [None, "", "bad data", "[]", {}, {"error_response": {"code": "10000"}}, {"code": "40004", "msg": "10000"}],
)
def test_unsign_demands_explicit_success(response: object) -> None:
    """Code-like substrings and malformed responses are not confirmations."""
    with patch.object(alipay_agreement_unsign, "build_alipay_client") as client:
        client.return_value.execute.return_value = response
        with pytest.raises(RuntimeError):
            unsign_agreement(cfg=_CONFIG, agreement_no="agreement-1")


def test_unsign_success_and_gateway_exceptions() -> None:
    """Accept SDK inner JSON and wrapped successes; normalize transport failures."""
    with patch.object(alipay_agreement_unsign, "build_alipay_client") as client:
        client.return_value.execute.side_effect = [
            '{"code":"10000"}',
            {"alipay_user_agreement_unsign_response": {"code": "10000"}},
            ResponseException("gateway detail"),
            TimeoutError(),
        ]
        for _ in range(2):
            unsign_agreement(cfg=_CONFIG, agreement_no="agreement-1")
        for _ in range(2):
            with pytest.raises(RuntimeError, match="^Alipay agreement cancellation failed$"):
                unsign_agreement(cfg=_CONFIG, agreement_no="agreement-1")


def test_sign_form_rejects_bound_agreements_and_normalizes_sdk_errors(intent: MarketSubscription) -> None:
    """Only an unsigned plan can issue a form; SDK failures have a stable public error."""
    listing = MarketListing(
        id=3,
        listing_kind="subscription_plan",
        currency="CNY",
        is_active=True,
        price_minor=1990,
        extra_json={"interval": "year"},
    )

    def form() -> str:
        return build_agreement_sign_form_html(
            cfg=_CONFIG,
            subscription=intent,
            listing=listing,
            external_logon_id="user",
            notify_url="https://example.com/notify",
            return_url=None,
        )

    with (
        patch.object(alipay_agreement_sign, "build_alipay_client") as client,
        patch.object(alipay_agreement_sign, "utc_now_naive", return_value=datetime(2026, 12, 28, 1)),
    ):
        page = client.return_value.page_execute
        page.side_effect = ["<form></form>", RequestException("sdk detail"), None]
        assert form() == "<form></form>"
        rule = page.call_args.args[0].biz_model.period_rule_params
        assert (rule.period_type, rule.period, rule.single_amount) == ("MONTH", 12, "19.90")
        assert rule.execute_time == "2027-01-01"
        for _ in range(2):
            with pytest.raises(RuntimeError):
                form()
        intent.alipay_agreement_id = "agreement-1"
        with pytest.raises(ValueError, match="not signable"):
            form()
        assert page.call_count == 3
