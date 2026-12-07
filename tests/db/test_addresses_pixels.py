"""Test the ORM's `AddressPixelAssociation` model.

Only `TestHybrids` counts towards the coverage.
Importing `velofy.db` already runs the model's definition.
Its `hybrid`s are the only code that needs a test to run.
"""

import pytest
import sqlalchemy as sa
from sqlalchemy import exc as sa_exc

from velofy import db


@pytest.fixture
def assoc(address, pixel):
    """An association between `address` and `pixel`."""
    return db.AddressPixelAssociation(address=address, pixel=pixel)


@pytest.mark.no_cover
class TestSpecialMethods:
    """Test special methods in `AddressPixelAssociation`."""

    def test_create_an_address_pixel_association(self, assoc):
        """Test instantiation of a new `AddressPixelAssociation`."""
        assert assoc is not None


@pytest.mark.db
@pytest.mark.no_cover
class TestConstraints:
    """Test the database constraints defined in `AddressPixelAssociation`.

    The foreign keys to `City` and `Grid` are tested via INSERT and not
    DELETE statements as the latter would already fail because of foreign
    keys defined in `Address` and `Pixel`.
    """

    def test_insert_into_database(self, db_session, assoc):
        """Insert an instance into the (empty) database."""
        assert (
            db_session.scalar(
                sa.select(sa.func.count()).select_from(db.AddressPixelAssociation),
            )
            == 0
        )

        db_session.add(assoc)
        db_session.commit()

        assert (
            db_session.scalar(
                sa.select(sa.func.count()).select_from(db.AddressPixelAssociation),
            )
            == 1
        )

    def test_delete_a_referenced_address(self, db_session, assoc):
        """Remove a record that is referenced with a FK."""
        db_session.add(assoc)
        db_session.commit()

        # Must delete without ORM as otherwise an UPDATE statement is emitted
        stmt = sa.delete(db.Address).where(db.Address.id == assoc.address.id)

        with pytest.raises(
            sa_exc.IntegrityError,
            match="fk_addresses_pixels_to_addresses_via_address_id_city_id",
        ):
            db_session.execute(stmt)

    def test_reference_an_invalid_city(self, db_session, address, pixel):
        """Insert a record with an invalid foreign key."""
        db_session.add(address)
        db_session.add(pixel)
        db_session.commit()

        # Must insert without ORM as otherwise `sqlalchemy` figures out
        # that something is wrong before any query is sent to the database
        stmt = sa.insert(db.AddressPixelAssociation.__table__).values(
            address_id=address.id,
            city_id=999,
            grid_id=pixel.grid.id,
            pixel_id=pixel.id,
        )

        with pytest.raises(
            sa_exc.IntegrityError,
            match="fk_addresses_pixels_to_addresses_via_address_id_city_id",
        ):
            db_session.execute(stmt)

    def test_reference_an_invalid_grid(self, db_session, address, pixel):
        """Insert a record with an invalid foreign key."""
        db_session.add(address)
        db_session.add(pixel)
        db_session.commit()

        # Must insert without ORM as otherwise `sqlalchemy` figures out
        # that something is wrong before any query is sent to the database
        stmt = sa.insert(db.AddressPixelAssociation.__table__).values(
            address_id=address.id,
            city_id=address.city.id,
            grid_id=999,
            pixel_id=pixel.id,
        )

        with pytest.raises(
            sa_exc.IntegrityError,
            match="fk_addresses_pixels_to_grids_via_grid_id_city_id",
        ):
            db_session.execute(stmt)

    def test_delete_a_referenced_pixel(self, db_session, assoc):
        """Remove a record that is referenced with a FK."""
        db_session.add(assoc)
        db_session.commit()

        # Must delete without ORM as otherwise an UPDATE statement is emitted
        stmt = sa.delete(db.Pixel).where(db.Pixel.id == assoc.pixel.id)

        with pytest.raises(
            sa_exc.IntegrityError,
            match="fk_addresses_pixels_to_pixels_via_pixel_id_grid_id",
        ):
            db_session.execute(stmt)

    def test_put_an_address_on_a_grid_twice(self, db_session, address, assoc, pixel):
        """Insert a record that violates a unique constraint."""
        db_session.add(assoc)
        db_session.commit()

        # Create a neighboring `Pixel` and put the same `address` as in `pixel` in it
        neighbor = db.Pixel(grid=pixel.grid, n_x=pixel.n_x, n_y=pixel.n_y + 1)
        another_assoc = db.AddressPixelAssociation(address=address, pixel=neighbor)

        db_session.add(another_assoc)

        with pytest.raises(sa_exc.IntegrityError, match="duplicate key value"):
            db_session.commit()


@pytest.mark.db
class TestHybrids:
    """Test the read-only `hybrid`s in the `AddressPixelAssociation`."""

    def test_city_id_is_copied_from_the_address(self, db_session, assoc):
        """Read `.city_id` on an instance.

        `sqlalchemy` copies it from the `.address` when flushing.
        """
        db_session.add(assoc)
        db_session.commit()

        assert assoc.city_id == assoc.address.city.id

    def test_grid_id_is_copied_from_the_pixel(self, db_session, assoc):
        """Read `.grid_id` on an instance.

        `sqlalchemy` copies it from the `.pixel` when flushing.
        """
        db_session.add(assoc)
        db_session.commit()

        assert assoc.grid_id == assoc.pixel.grid.id

    @pytest.mark.parametrize("attribute", ["city_id", "grid_id"])
    def test_cannot_be_set(self, assoc, attribute):
        """Set a `hybrid` on an instance.

        Without a setter, this raises an `AttributeError`.
        """
        with pytest.raises(AttributeError):
            setattr(assoc, attribute, 1)

    def test_filter_by_city_id(self, db_session, assoc):
        """Use `.city_id` in a query.

        On the class, `._city_id_expression()` provides the column.
        """
        db_session.add(assoc)
        db_session.commit()

        results = db_session.scalars(
            sa.select(db.AddressPixelAssociation).where(
                db.AddressPixelAssociation.city_id == assoc.address.city.id,
            ),
        ).all()

        assert assoc in results
