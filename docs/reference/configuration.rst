Configuration
=============

Environment Variables
---------------------

Some settings come from the environment
or from an ".env" file in the project's root folder.
A variable in the environment wins over the one in the file.

``DATABASE_URI``
    The PostgreSQL database with the original and the cleaned data.
    Always needed.

``GOOGLE_MAPS_API_KEY``
    The key for Google Maps.
    Only needed to fetch the bicycle paths.

``OSRM_PATH``
    The folder with the street maps and the networks made from them.
    Only needed for the routing.

``ORIGINAL_SCHEMA``
    The PostgreSQL schema with the original data.
    Defaults to "public".

``CLEAN_SCHEMA``
    The PostgreSQL schema with the cleaned data.
    Defaults to "clean".

``INTERIM_SCHEMA``
    The PostgreSQL schema with the tables that map the original data
    to the cleaned data. The data cleaning notebooks create them.
    Defaults to "interim".

The test suite uses three more:

``TESTING``
    Set to "true", it loads the configuration for the tests.
    ``pytest`` and the ``nox`` sessions set it themselves.

``DATABASE_URI_TESTING``
    A database for the tests.
    Defaults to ``DATABASE_URI``.

``CLEAN_SCHEMA_TESTING``
    The PostgreSQL schema that the tests create and remove again.
    Defaults to a random name for each test run.


Settings
--------

.. These settings come from the environment
.. => Their values may contain passwords or differ with every build
.. automodule:: velofy.configuration
   :exclude-members: CLEAN_SCHEMA, DATABASE_URI, GOOGLE_MAPS_API_KEY, OSRM_PATH


R Packages
----------

.. automodule:: velofy.init_r
