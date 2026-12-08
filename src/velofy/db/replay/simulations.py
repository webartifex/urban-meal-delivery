"""Provide the ORM's `ReplaySimulation` model."""

import sqlalchemy as sa
from sqlalchemy import orm

from velofy import db
from velofy.db import meta


class ReplaySimulation(meta.Base):
    """A simulation of the platform's routing given a strategy ...

    ... for the orders as they arrived in reality.
    """

    __tablename__ = "replay_simulations"

    # == Columns ==

    id: orm.Mapped[int] = orm.mapped_column(
        sa.Integer,
        autoincrement=True,  # because `velofy` creates the rows
    )

    city_id: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
    )

    strategy: orm.Mapped[str] = orm.mapped_column(
        sa.Unicode(length=100),
    )

    # `.run` may be used as random seed
    run: orm.Mapped[int] = orm.mapped_column(
        sa.SmallInteger,
    )

    # == Constraints ==

    __table_args__ = (
        sa.PrimaryKeyConstraint(
            "id",
        ),
        # -- Unique constraints --
        # Each replay of a `.strategy` in a `.city` has its own `.run`
        sa.UniqueConstraint(
            "city_id",
            "strategy",
            "run",
        ),
        # -- Foreign keys --
        # All `RESTRICT` as data of finished stages must never change through cascades
        sa.ForeignKeyConstraint(
            ["city_id"],
            ["cities.id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        # -- Check constraints --
        sa.CheckConstraint(
            "0 <= run",
            name="run_is_a_count",
        ),
        # -- Indexes --
        sa.Index(
            "ix_replay_simulations_on_city_id",
            "city_id",
            postgresql_using="btree",
        ),
        sa.Index(
            "ix_replay_simulations_on_strategy",
            "strategy",
            postgresql_using="btree",
        ),
    )

    # == Relationships ==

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
