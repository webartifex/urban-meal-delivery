"""Provide the ORM's `ReplaySimulation` model for the replay simulations."""

import sqlalchemy as sa
from sqlalchemy import orm

from velofy import db
from velofy.db import meta


class ReplaySimulation(meta.Base):
    """A simulation of the platform's routing given a strategy ...

    ... for the orders as they arrived in reality.
    """

    __tablename__ = "replay_simulations"

    # Columns
    id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
        primary_key=True,
        autoincrement=True,  # because `velofy` creates the rows
    )
    city_id: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
        nullable=False,
        index=True,
    )
    strategy: orm.Mapped[str] = orm.mapped_column(
        sa.Unicode(length=100),
        nullable=False,
        index=True,
    )
    # `.run` may be used as random seed
    run: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
        nullable=False,
    )

    # Constraints
    __table_args__ = (
        # All foreign keys `RESTRICT`
        # because data of finished stages must never change through cascades
        sa.ForeignKeyConstraint(
            ["city_id"],
            ["cities.id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        # A `.strategy` can be replayed several times per `.city`
        sa.UniqueConstraint("city_id", "strategy", "run"),
        sa.CheckConstraint("run >= 0", name="run_is_a_count"),
    )

    # Relationships
    city: orm.Mapped[db.City] = orm.relationship(
        "City",
        back_populates="replays",
    )
    orders: orm.Mapped[list[db.ReplayedOrder]] = orm.relationship(
        "ReplayedOrder",
        back_populates="simulation",
    )

    def __repr__(self) -> str:
        cls = self.__class__.__name__
        return f"<{cls}({self.strategy} #{self.run} in city #{self.city_id})>"
