"""Provide the ORM's `Courier` model."""

import datetime as dt

import sqlalchemy as sa
from sqlalchemy import orm
from sqlalchemy.dialects import postgresql as psql

from velofy import db
from velofy.db import meta


class Courier(meta.Base):
    """A courier working for the platform."""

    __tablename__ = "couriers"

    # == Columns ==

    id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
        autoincrement=False,  # because the IDs come from the original data
    )

    created_at: orm.Mapped[dt.datetime] = orm.mapped_column(
        sa.DateTime,
    )

    vehicle: orm.Mapped[str] = orm.mapped_column(
        sa.Unicode(length=10),
    )

    # The "speed" is measured in km/h,
    # and the column keeps its name from the original data
    historic_speed: orm.Mapped[float] = orm.mapped_column(
        "speed",
        psql.DOUBLE_PRECISION,
    )

    # The capacity of the courier's bag is measured in liters
    capacity: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
    )

    # The pay is measured in cents
    pay_per_hour: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
    )

    # The pay is measured in cents
    pay_per_order: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
    )

    # == Constraints ==

    __table_args__ = (
        sa.PrimaryKeyConstraint(
            "id",
        ),
        # -- Check constraints --
        sa.CheckConstraint(
            """
            vehicle IN (
                'bicycle',
                'motorcycle'
            )
            """,
            name="available_vehicle_types",
        ),
        sa.CheckConstraint(
            """
            0 <= speed
            AND
            speed <= 30
            """,
            name="realistic_speed",
        ),
        sa.CheckConstraint(
            """
            0 <= capacity
            AND
            capacity <= 200
            """,
            name="capacity_under_200_liters",
        ),
        sa.CheckConstraint(
            """
            0 <= pay_per_hour
            AND
            pay_per_hour <= 1500
            """,
            name="realistic_pay_per_hour",
        ),
        sa.CheckConstraint(
            """
            0 <= pay_per_order
            AND
            pay_per_order <= 650
            """,
            name="realistic_pay_per_order",
        ),
    )

    # == Relationships ==

    orders: orm.Mapped[list[db.Order]] = orm.relationship(
        "Order",
        back_populates="courier",
    )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}(#{self.id})>"
