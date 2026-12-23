from sqlalchemy import CheckConstraint, Float, ForeignKey, Index, String, Text, func
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Restaurant(Base):
    __tablename__ = "restaurants"

    id: Mapped[str] = mapped_column(String(4), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    city: Mapped[str] = mapped_column(Text)
    cuisine: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(
        Text, deferred=True, deferred_raiseload=True
    )
    lat: Mapped[float] = mapped_column(Float(53))
    lng: Mapped[float] = mapped_column(Float(53))
    rating: Mapped[float] = mapped_column(Float(53))
    open_hours: Mapped[str] = mapped_column(Text)
    is_open: Mapped[bool]
    price_band: Mapped[int]

    dishes: Mapped[list["Dish"]] = relationship(
        back_populates="restaurant", lazy="raise"
    )

    __table_args__ = (
        CheckConstraint("id ~ '^R[0-9]{3}$'", name="ck_restaurants_id"),
        CheckConstraint("lat BETWEEN -90 AND 90", name="ck_restaurants_lat"),
        CheckConstraint("lng BETWEEN -180 AND 180", name="ck_restaurants_lng"),
        CheckConstraint("rating BETWEEN 0 AND 5", name="ck_restaurants_rating"),
        CheckConstraint("price_band BETWEEN 1 AND 4", name="ck_restaurants_price_band"),
        Index("ix_restaurants_city_cuisine", "city", "cuisine"),
        Index("ix_restaurants_name_lower", func.lower(name)),
    )


class Dish(Base):
    __tablename__ = "dishes"

    id: Mapped[str] = mapped_column(String(5), primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    name: Mapped[str] = mapped_column(Text)
    veg_type: Mapped[str] = mapped_column(Text)
    jain_friendly: Mapped[bool]
    spice_level: Mapped[int]
    allergens: Mapped[list[str]] = mapped_column(ARRAY(Text))
    price: Mapped[int]
    prep_minutes: Mapped[int]
    rating: Mapped[float] = mapped_column(Float(53))

    restaurant: Mapped[Restaurant] = relationship(back_populates="dishes", lazy="raise")

    __table_args__ = (
        CheckConstraint("id ~ '^D[0-9]{4}$'", name="ck_dishes_id"),
        CheckConstraint(
            "veg_type IN ('veg', 'egg', 'nonveg')", name="ck_dishes_veg_type"
        ),
        CheckConstraint(
            "NOT jain_friendly OR veg_type = 'veg'", name="ck_dishes_jain_friendly"
        ),
        CheckConstraint("spice_level BETWEEN 0 AND 5", name="ck_dishes_spice_level"),
        CheckConstraint("price >= 0", name="ck_dishes_price"),
        CheckConstraint("prep_minutes > 0", name="ck_dishes_prep_minutes"),
        CheckConstraint("rating BETWEEN 0 AND 5", name="ck_dishes_rating"),
        Index(
            "ix_dishes_restaurant_diet", "restaurant_id", "veg_type", "jain_friendly"
        ),
        Index("ix_dishes_name_lower", func.lower(name)),
    )
