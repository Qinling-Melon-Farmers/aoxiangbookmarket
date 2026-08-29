"""管理员敏感操作审计模型。"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class AdminAudit(Base):
    """只记录治理动作元数据，不保存账号标识或审核材料位置。"""

    __tablename__ = "admin_audits"
    __table_args__ = (
        Index("ix_admin_audits_actor_created", "actor_user_id", "created_at"),
        Index("ix_admin_audits_action_created", "action", "created_at"),
        Index(
            "ix_admin_audits_target_created",
            "target_type",
            "target_id",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    target_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id: Mapped[int] = mapped_column(nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    actor = relationship("User", lazy="selectin")
