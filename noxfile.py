"""Maintenance tasks run in isolated environments.

By default, `uv run nox` runs the sessions that assure code quality:

- "format": Format source files with `ruff`
- "lint": Lint source files with `flake8`, `ruff`, and `ty`
- "test": Run the test suite with `pytest`
- "test-docstrings": Check if code snippets in the docstrings run
- "test-types": Run the test suite with runtime type checks by `typeguard`

Further sessions run on demand with `uv run nox -s <session>`:

- "test-fast": Run the test suite without the `alembic` migrations
- "test-with-x.y": Run the test suite with non-main Python versions
- "docs": Build the documentation with `sphinx`
- "venv": Set up the local develop environment in ".venv"
- "ci-audit-dependencies": Ensure the dependencies are up to date and secure
- "ci-check-format": Ensure the "format" session changes nothing
- "ci-check-history": Ensure a feature branch contains no merge commits
- "ci-check-uv-versions": Ensure all places specify the same `uv` version
- "ci-docs": Build the documentation with `sphinx` for publication
- "ci-install-pythons": Install all supported Pythons and pin the main one
- "ci-test-matrix": List the test sessions for the CI matrix as JSON
- "deps-audit": Check dependencies for known vulnerabilities
- "deps-lock": Lock dependencies after manual changes in pyproject.toml
- "deps-upgrade": Upgrade dependencies within their allowed ranges
- "deps-upgrade-check": Show newer versions and the age of all pinned releases
- "init-project": Set up a freshly cloned project
- "clean-cwd": Run approx. `git clean -X` with minor exceptions
- "verify-db-objects": Compare a live database with the ORM models

Most sessions accept extra arguments after the "--",
e.g., `uv run nox -s test -- tests/test_config.py`.
"""

import collections
import collections.abc as cabc
import contextlib
import itertools
import json
import os
import pathlib
import random
import re
import shutil
import subprocess  # noqa: S404
import tempfile
import typing as t
import urllib.parse

import nox
import platformdirs
from packaging import specifiers as pkg_specifiers
from packaging import version as pkg_version


def nested_defaultdict() -> collections.defaultdict[str, t.Any]:
    """Create a multi-level `defaultdict` with variable depth.

    The returned `dict`ionary never raises a `KeyError`
    but always returns an empty `dict`ionary instead.
    This behavior occurs recursively.

    Adjusted from:
        https://stackoverflow.com/a/8702435
    """
    return collections.defaultdict(nested_defaultdict)


def defaultify(obj: t.Any) -> t.Any:
    """Turn nested `dict`s into nested `defaultdict`s."""
    if isinstance(obj, cabc.Mapping):
        return collections.defaultdict(
            nested_defaultdict,
            {key: defaultify(val) for key, val in obj.items()},
        )
    return obj


def load_pyproject_toml() -> collections.defaultdict[str, t.Any]:
    """Load the contents of the pyproject.toml file.

    The contents are represented as a `nested_defaultdict`;
    so, missing keys and tables (i.e., "sections" in the .ini format)
    do not result in `KeyError`s but return empty `nested_defaultdict`s.
    """
    return defaultify(nox.project.load_toml("pyproject.toml"))


def load_supported_python_versions(*, reverse: bool = False) -> list[str]:
    """Parse the Python versions from the pyproject.toml file."""
    pyproject = load_pyproject_toml()
    version_names = {
        classifier.rsplit(" ")[-1]
        for classifier in pyproject["project"]["classifiers"]
        if classifier.startswith("Programming Language :: Python :: ")
    }
    return sorted(version_names, key=pkg_version.Version, reverse=reverse)


# The "./" keeps `bandit` from warning about its module name
NOXFILE_LOCATION = "./noxfile.py"

PACKAGE = "velofy"
PACKAGE_LOCATION = "src/"

DOCS_BUILD = ".cache/docs/"
DOCS_LOCATION = "docs/"

# CI publishes exactly the HTML folder, without internal `sphinx` files
DOCS_CI_DOCTREES = ".cache/docs-ci/doctrees/"
DOCS_CI_HTML = ".cache/docs-ci/html/"

# Only `ruff` lints the notebooks because the formatters would rewrite them
NOTEBOOKS_LOCATION = "notebooks/"

SCRIPTS_LOCATION = "scripts/"

TESTS_LOCATION = "tests/"

# Packages `run_pytest()` installs for the test suite
TEST_DEPENDENCIES = (
    # The tests import `velofy`, so it and its dependencies must be installed
    ".",  # => A non-editable copy as it would really be installed
    "factory-boy",
    "Faker",
    "packaging",
    "pytest",
    "pytest-cov",
    "pytest-env",
    "pytest-mock",
    "pytest-timeout",
)

# Arguments the "test" and "test-fast" sessions pass to `pytest` by default
TEST_DEFAULT_ARGS = (
    # See "[tool.coverage]" in pyproject.toml for the branch coverage,
    # the report format, and the mapping to src/
    "--cov",
    "--no-cov-on-fail",
    "--cov-fail-under=100",
    TESTS_LOCATION,
)

# Locations that `ty` always checks as a whole
TYPECHECK_LOCATIONS = (
    NOXFILE_LOCATION,
    SCRIPTS_LOCATION,
    PACKAGE_LOCATION,
)

# Locations of all *.py files
SRC_LOCATIONS = (
    f"{DOCS_LOCATION}conf.py",
    "migrations/env.py",
    "migrations/versions/",
    *TYPECHECK_LOCATIONS,
    TESTS_LOCATION,
)

SUPPORTED_PYTHONS = load_supported_python_versions()

# Must be listed in the "classifiers", which is checked at the bottom
# of this file, and satisfy "requires-python" in pyproject.toml
MAIN_PYTHON = "3.14"

# All `SUPPORTED_PYTHONS` except the `MAIN_PYTHON`
# => One "test-with" session each, also used in the "ci-test-matrix" session
NON_MAIN_PYTHONS = tuple(py for py in SUPPORTED_PYTHONS if py != MAIN_PYTHON)


nox.options.default_venv_backend = "uv"

# Use a unified .cache/ folder for all tools
nox.options.envdir = ".cache/nox"

# All tools except `git` and `uv` are project dependencies
# => Avoid accidental successes if the environment is not set up properly
nox.options.error_on_external_run = True

# Always start with fresh virtual environments
# unless the "-r" or "-R" flags are passed in
nox.options.reuse_venv = "no"

# Do not run further sessions once one fails
nox.options.stop_on_first_error = True

# Run only the code quality checks by default
nox.options.sessions = (
    "format",
    "lint",
    "test",
    "test-docstrings",
    "test-types",
)


# Make `uv` use its own `python`
# because only then are the headers needed to build `rpy2` from source included
os.environ.setdefault("UV_PYTHON_PREFERENCE", "only-managed")

# Where to keep temporary files (e.g., the constraints file in `install_pinned()`)
tempfile.tempdir = ".cache/tmp"
pathlib.Path(tempfile.tempdir).mkdir(parents=True, exist_ok=True)


@nox.session(name="format", python=MAIN_PYTHON)
def format_code(session: nox.Session) -> None:
    """Format source files with `ruff`.

    If no extra arguments are provided, all source files are formatted.
    Otherwise, they are interpreted as paths the formatters work on recursively.
    """
    start(session)

    # The formatters do not need `velofy` installed
    # because they work on the source files directly
    install_pinned(session, "ruff")

    # Interpret extra arguments as `locations` of source files
    locations = session.posargs or SRC_LOCATIONS

    session.run("ruff", "--version")
    session.run("ruff", "check", "--fix-only", *locations)
    session.run("ruff", "format", *locations)


@nox.session(name="lint", python=MAIN_PYTHON)
def lint_code(session: nox.Session) -> None:
    """Lint source files with `flake8`, `ruff`, and `ty`.

    If no extra arguments are provided, all source files are linted.
    Otherwise, they are interpreted as paths the linters work on recursively.

    `ty` always checks the noxfile, the scripts, and the package
    regardless because it needs the whole program to follow types across modules.
    """
    start(session)

    # `flake8` only checks the codes `ruff` lacks
    # => Its "select" must equal `ruff`'s "external" codes for consistency
    pyproject = load_pyproject_toml()
    flake8_selected = pyproject["tool"]["flake8"]["select"]
    ruff_external = pyproject["tool"]["ruff"]["lint"]["external"]
    if flake8_selected != ruff_external:
        session.error('the "select" for `flake8` must equal the "external" for `ruff`')

    install_pinned(
        session,
        # `ty` needs the dependencies of `velofy` installed
        # because otherwise it cannot resolve the imports
        ".",
        # `flake8` only checks what `ruff` lacks (see [tool.flake8] in pyproject.toml)
        "flake8",
        "flake8-broken-line",
        "flake8-bugbear",
        "flake8-pyproject",
        "flake8-sfs",
        "nox",  # The noxfile.py is type-checked as well
        "pandas-stubs",
        "pydoclint[flake8]",
        "ruff",
        "sqlalchemy-diff",
        "ty",
        "types-requests",
    )

    # Interpret extra arguments as `locations` of source files
    locations = session.posargs or SRC_LOCATIONS

    ruff_locations = session.posargs or (*SRC_LOCATIONS, NOTEBOOKS_LOCATION)

    # `flake8` reads the "[tool.flake8]" section in pyproject.toml
    # only with the `flake8-pyproject` plugin installed
    session.run("flake8", "--version")
    session.run("flake8", *locations)

    session.run("ruff", "--version")
    session.run("ruff", "check", *ruff_locations)

    # `ty` reads the "[tool.ty]" section in pyproject.toml
    session.run("ty", "--version")
    session.run("ty", "check", *TYPECHECK_LOCATIONS)


@nox.session(name="test", python=MAIN_PYTHON)
def test_code(session: nox.Session) -> None:
    """Run the unit and integration tests with `pytest`.

    If no extra arguments are provided, the entire test suite
    is executed and succeeds only with 100% coverage.
    Otherwise, they are forwarded to `pytest`.
    """
    run_pytest(
        session,
        *(session.posargs or TEST_DEFAULT_ARGS),
    )


@nox.session(name="test-fast", python=MAIN_PYTHON)
def test_code_fast(session: nox.Session) -> None:
    """Run the test suite without the `alembic` migrations.

    The database tests run only against `MetaData.create_all()`,
    which roughly halves their number => Not for the CI.

    Locally, this saves about a third of the run time.

    Extra arguments are forwarded to `pytest`.
    """
    # Must match the "sequentially" param of `db_connection` in tests/conftest.py
    # => Otherwise, `-k` deselects nothing, and the entire test suite runs
    run_pytest(
        session,
        "-k",
        "not sequentially",
        *(session.posargs or TEST_DEFAULT_ARGS),
    )


@nox.session(name="test-docstrings", python=MAIN_PYTHON)
def test_docstrings(session: nox.Session) -> None:
    """Test the code snippets in the docstrings with `xdoctest`.

    By default, all docstrings in the package are checked.

    Extra arguments are forwarded to `xdoctest`.
    """
    start(session)

    install_pinned(session, ".", "xdoctest[colors]")

    # As `pytest-env` does for `pytest`,
    # keep `velofy` from connecting to the production database
    session.env["TESTING"] = "true"

    session.run(
        "python",
        "-m",
        "xdoctest",
        PACKAGE,
        *(session.posargs or ("all",)),
    )


@nox.session(name="test-types", python=MAIN_PYTHON)
def test_types(session: nox.Session) -> None:
    """Check the type annotations at runtime with `typeguard`.

    This runs the entire `pytest` suite.

    Unlike the "test" session, no coverage is measured
    because the instrumentation of `typeguard` distorts the branch coverage.

    Extra arguments are forwarded to `pytest`.
    """
    # Make tests/__init__.py install the import hook for `typeguard`
    session.env["TYPEGUARD"] = "true"

    run_pytest(
        session,
        *(session.posargs or (TESTS_LOCATION,)),
        extra_dependencies=("typeguard",),
    )


# This is a separate session on purpose
# => The "test" session keeps its name and does not become "test-{MAIN_PYTHON}"
@nox.session(name="test-with", python=NON_MAIN_PYTHONS)
def test_code_with_non_main_python(session: nox.Session) -> None:
    """Run the test suite with non-main Python versions."""
    test_code(session)


@nox.session(name="docs", python=MAIN_PYTHON)
def build_docs(session: nox.Session) -> None:
    """Build the documentation with `sphinx`.

    Also, verify that all external links work.
    """
    start(session)

    # The `sphinx-autodoc` extension imports `velofy` to read the docstrings
    # => `velofy` and its dependencies must be installed
    install_pinned(session, ".", "sphinx", "sphinx-autodoc-typehints")

    # As `pytest-env` does for `pytest`,
    # keep `velofy` from connecting to the production database
    session.env["TESTING"] = "true"

    session.run(
        "sphinx-build",
        "--fail-on-warning",
        "--keep-going",
        DOCS_LOCATION,
        DOCS_BUILD,
    )

    # Verify that all external links return 200 OK
    session.run("sphinx-build", "-b", "linkcheck", DOCS_LOCATION, DOCS_BUILD)

    session.log(f"Docs are available at {pathlib.Path.cwd()}/{DOCS_BUILD}index.html")


@nox.session(name="venv", python=MAIN_PYTHON, venv_backend="none")
def create_develop_environment(session: nox.Session) -> None:
    """Set up the local develop environment in ".venv".

    All dependency groups and extras are installed
    with the versions pinned in the uv.lock file.

    If one extra argument is provided, e.g., `uv run nox -s venv -- other-venv`,
    it is used as the location of the environment instead of ".venv".

    Then, `uv run` only uses that environment
    with `UV_PROJECT_ENVIRONMENT` set to the same location.
    """
    location, *further_args = session.posargs or (".venv",)

    if further_args:
        session.error("must provide exactly one location")

    # All dependency groups are installed because of "default-groups = 'all'"
    # in the "[tool.uv]" section in pyproject.toml
    session.run(
        "uv",
        "sync",
        "--all-extras",
        "--locked",
        env={"UV_PROJECT_ENVIRONMENT": location},
        external=True,
    )


@nox.session(name="ci-audit-dependencies", python=MAIN_PYTHON, venv_backend="none")
def audit_dependencies(session: nox.Session) -> None:
    """Ensure the dependencies are up to date and secure.

    Runs every Saturday in CI (see .forgejo/workflows/audit.yaml).

    The checks:

    - "deps-audit" finds no vulnerabilities
    - "deps-upgrade" and `pre-commit autoupdate` change nothing

    Versions held back on purpose are capped in pyproject.toml
    and the "deps-upgrade" session leaves them alone.
    """
    do_not_accept_arguments(session)

    # The upgrades below change these files in place
    # => Never mix them with uncommitted changes
    files = (
        "uv.lock",
        ".pre-commit-config.yaml",
    )

    if session.run(
        "git",
        "status",
        "--porcelain",
        *files,
        silent=True,
        external=True,
    ):
        session.error("commit or stash the changes in the lock and hooks files first")

    # These sessions install their tools in their own environments
    # => Run them as nested `nox` calls
    session.run("nox", "-s", "deps-audit", external=True)
    session.run("nox", "-s", "deps-upgrade", external=True)

    session.run("pre-commit", "autoupdate", external=True)

    if session.run(
        "git",
        "status",
        "--porcelain",
        *files,
        silent=True,
        external=True,
    ):
        session.error("some dependencies or hooks are outdated => upgrade them")


@nox.session(name="ci-docs", python=MAIN_PYTHON)
def build_docs_for_ci(session: nox.Session) -> None:
    """Build the documentation with `sphinx` for publication.

    Unlike the "docs" session, external links are not checked
    and Sphinx's internal files go elsewhere.
    """
    start(session)

    # The `sphinx-autodoc` extension imports `velofy` to read the docstrings
    # => `velofy` and its dependencies must be installed
    install_pinned(session, ".", "sphinx", "sphinx-autodoc-typehints")

    # Keep `velofy` from connecting to the production database
    session.env["TESTING"] = "true"

    session.run(
        "sphinx-build",
        "--fail-on-warning",
        "--keep-going",
        "--doctree-dir",
        DOCS_CI_DOCTREES,
        DOCS_LOCATION,
        DOCS_CI_HTML,
    )


@nox.session(name="ci-check-format", python=MAIN_PYTHON, venv_backend="none")
def check_format(session: nox.Session) -> None:
    """Ensure that the "format" session changes no files.

    Uncommitted changes from before do not count.
    """
    do_not_accept_arguments(session)

    before = session.run("git", "diff", silent=True, external=True)

    # The "format" session installs its tools in its own environment
    # => Run it as a nested `nox` call
    session.run("nox", "-s", "format", external=True)

    after = session.run("git", "diff", silent=True, external=True)

    if before != after:
        session.error('the "format" session changed some files')


@nox.session(name="ci-check-history", python=MAIN_PYTHON, venv_backend="none")
def check_history(session: nox.Session) -> None:
    """Ensure that a feature branch contains no merge commits.

    Feature branches are rebased onto "develop" instead of merging it in.
    """
    do_not_accept_arguments(session)

    # CI passes the pushed branch whereas locally the current branch counts
    branch = (
        os.environ.get("FORGEJO_REF_NAME")
        or session.run("git", "branch", "--show-current", silent=True, external=True)
        or ""
    ).strip()

    if branch in {"develop", "main"}:
        session.skip(f"the {branch!r} branch may contain merge commits")

    merges = (
        session.run(
            "git",
            "rev-list",
            "--merges",  # => Keep only commits with two or more parents
            "origin/develop..HEAD",  # => The branch's own commits
            silent=True,
            external=True,
        )
        or ""
    ).strip()

    if merges:
        session.error("the branch contains merge commits => rebase it onto `develop`")


@nox.session(name="ci-check-uv-versions", python=MAIN_PYTHON, venv_backend="none")
def check_uv_versions(session: nox.Session) -> None:
    """Ensure that all places specify the same `uv` version.

    TOML and YAML cannot share a value across files.

    So, compare them here:

    - "uv_build" allows the same range as "required-version" in pyproject.toml
    - CI and the `pre-commit` hooks pin the same version within that range
    """
    do_not_accept_arguments(session)

    pyproject = load_pyproject_toml()

    build = next(
        requirement
        for requirement in pyproject["build-system"]["requires"]
        if requirement.startswith("uv_build")
    )

    required = pyproject["tool"]["uv"]["required-version"]

    if build != f"uv_build ({required})":
        session.error(f'{build!r} does not match "required-version" {required!r}')

    # `venv_backend="none"` => No YAML parser available, but one value needs none

    action = pathlib.Path(".forgejo/actions/uv/action.yaml").read_text()
    in_ci = re.search(r"astral\.sh/uv/([\d.]+)/install\.sh", action)

    hooks = pathlib.Path(".pre-commit-config.yaml").read_text()
    in_hooks = re.search(r"uv-pre-commit\n\s+rev: ([\d.]+)", hooks)

    if in_ci is None or in_hooks is None:
        session.error("cannot find the pinned `uv` versions")

    pinned_in_ci = in_ci.group(1)
    pinned_in_hooks = in_hooks.group(1)

    if pinned_in_ci != pinned_in_hooks:
        session.error(
            f"`uv` is v{pinned_in_ci} in CI but v{pinned_in_hooks} in the hooks",
        )

    # Within the range, not at its lower bound
    # => A patch upgrade of `uv` only changes the two pins
    if not pkg_specifiers.SpecifierSet(required).contains(pinned_in_ci):
        session.error(f"the pinned `uv` v{pinned_in_ci} is outside {required}")


@nox.session(name="ci-install-pythons", python=MAIN_PYTHON, venv_backend="none")
def install_supported_pythons(session: nox.Session) -> None:
    """Install all `SUPPORTED_PYTHONS` and pin the `MAIN_PYTHON` with `uv`."""
    do_not_accept_arguments(session)

    session.run("uv", "python", "install", *SUPPORTED_PYTHONS, external=True)

    # Without a ".python-version" file, `uv` picks the newest installed Python
    # => The develop environment would not use the `MAIN_PYTHON`
    session.run("uv", "python", "pin", MAIN_PYTHON, external=True)


@nox.session(name="ci-test-matrix", python=MAIN_PYTHON, venv_backend="none")
def list_ci_test_matrix(session: nox.Session) -> None:
    """List the test sessions for the CI matrix as JSON.

    Used in the .forgejo/workflows/ci.yaml configuration.
    """
    do_not_accept_arguments(session)

    ci_test_sessions = (
        "test",
        "test-types",
        *(f"test-with-{py}" for py in NON_MAIN_PYTHONS),
    )

    # `nox` logs to stderr => stdout holds only the JSON
    print(json.dumps(ci_test_sessions))  # noqa: T201


@nox.session(name="deps-audit", python=MAIN_PYTHON, reuse_venv=False)
def audit_pinned_dependencies(session: nox.Session) -> None:
    """Check dependencies for vulnerabilities with `pip-audit`.

    The dependencies are all those pinned in the uv.lock file.

    `pip-audit` uses the Python Packaging Advisory Database.

    See:
        https://github.com/pypa/advisory-database
    """
    do_not_accept_arguments(session)
    do_not_reuse(session)  # Explicit guard in case `reuse_venv=False` above is removed

    start(session)

    # `pip-audit` is not pinned to always check with its latest version
    session.install("pip-audit")

    with tempfile.NamedTemporaryFile(suffix=".txt") as requirements_txt:
        session.run(
            "uv",
            "export",
            "--all-extras",
            "--all-groups",
            "--locked",
            "--no-emit-project",
            "--quiet",
            f"--output-file={requirements_txt.name}",
        )

        session.run("pip-audit", "--version")
        session.run(
            "pip-audit",
            "--cache-dir=.cache/pip-audit",
            "--disable-pip",
            "--progress-spinner=off",
            f"--requirement={requirements_txt.name}",
            "--strict",
        )


@nox.session(name="deps-lock", python=MAIN_PYTHON, venv_backend="none")
def lock_dependencies(session: nox.Session) -> None:
    """Lock dependencies in pyproject.toml into uv.lock.

    Convenience task to run after manual changes of dependencies
    in the pyproject.toml file.

    Use `git diff uv.lock` to review the newly pinned versions.
    """
    do_not_accept_arguments(session)

    # `session.notify()` would start a new `nox.Session` without the flag
    # => Set the flag in the env(ironment) and call `upgrade_dependencies()` directly
    session.env["_lock_only"] = "true"

    upgrade_dependencies(session)


@nox.session(name="deps-upgrade", python=MAIN_PYTHON, venv_backend="none")
def upgrade_dependencies(session: nox.Session) -> None:
    """Pin dependencies in uv.lock to their latest MINOR/PATCH versions.

    The allowed versions are the ranges in the pyproject.toml file.

    If no arguments are provided, i.e., `nox -s deps-upgrade`,
    all packages are upgraded!

    If package names are provided as positional arguments,
    e.g., `nox -s deps-upgrade -- pandas`, only those are upgraded.

    The upgrades are not yet synced into the local develop environment!
    Use `nox -s venv` for that.

    Use `git diff uv.lock` to review them.

    So, the obtained upgrades must still be manually
    `git commit`ed into the repository.
    """
    if session.env.get("_lock_only"):
        upgrade = []
    elif session.posargs:
        upgrade = [f"--upgrade-package={pkg_name}" for pkg_name in session.posargs]
    else:
        upgrade = ["--upgrade"]

    session.run("uv", "--version", external=True)
    session.run("uv", "lock", *upgrade, external=True)

    session.run("git", "diff", "--stat", "uv.lock", external=True)


@nox.session(name="deps-upgrade-check", python=MAIN_PYTHON)
def check_dependency_upgrades(session: nox.Session) -> None:
    """Check the dependencies in uv.lock for upgrades.

    This task checks if upgrades are available for the PyPI
    packages pinned in the uv.lock file. Also, it obtains
    information about the age of the pinned releases.

    The output is written to ".cache/dependencies_checked.txt".
    """
    do_not_accept_arguments(session)

    start(session)

    # The script only uses the standard library => Nothing to install
    session.run("python", "scripts/get_update_info_for_dependencies.py")


@nox.session(name="init-project", python=MAIN_PYTHON, venv_backend="none")
def initialize_project(session: nox.Session) -> None:
    """Set up a freshly cloned project.

    This does the following:

    - Pin the `MAIN_PYTHON` for `uv`
    - Install the `pre-commit` hooks
    - Configure `git blame`
    - Check out the papers (i.e., the `git` submodules)
    - Trust the notebooks
    - Repair the permissions of the cache `nox` uses to find Pythons
    """
    # Without a ".python-version" file, `uv` picks the newest installed Python
    session.run("uv", "python", "pin", MAIN_PYTHON)

    # .pre-commit-config.yaml sets the hook types via "default_install_hook_types"
    session.run("uv", "run", "pre-commit", "install")

    # Skip the commits listed in .git-blame-ignore-revs in `git blame`
    session.run(
        "git",
        "config",
        "blame.ignoreRevsFile",
        ".git-blame-ignore-revs",
        external=True,
    )

    # A clone without "--recurse-submodules" lacks the papers
    session.run("git", "submodule", "update", "--init", external=True)

    # Jupyter only renders the HTML and JavaScript outputs of trusted notebooks
    session.run(
        "uv",
        "run",
        "jupyter",
        "trust",
        *sorted(pathlib.Path("notebooks").glob("*.ipynb")),
    )

    # `python-discovery` (used by `nox`) only caches in folders
    # that neither the group nor others can write to
    # => Repair folders created with a `umask` like 0002
    if os.name == "posix":
        cache = pathlib.Path(platformdirs.user_cache_dir("nox")) / "python-discovery"
        if cache.is_dir():
            for path in (cache, *cache.rglob("*")):
                if not path.is_symlink():
                    path.chmod(path.stat().st_mode & ~0o022)


@nox.session(name="clean-cwd", python=MAIN_PYTHON, venv_backend="none")
def clean_cwd(session: nox.Session) -> None:
    """Remove (almost) all glob patterns listed in git's ignore file.

    Compared to `git clean -X`, never remove local environment variables
    in the ".env" file, the ".python-version" file,
    and the local develop environment in ".venv".

    An existing ".cache/" folder is always deleted first.
    """
    do_not_accept_arguments(session)

    do_not_remove = {
        ".env",
        ".python-version",
        ".venv",
    }

    with pathlib.Path(".gitignore").open() as fp:
        ignored_patterns = {
            pattern for pattern in fp if pattern and not pattern.startswith(("#", "!"))
        }

    with pathlib.Path(".gitignore").open() as fp:
        excluded_patterns = {pattern[1:] for pattern in fp if pattern.startswith("!")}

    # Paths are resolved into absolute ones to avoid accidental matches
    excluded_paths = {
        pathlib.Path(path).resolve()
        for path in do_not_remove | set(_expand(*excluded_patterns))
    }

    for path in itertools.chain([pathlib.Path(".cache")], _expand(*ignored_patterns)):
        # The `path` must not be a sub-path of an `excluded_path`
        if {path, *path.parents} & excluded_paths:
            continue

        session.run("rm", "-rf", path)


def _expand(*patterns: str) -> cabc.Generator[pathlib.Path]:
    """Expand glob patterns into (resolved) paths.

    Args:
        *patterns: patterns to be expanded

    Yields:
        expanded: an expanded path
    """
    for pattern in patterns:
        if not (pattern := pattern.strip()):
            continue

        expanded_paths = pathlib.Path.cwd().glob(pattern)

        for path in expanded_paths:
            yield path.resolve()


@nox.session(name="verify-db-objects", python=MAIN_PYTHON)
def verify_database_objects(session: nox.Session) -> None:
    """Verify a "live" database aligns with the ORM models in `velofy.db`.

    Compare all objects in the `CLEAN_SCHEMA` of a "live" database to
    all objects in a temporary database created with `.create_all()`.

    The result shows if the "live" database differs from what it
    should be, possibly after applying some `alembic` migrations.

    The "live" database is specified either with the environment
    variable `DATABASE_URI` or as the only positional argument:
    `uv run nox -s verify-db-objects -- DATABASE_URI`

    An argument stays in the history of the shell. So, a `DATABASE_URI`
    with a password should come from the environment or the ".env" file,
    or the password from a "~/.pgpass" file.
    """
    start(session)

    live_db_uri, *further_args = session.posargs or (os.getenv("DATABASE_URI"),)

    if not live_db_uri or further_args:
        session.error("must provide `DATABASE_URI` and nothing else")

    install_pinned(session, ".", "sqlalchemy-diff")

    with _random_database(session, db_uri=live_db_uri) as orm_db_uri:
        session.run(
            "python",
            "scripts/verify_database_objects.py",
            env={
                "DATABASE_URI": live_db_uri,
                "_ORM_DATABASE_URI": orm_db_uri,
            },
        )


@contextlib.contextmanager
def _random_database(session: nox.Session, *, db_uri: str) -> cabc.Generator[str]:
    """Create a temporary database on the `postgres` server at `db_uri`.

    The new database's name is the <db_name> part in the given `db_uri`
    with the current `git` commit hash and a random number appended.
    The database is ensured to be dropped again after usage.
    """
    parsed = urllib.parse.urlparse(db_uri)

    if not (orig_db_name := parsed.path.lstrip("/")):
        session.error("`db_uri` has no <db_name>")

    # Credentials go via the `env`ironment to not expose them on the CLI
    netloc = parsed.hostname or ""
    if parsed.port:
        netloc += f":{parsed.port}"
    # `createdb` and `dropdb` must connect to an existing (maintenance) database
    # => The original one, as the user may not be allowed to access `postgres`
    maintenance_uri = f"{parsed.scheme}://{netloc}/{orig_db_name}"

    env = {
        key: value
        for key, value in (
            ("PGUSER", parsed.username),
            ("PGPASSWORD", parsed.password),
        )
        if value
    }

    db_name = orig_db_name

    if commit := _get_commit():
        db_name += f"_commit_{commit}"

    db_name += f"_randint_{random.randint(100_000_000, 999_999_999)}"  # noqa: S311

    session.run(
        "createdb",
        f"--maintenance-db={maintenance_uri}",
        db_name,
        env=env,
        external=True,
    )

    try:
        yield parsed._replace(path=f"/{db_name}").geturl()

    finally:
        session.run(
            "dropdb",
            f"--maintenance-db={maintenance_uri}",
            db_name,
            env=env,
            external=True,
        )


def _get_commit() -> str | None:
    """Try to obtain the current `git` commit's hash."""
    if not (git := shutil.which("git")):
        return None

    try:
        output = subprocess.check_output(  # noqa: S603
            [git, "rev-parse", "HEAD"],
            stderr=subprocess.STDOUT,
        )

    except subprocess.CalledProcessError:
        return None

    return output.decode().strip()[:9]


def do_not_accept_arguments(session: nox.Session, *, raise_error: bool = True) -> None:
    """Do not accept any `session.posargs`."""
    if session.posargs:
        msg = 'be run without any positional arguments behind the "--"'

        if raise_error:
            session.error(f"must {msg}")
        else:
            session.warn(f"Should {msg}")


def do_not_reuse(session: nox.Session, *, raise_error: bool = True) -> None:
    """Do not reuse a session with the "-r" or "-R" flags."""
    if session.virtualenv._reused:  # noqa: SLF001
        msg = 'be run without the "-r" and "-R" flags'

        if raise_error:
            session.error(f"must {msg}")
        else:
            session.warn(f"Should {msg}")


def start(session: nox.Session) -> None:
    """Show generic info about a session."""
    if session.posargs:
        # An argument may be a database URI with a password => Never show it
        shown = [
            re.sub(r"(://[^:/@\s]+):[^@/\s]+@", r"\1:***@", arg)
            for arg in session.posargs
        ]
        session.debug(f"Received extra arguments: {shown}")

    session.debug("Some generic information about the environment")

    session.run("python", "--version")
    session.run("python", "-c", "import sys; print(sys.executable)")
    session.run("python", "-c", "import sys; print(sys.path)")
    session.run("python", "-c", "import os; print(os.getcwd())")
    session.run("python", "-c", 'import os; print(os.environ["PATH"])')

    session.run(
        "mkdir",
        "-p",
        *(
            f".cache/{dir_}"
            for dir_ in (
                "coverage",
                "nox",
                "pytest",
                "tmp",
            )
        ),
        external=True,
        log=False,
    )


def install_pinned(
    session: nox.Session,
    *packages_or_pip_args: str,
    **kwargs: t.Any,
) -> None:
    """Install packages respecting the uv.lock file.

    Wraps `nox.Session.install()` such that it installs packages
    respecting the versions pinned in the uv.lock file,
    exported into a temporary constraints file.
    This makes `nox` sessions more deterministic.

    The developed package itself (i.e., ".") is only rebuilt
    if a file listed in the "cache-keys" in the "[tool.uv]" section
    in pyproject.toml changes; otherwise, `uv` re-uses a cached build.
    """
    if skip_install(session):
        return

    with tempfile.NamedTemporaryFile(suffix=".txt") as constraints_txt:
        session.run(
            "uv",
            "export",
            "--all-extras",
            "--all-groups",
            "--locked",
            "--no-emit-project",
            "--no-hashes",
            "--quiet",
            f"--output-file={constraints_txt.name}",
        )
        session.install(
            f"--constraint={constraints_txt.name}",
            *packages_or_pip_args,
            **kwargs,
        )


def skip_install(session: nox.Session) -> bool:
    """Installations may be skipped if a virtual environment can be reused.

    Skipping package installations must be requested with the "-R" flag.
    """
    # Same logic to skip package installation as in core `nox`
    # See: https://github.com/wntrblm/nox/blob/2026.10.20/nox/sessions.py#L905
    no_install = session._runner.global_config.no_install  # noqa: SLF001
    venv_reused = session.virtualenv._reused  # noqa: SLF001
    return bool(no_install and venv_reused)


def run_pytest(
    session: nox.Session,
    *pytest_args: str,
    extra_dependencies: tuple[str, ...] = (),
) -> None:
    """Install the `TEST_DEPENDENCIES` and run `pytest` with `pytest_args`."""
    start(session)

    install_pinned(
        session,
        *TEST_DEPENDENCIES,
        *extra_dependencies,
    )

    # As `pytest-env` does for `pytest`,
    # keep `velofy` from loading the production configuration
    session.env["TESTING"] = "true"

    # Install missing R packages before the tests
    # => Compiling them would exceed the tests' timeout
    session.run(
        "python",
        "-c",
        "from velofy import init_r; init_r.load_r_packages()",
    )

    session.run("pytest", "--version")
    session.run("pytest", *pytest_args)


if MAIN_PYTHON not in SUPPORTED_PYTHONS:
    msg = f"`MAIN_PYTHON` version, v{MAIN_PYTHON}, is not in `SUPPORTED_PYTHONS`"
    raise RuntimeError(msg)
