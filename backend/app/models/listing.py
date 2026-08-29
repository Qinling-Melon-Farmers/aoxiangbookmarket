from sqlalchemy import ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class Listing(TimestampMixin, Base):
    __tablename__ = "listings"
    __table_args__ = (
        Index("ix_listings_status_created", "status", "created_at"),
        Index("ix_listings_textbook_status", "textbook_id", "status"),
        Index("ix_listings_college_status", "college_id", "status"),
        Index("ix_listings_price_fen", "price_fen"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    seller_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    textbook_id: Mapped[int] = mapped_column(ForeignKey("textbooks.id"))
    course_id: Mapped[int | None] = mapped_column(ForeignKey("courses.id"), nullable=True)
    # 冗余学院字段便于按学院筛选；默认取卖家所在学院
    college_id: Mapped[int | None] = mapped_column(ForeignKey("colleges.id"), nullable=True)
    price_fen: Mapped[int] = mapped_column(Integer)  # 单位：分
    condition: Mapped[str] = mapped_column(String(16))  # 全新/九成新/八成新及以下
    delivery: Mapped[str] = mapped_column(String(16), default="买家自取")
    handoff_location: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="在售", index=True)
    views: Mapped[int] = mapped_column(Integer, default=0)

    seller = relationship("User", lazy="selectin")
    textbook = relationship("Textbook", lazy="selectin")
    course = relationship("Course", lazy="selectin")
    college = relationship("College", lazy="selectin")
    images = relationship("ListingImage", lazy="selectin", order_by="ListingImage.sort")


class ListingImage(TimestampMixin, Base):
    __tablename__ = "listing_images"
    __table_args__ = (
        UniqueConstraint("listing_id", "sort", name="uq_listing_images_listing_sort"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(
        ForeignKey("listings.id", ondelete="CASCADE"), index=True
    )
    # 相对 upload_dir 的路径，如 /uploads/listings/1/xxx.jpg
    path: Mapped[str] = mapped_column(String(255))
    sort: Mapped[int] = mapped_column(Integer, default=0)
