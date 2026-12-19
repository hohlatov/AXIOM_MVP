import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, LargeBinary, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class GameProfile(Base):
    """«Моя страница» ученика: ник, девиз, выбранное оформление, заморозки серии. Картинка аватара — в Avatar;
    фото обложки и обоев остаются в браузере ученика (axiom-frontend/lib/photos.ts)."""
    __tablename__ = "game_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    nickname: Mapped[str] = mapped_column(String(24), default="", server_default="")
    motto: Mapped[str] = mapped_column(String(80), default="", server_default="")
    look: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")          # слот → id предмета
    settings: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")      # avatar, wall_dim, wall_blur, widgets
    showcase: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")      # до трёх достижений
    stickers: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")      # до трёх подарков на странице
    freezes: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    frozen_days: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")   # даты, которые закрыла заморозка
    last_level: Mapped[int] = mapped_column(Integer, default=0, server_default="0")       # 0 — ещё не считали
    allow_pranks: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Avatar(Base):
    """Картинка аватара: маленький квадратный JPEG. В базе, а не файлом — попадает в бэкап и удаляется вместе с аккаунтом.
    Отдельно от профиля: профиль читается на каждой странице, картинка — один раз."""
    __tablename__ = "avatars"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    image: Mapped[bytes] = mapped_column(LargeBinary)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CoinEvent(Base):
    """Журнал коинов: начисления (+) и покупки (−). Баланс — сумма. ref — за что именно: уникален для ученика, поэтому
    одна и та же награда не начисляется дважды, а предмет не покупается дважды."""
    __tablename__ = "coin_events"
    __table_args__ = (
        UniqueConstraint("user_id", "ref", name="uq_coin_events_user_ref"),
        Index("ix_coin_events_user_created", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    ref: Mapped[str] = mapped_column(String(200))
    amount: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Gift(Base):
    """Стикер или пакость. user_id — отправитель; получатель появляется, когда друг ввёл одноразовый код.
    Действие пакости — час с claimed_at, только на странице получателя и только если он их разрешил."""
    __tablename__ = "gifts"
    __table_args__ = (UniqueConstraint("user_id", "request_id", name="uq_gifts_user_request"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    request_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))     # повтор покупки при обрыве связи не списывает дважды
    item_id: Mapped[str] = mapped_column(String(40))
    code: Mapped[str] = mapped_column(String(16), unique=True)
    recipient_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    effect_id: Mapped[str | None] = mapped_column(String(40), nullable=True)   # что выпало (у «Чёрного ящика» — одна из семи)
    dismissed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
