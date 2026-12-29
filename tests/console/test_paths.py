"""Integration test for the `velofy.console.paths` module."""

import datetime as dt

import pytest
import requests

from velofy import db
from velofy.console import paths


@pytest.fixture
def make_path(db_session, make_address):
    """Factory to create a `GooglePath` without data from Google Maps."""

    def func():
        first, second = make_address(), make_address()
        db_session.add_all((first, second))
        db_session.commit()
        first, second = sorted((first, second), key=lambda address: address.id)

        path = db.GooglePath(
            first_address=first, second_address=second, air_distance=100
        )
        db_session.add(path)
        db_session.commit()

        return path

    return func


@pytest.fixture
def synced(monkeypatch):
    """Patch out `GooglePath.sync_with_google_maps()` and record the calls."""
    calls = []

    def sync(self):
        calls.append(self)

    monkeypatch.setattr(db.GooglePath, "sync_with_google_maps", sync)

    return calls


@pytest.mark.db
@pytest.mark.usefixtures("db_session")
class TestSyncPaths:
    """Test the `sync-paths` command."""

    def test_nothing_to_fetch(self, cli, synced):
        """Without `GooglePath`s, there is no prompt and no call."""
        result = cli.invoke(paths.sync_paths)

        assert result.exit_code == 0
        assert "0 paths" in result.output
        assert not synced

    def test_fetch_only_paths_without_data(self, cli, make_path, synced):
        """`GooglePath`s with data from Google Maps are skipped."""
        path = make_path()
        another_path = make_path()
        another_path.bicycle_distance = 150
        another_path.bicycle_duration = 60
        another_path._directions = [[48.8, 2.3], [48.9, 2.4]]
        another_path.fetched_at = dt.datetime(2026, 12, 1, 12, 0)

        result = cli.invoke(paths.sync_paths, ["--yes"])

        assert result.exit_code == 0
        assert synced == [path]

    def test_declined_prompt(self, cli, make_path, synced):
        """Declining the prompt makes no calls."""
        make_path()

        result = cli.invoke(paths.sync_paths, input="n\n")

        assert result.exit_code == 1
        assert not synced

    def test_failed_path(self, cli, make_path, monkeypatch):
        """A failure is reported, and the command exits with an error."""
        make_path()

        def sync(_self):
            msg = "Google Maps found no route"
            raise RuntimeError(msg)

        monkeypatch.setattr(db.GooglePath, "sync_with_google_maps", sync)

        result = cli.invoke(paths.sync_paths, ["--yes"])

        assert result.exit_code == 1
        assert "no route" in result.output
        assert "1 paths failed" in result.output

    def test_stop_when_the_quota_is_exceeded(self, cli, make_path, monkeypatch):
        """All further calls would fail as well, so there are none."""
        make_path()
        make_path()
        calls = []

        def sync(self):
            calls.append(self)
            response = requests.Response()
            response.status_code = requests.codes.too_many_requests
            response._content = b"Quota exceeded"
            raise requests.HTTPError(response=response)

        monkeypatch.setattr(db.GooglePath, "sync_with_google_maps", sync)

        result = cli.invoke(paths.sync_paths, ["--yes"])

        assert result.exit_code == 1
        assert "Quota exceeded" in result.output
        assert "Fetched 0 paths" in result.output
        assert len(calls) == 1
