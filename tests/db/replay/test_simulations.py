"""Test the ORM's `ReplaySimulation` model."""

import pytest
import sqlalchemy as sa
from sqlalchemy import exc as sa_exc

from velofy import db


class TestSpecialMethods:
    """Test special methods in `ReplaySimulation`."""

    def test_create_simulation(self, simulation):
        """Test instantiation of a new `ReplaySimulation`."""
        assert simulation is not None

    def test_text_representation(self, simulation):
        """`ReplaySimulation` has a non-literal text representation."""
        result = repr(simulation)

        assert result.startswith("<ReplaySimulation(")
        assert f"city #{simulation.city_id}" in result
        assert simulation.strategy in result


@pytest.mark.db
@pytest.mark.no_cover
class TestConstraints:
    """Test the database constraints defined in `ReplaySimulation`."""

    def test_insert_into_database(self, db_session, simulation):
        """Insert an instance into the (empty) database."""
        assert (
            db_session.scalar(
                sa.select(sa.func.count()).select_from(db.ReplaySimulation),
            )
            == 0
        )

        db_session.add(simulation)
        db_session.commit()

        assert (
            db_session.scalar(
                sa.select(sa.func.count()).select_from(db.ReplaySimulation),
            )
            == 1
        )

    def test_negative_run(self, db_session, simulation):
        """Insert an instance with invalid data."""
        simulation.run = -1
        db_session.add(simulation)

        with pytest.raises(sa_exc.IntegrityError, match="run_is_a_count"):
            db_session.commit()
