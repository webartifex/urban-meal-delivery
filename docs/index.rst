Velofy
======

.. toctree::
   :hidden:
   :maxdepth: 1

   license
   reference


This is the documentation for the `velofy` package
that contains all the source code
used in a research project
residing in this `repository`_.


Prerequisites
-------------

`git`_ and `uv`_ must be available.
All other Python software, including `Python`_ itself, is automatically installed.

In addition, the following must be set up outside of `uv`_:

- `R`_ with its header files (see below)
- a `PostgreSQL`_ server with the ``createdb`` and ``dropdb`` command line tools
- the ``DATABASE_URI`` environment variable


R
~

Some forecasting methods are the original functions from R's "forecast" package,
as cited in the research papers.
Python calls them via `rpy2`_, which starts R inside the Python process.

`rpy2`_ is compiled against R when `uv`_ installs it.
So, R must be installed first, for example, on Debian:

.. code-block:: console

   $ sudo apt install r-base r-base-dev libcurl4-openssl-dev libxml2-dev patchelf

The R package "forecast" needs no manual setup.
Its version is pinned (see ``R_PACKAGES`` in "src/velofy/init_r.py").
R only looks for it in the project's ".cache/r_libs" folder.

If it is missing there or has another version,
it is compiled into that folder the first time it is needed,
together with all the R packages it needs.
They all come from a copy of `CRAN`_ as of a fixed day.
This takes several minutes and happens only once,
unless the ".cache/" folder is deleted.

R packages installed system-wide (e.g., via ``apt``)
or in the personal R library in the home folder are never used.
Only the packages that are a part of R itself come from the system.


Installation
------------

The `velofy` package is installed
only after cloning the `repository`_.
It is *not* available on `PyPI`_ via `pip`_.

.. code-block:: console

   $ git clone https://code.webartifex.de/alexander/velofy.git

Use `uv`_ to install the package
with its dependencies into a `virtual environment`_,
which we also refer to as the **local** or the **develop** environment here.

.. code-block:: console

   $ uv sync --all-extras --locked

``--all-extras`` adds what the notebooks with the analyses need,
and ``--locked`` installs the versions pinned in the "uv.lock" file.


First Steps
-----------

Verify that the installation is in a good state
by running the test suite and the code linters
via the automated task runner `nox`_.

``uv run`` executes whatever comes after it in the develop environment.
If you have a project-independent `nox`_ installation available,
you may drop the ``uv run`` prefix.
Otherwise, `nox`_ was installed as a develop dependency in the `virtual environment`_
in the installation step above.

Run the default sessions in `nox`_:

.. code-block:: console

   $ [uv run] nox

`nox`_ provides many options.
You can use them to choose among the different tasks you want to achieve.

.. option:: -l, --list

   List all available `nox`_ sessions.
   This includes sessions that are *not* run by default
   and that may be used as develop tools
   to work on the source files.

.. option:: -s [SESSION [SESSION ...]], --session[s] [SESSION [SESSION ...]]

   Run only the specified session[s].

.. option:: -r, --reuse-existing-virtualenvs

   By default,
   `nox`_ creates a new `virtual environment`_ for every session.
   To speed things up,
   one can re-use existing environments with the "-r" flag.
   This should only be done when developing
   and not before committing or on the CI server.


.. _cran: https://cran.r-project.org/
.. _git: https://git-scm.com/
.. _nox: https://nox.thea.codes/en/stable/
.. _pip: https://pip.pypa.io/en/stable/
.. _postgresql: https://www.postgresql.org/
.. _pypi: https://pypi.org/
.. _python: https://docs.python.org/3/
.. _r: https://www.r-project.org/
.. _repository: https://code.webartifex.de/alexander/velofy
.. _rpy2: https://rpy2.github.io/
.. _uv: https://docs.astral.sh/uv/
.. _virtual environment: https://docs.python.org/3/tutorial/venv.html
