"""Test the ORM's `Grid` model."""

import pytest
import sqlalchemy as sa
from sqlalchemy import exc as sa_exc

from velofy import db


class TestSpecialMethods:
    """Test special methods in `Grid`."""

    def test_create_grid(self, grid):
        """Test instantiation of a new `Grid`."""
        assert grid is not None

    def test_text_representation(self, grid):
        """`Grid` has a non-literal text representation."""
        result = repr(grid)

        assert result == f"<Grid: {grid.pixel_area} sqr. km>"


@pytest.mark.db
@pytest.mark.no_cover
class TestConstraints:
    """Test the database constraints defined in `Grid`."""

    def test_insert_into_database(self, db_session, grid):
        """Insert an instance into the (empty) database."""
        assert db_session.scalar(sa.select(sa.func.count()).select_from(db.Grid)) == 0

        db_session.add(grid)
        db_session.commit()

        assert db_session.scalar(sa.select(sa.func.count()).select_from(db.Grid)) == 1

    def test_delete_a_referenced_city(self, db_session, grid):
        """Remove a record that is referenced with a FK."""
        db_session.add(grid)
        db_session.commit()

        # Must delete without ORM as otherwise an UPDATE statement is emitted
        stmt = sa.delete(db.City).where(db.City.id == grid.city.id)

        with pytest.raises(
            sa_exc.IntegrityError,
            match="fk_grids_to_cities_via_city_id",
        ):
            db_session.execute(stmt)

    def test_two_grids_with_identical_side_length(self, db_session, grid):
        """Insert a record that violates a unique constraint."""
        db_session.add(grid)
        db_session.commit()

        # Create a `Grid` with the same `.side_length` in the same `.city`
        another_grid = db.Grid(city=grid.city, side_length=grid.side_length)
        db_session.add(another_grid)

        with pytest.raises(sa_exc.IntegrityError, match="duplicate key value"):
            db_session.commit()

    def test_two_grids_with_identical_side_length_in_different_cities(
        self,
        db_session,
        grid,
        city_data,
    ):
        """Insert two `Grid`s with the same `.side_length` in different `.city`s."""
        db_session.add(grid)
        db_session.commit()

        # Create a `Grid` with the same `.side_length` in another `.city`
        another_city = db.City(**(city_data | {"id": 2, "name": "Lyon"}))
        another_grid = db.Grid(city=another_city, side_length=grid.side_length)
        db_session.add(another_grid)

        db_session.commit()  # no `IntegrityError`

        assert another_grid.id is not None


class TestProperties:
    """Test properties in `Grid`."""

    def test_pixel_area(self, grid):
        """Test `Grid.pixel_area` property."""
        result = grid.pixel_area

        assert result == 1.0


class TestGridification:
    """Test the `Grid.gridify()` constructor."""

    @pytest.fixture
    def addresses_mock(self, mocker, monkeypatch):
        """A `Mock` whose `.return_value` are to be set ...

        ... to the `Address`es that are gridified. The `Address`es are
        all considered `Order.pickup_address`es for some orders.

        This fixture also exists in `tests.forecasts.timify.test_aggregate_orders`.
        """
        mock = mocker.Mock()
        query = mock.scalars.return_value.unique.return_value.all
        monkeypatch.setattr(db, "session", mock)

        return query

    @pytest.mark.no_cover
    def test_no_pixel_without_addresses(self, city, addresses_mock):
        """Without orders, there are no `Pixel`s on the `grid`.

        This test case skips the `for`-loop inside `Grid.gridify()`.
        """
        addresses_mock.return_value = []

        # One `Pixel` would cover the whole `city` if there were orders
        # => `+1` as otherwise there would be a second one in one direction
        side_length = max(city.total_x, city.total_y) + 1

        result = db.Grid.gridify(city=city, side_length=side_length)

        assert isinstance(result, db.Grid)
        assert len(result.pixels) == 0

    def test_one_pixel_with_one_address(self, city, order, addresses_mock):
        """At the very least, there must be one `Pixel` ...

        ... if the `side_length` is greater than both the
        horizontal and vertical distances of the viewport.
        """
        addresses_mock.return_value = [order.pickup_address]

        # `+1` as otherwise there would be a second pixel in one direction
        side_length = max(city.total_x, city.total_y) + 1

        result = db.Grid.gridify(city=city, side_length=side_length)

        assert isinstance(result, db.Grid)
        assert len(result.pixels) == 1
        assert len(result.pixels[0].addresses) == 1

    def test_one_pixel_with_two_addresses(self, city, make_order, addresses_mock):
        """At the very least, there must be one `Pixel` ...

        ... if the `side_length` is greater than both the
        horizontal and vertical distances of the viewport.

        This test case is necessary as `test_one_pixel_with_one_address`
        does not have to re-use an already created `Pixel` internally.
        """
        orders = [make_order(), make_order()]
        addresses_mock.return_value = [order.pickup_address for order in orders]

        # `+1` as otherwise there would be a second pixel in one direction
        side_length = max(city.total_x, city.total_y) + 1

        result = db.Grid.gridify(city=city, side_length=side_length)

        assert isinstance(result, db.Grid)
        assert len(result.pixels) == 1
        assert len(result.pixels[0].addresses) == 2

    def test_no_pixel_with_one_address_too_far_south(self, city, order, addresses_mock):
        """An `address` outside the `city`'s viewport is discarded."""
        # Move the `address` just below `city.southwest`
        order.pickup_address.latitude = city.southwest.latitude - 0.1
        addresses_mock.return_value = [order.pickup_address]

        # `+1` as otherwise there would be a second pixel in one direction
        side_length = max(city.total_x, city.total_y) + 1

        result = db.Grid.gridify(city=city, side_length=side_length)

        assert isinstance(result, db.Grid)
        assert len(result.pixels) == 0

    @pytest.mark.no_cover
    def test_no_pixel_with_one_address_in_another_utm_zone(
        self,
        city,
        order,
        addresses_mock,
    ):
        """An `address` in another UTM zone is discarded as well."""
        # The UTM bands change at 48 degrees north => "31T" instead of "31U"
        order.pickup_address.latitude = 47.99
        addresses_mock.return_value = [order.pickup_address]

        # `+1` as otherwise there would be a second pixel in one direction
        side_length = max(city.total_x, city.total_y) + 1

        result = db.Grid.gridify(city=city, side_length=side_length)

        assert isinstance(result, db.Grid)
        assert len(result.pixels) == 0

    @pytest.mark.no_cover
    def test_no_pixel_with_one_address_too_far_west(self, city, order, addresses_mock):
        """An `address` outside the `city`'s viewport is discarded.

        This test is a logical sibling to
        `test_no_pixel_with_one_address_too_far_south` and therefore redundant.
        """
        # Move the `address` just left to `city.southwest`
        order.pickup_address.longitude = city.southwest.longitude - 0.1
        addresses_mock.return_value = [order.pickup_address]

        # `+1` as otherwise there would be a second pixel in one direction
        side_length = max(city.total_x, city.total_y) + 1

        result = db.Grid.gridify(city=city, side_length=side_length)

        assert isinstance(result, db.Grid)
        assert len(result.pixels) == 0

    @pytest.mark.no_cover
    def test_two_pixels_with_two_addresses(self, city, make_address, addresses_mock):
        """Two `Address`es in distinct `Pixel`s.

        This test is more of a sanity check.
        """
        # Create two `Address`es in distinct `Pixel`s
        addresses_mock.return_value = [
            # One `Address` in the lower-left `Pixel`, ...
            make_address(latitude=48.8357377, longitude=2.2517412),
            # ... and another one in the upper-right one
            make_address(latitude=48.8898312, longitude=2.4357622),
        ]

        side_length = max(city.total_x // 2, city.total_y // 2) + 1

        # By assumption of the test data
        n_pixels_x = (city.total_x // side_length) + 1
        n_pixels_y = (city.total_y // side_length) + 1
        assert n_pixels_x * n_pixels_y == 4

        # Create a `Grid` with at most four `Pixel`s
        result = db.Grid.gridify(city=city, side_length=side_length)

        assert isinstance(result, db.Grid)
        assert len(result.pixels) == 2

    @pytest.mark.db
    @pytest.mark.no_cover
    @pytest.mark.parametrize("side_length", [250, 500, 1_000, 2_000, 4_000, 8_000])
    def test_make_random_grids(
        self,
        db_session,
        city,
        make_address,
        make_restaurant,
        make_order,
        side_length,
    ):
        """With 100 random `Address`es, a grid must have ...

        ... between 1 and a deterministic upper bound of `Pixel`s.

        This test creates confidence that the created `Grid`
        adheres to the database constraints.
        """
        addresses = [make_address() for _ in range(100)]
        restaurants = [make_restaurant(address=address) for address in addresses]
        orders = [make_order(restaurant=restaurant) for restaurant in restaurants]
        db_session.add_all(orders)

        n_pixels_x = (city.total_x // side_length) + 1
        n_pixels_y = (city.total_y // side_length) + 1

        result = db.Grid.gridify(city=city, side_length=side_length)

        assert isinstance(result, db.Grid)
        assert 1 <= len(result.pixels) <= n_pixels_x * n_pixels_y

        # Sanity checks for `Pixel.southwest` and `Pixel.northeast`
        for pixel in result.pixels:
            assert abs(pixel.southwest.x - pixel.n_x * side_length) < 2
            assert abs(pixel.southwest.y - pixel.n_y * side_length) < 2
            assert abs(pixel.northeast.x - (pixel.n_x + 1) * side_length) < 2
            assert abs(pixel.northeast.y - (pixel.n_y + 1) * side_length) < 2

        db_session.add(result)
        db_session.commit()
