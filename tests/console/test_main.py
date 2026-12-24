"""Test the package's top-level `manage` CLI command."""

import logging

import click
import pytest

from velofy.console import main


class TestShowVersion:
    """Test `console.main.show_version()`.

    The function is used as a callback to a click command option.

    `show_version()` prints the name and version of the installed package to
    stdout. The output looks like this: "{pkg_name}, version {version}".

    Development (= non-final) versions are indicated by appending a
    " (development)" to the output.
    """

    @pytest.fixture
    def ctx(self) -> click.Context:
        """Context around the `main.entry_point` Command."""
        return click.Context(main.entry_point)

    def test_no_version(self, capsys, ctx):
        """Test the early exit branch without any output."""
        main.show_version(ctx, _param=click.Option(["--version"]), value=False)

        captured = capsys.readouterr()

        assert captured.out == ""

    def test_final_version(self, capsys, ctx, monkeypatch):
        """For final versions, NO "development" warning is emitted."""
        version = "1.2.3"
        monkeypatch.setattr(main.velofy, "__version__", version)

        with pytest.raises(click.exceptions.Exit):
            main.show_version(ctx, _param=click.Option(["--version"]), value=True)

        captured = capsys.readouterr()

        assert captured.out.endswith(f", version {version}\n")

    def test_develop_version(self, capsys, ctx, monkeypatch):
        """For develop versions, a warning thereof is emitted."""
        version = "1.2.3.dev0"
        monkeypatch.setattr(main.velofy, "__version__", version)

        with pytest.raises(click.exceptions.Exit):
            main.show_version(ctx, _param=click.Option(["--version"]), value=True)

        captured = capsys.readouterr()

        assert captured.out.strip().endswith(f", version {version} (development)")


class TestEntryPoint:
    """Test the `console.main.entry_point` group."""

    def test_show_messages_of_the_package(self, caplog, cli):
        """All commands log the package's messages from level "INFO" on."""
        caplog.set_level(logging.WARNING, logger="velofy")

        # The group itself runs before the command shows its help text
        result = cli.invoke(main.entry_point, ["tactical-forecasts", "--help"])

        assert result.exit_code == 0
        assert logging.getLogger("velofy").level == logging.INFO


class TestHelp:
    """Test the help texts of `manage` and all its commands."""

    @pytest.fixture(params=["manage", *sorted(main.entry_point.commands)])
    def command(self, request) -> click.Command:
        """`manage` and each of its commands once."""
        return main.entry_point.commands.get(request.param, main.entry_point)

    def test_summary(self, command):
        """The summary fits into the list of all commands."""
        assert not command.get_short_help_str().endswith("...")

    def test_no_internals(self, command):
        """The help is for users and not for developers."""
        for term in ("`", "Args:", "Raises:"):
            assert term not in command.help

    def test_options(self, command):
        """All options have a help text without a period at the end."""
        for option in command.get_params(click.Context(command)):
            assert option.help
            assert not option.help.endswith(".")


class TestCLIWithoutCommand:
    """Test the `manage` CLI utility, invoked without any specific command.

    The test cases are integration tests.
    Therefore, they are not considered for coverage reporting.
    """

    @pytest.mark.no_cover
    def test_no_options(self, cli):
        """Exit with 2 status code (usage error) if run without options."""
        result = cli.invoke(main.entry_point)

        assert result.exit_code == 2

    # The following test cases validate the "--version" or "-V" option

    version_options = ("--version", "-V")

    @pytest.mark.no_cover
    @pytest.mark.parametrize("option", version_options)
    def test_final_version(self, cli, monkeypatch, option):
        """For final versions, NO "development" warning is emitted."""
        version = "1.2.3"
        monkeypatch.setattr(main.velofy, "__version__", version)

        result = cli.invoke(main.entry_point, option)

        assert result.exit_code == 0
        assert result.output.strip().endswith(f", version {version}")

    @pytest.mark.no_cover
    @pytest.mark.parametrize("option", version_options)
    def test_develop_version(self, cli, monkeypatch, option):
        """For develop versions, a warning thereof is emitted."""
        version = "1.2.3.dev0"
        monkeypatch.setattr(main.velofy, "__version__", version)

        result = cli.invoke(main.entry_point, option)

        assert result.exit_code == 0
        assert result.output.strip().endswith(f", version {version} (development)")
