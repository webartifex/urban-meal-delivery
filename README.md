# Velofy

This repository holds code
analyzing the data of an undisclosed urban meal delivery platform
operating in France from January 2016 to January 2017.
The goal is to
optimize the platform's delivery process involving independent couriers.


## Structure

The analysis is structured into the following stages
that iteratively build on each other.


### Data Cleaning

The platform provided its raw data as a PostgreSQL dump.
This [notebook](notebooks/01_clean_data.ipynb)
cleans the data extensively
and maps them onto the [ORM models](src/velofy/db)
defined in the `velofy` package
that is developed in the [src/](src) folder
and contains all source code to drive the analyses.

Due to a non-disclosure agreement with the platform,
neither the raw nor the cleaned data are published as of now.
However, previews of the data can be seen throughout the [notebooks/](notebooks) folder.


### Tactical Demand Forecasting

Before any optimizations of the platform's operations are done,
a **demand forecasting** system for *tactical* purposes is implemented.
To achieve that, the cities first undergo a **gridification** step
where each *pickup* location is assigned into a pixel on a "checker board"-like grid.
The main part of the source code that implements that is in this [file](src/velofy/db/grids.py#L95).
Visualizations of the various grids can be found in the [visualizations/](notebooks/visualizations) folder
and in this [notebook](notebooks/03_grid_visualizations.ipynb).

Then, demand is aggregated on a per-pixel level
and different kinds of order time series are generated.
The latter are the input to different kinds of forecasting `*Model`s.
They all have in common that they predict demand into the *short-term* future (e.g., one hour)
and are thus used for tactical purposes, in particular predictive routing (cf., next section).
The details of how this works can be found in the first academic paper
published in the context of this research project
and titled "*Real-time Demand Forecasting for an Urban Delivery Platform*"
(cf., the [repository](https://code.webartifex.de/alexander/velofy-forecasting) with the LaTeX files).
All demand forecasting related code is in the [forecasts/](src/velofy/forecasts) sub-package.

The `manage tactical-forecasts` command makes the forecasts
    and stores them in the database.
To be flexible when optimizing the routing,
    we make more forecasts than only the ones by the best models in the paper:

| Training horizon | Pixels with demand (at least 2.5 orders per day) | Pixels without demand |
|------------------|--------------------------------------------------|-----------------------|
| 6, 7, or 8 weeks | `hets`, `hsma`, `rtarima`, `varima`              | `trivial`             |
| 3, 4, or 5 weeks | `hsma`, `rtarima`                                | `trivial`             |

They exist for all three `City`s
    and `Pixel`s with a `side_length` of 1000 and 1414 meters.
Each forecast covers 60 minutes and starts at any quarter of an hour.

When using the `Forecast`s, note that:
- Some `*Model`s may predict slightly negative demand,
  which should be treated as `0`
- `rtarima` uses the orders on the same day until the start of the forecast
  => A simulation must not use its forecasts for time steps in the future
- `Forecast`s in the weeks after a closed day may be far off (cf., next section)


### Predictive Routing

The platform operated in five cities, of which we study the three largest ones:

| City     | First order       | Orders  | Role                 |
|----------|-------------------|---------|----------------------|
| Paris    | March 7, 2016     | 380,476 | Main target          |
| Lyon     | February 21, 2016 | 214,635 | Main target          |
| Bordeaux | July 18, 2016     | 64,012  | For completeness     |
| Lille    | October 30, 2016  | 14,362  | Not used (too short) |
| Nantes   | October 31, 2016  | 12,900  | Not used (too short) |

The simulations cover the ten full weeks
    from **September 26** to **December 4**.
In this study period, demand is stable in all three cities:
    It starts after the growth following the summer
    and ends before the first closed days in December.
Also, no closed day is in the training data of the `Forecast`s.
This [notebook](notebooks/09_study_period.ipynb) shows the analysis behind this choice.


### Shift & Capacity Planning


## Database

All data are stored in a [PostgreSQL](https://www.postgresql.org/) database
    with two schemas:

| Schema   | Data                                                       |
|----------|------------------------------------------------------------|
| `public` | Original raw data from the platform for five cities        |
| `clean`  | Cleaned data and all results for the three cities we study |

The `velofy` package only uses the `clean` schema for its analysis.


Each `clean` table comes with an [ORM model](src/velofy/db):

| Model                     | Table                 | One row is ...                               |
|---------------------------|-----------------------|----------------------------------------------|
| `City`                    | `cities`              | a city in which the platform operates        |
| `Address`                 | `addresses`           | an address of a customer or restaurant       |
| `Restaurant`              | `restaurants`         | a restaurant with its pickup address         |
| `Customer`                | `customers`           | a customer buying meals                      |
| `Courier`                 | `couriers`            | a courier delivering meals                   |
| `Order`                   | `orders`              | an order from its placement to its delivery  |
| `Grid`                    | `grids`               | a grid with a given pixel size in a city     |
| `Pixel`                   | `pixels`              | a pixel in a grid                            |
| `AddressPixelAssociation` | `addresses_pixels`    | the pixel of a pickup address in a grid      |
| `Forecast`                | `forecasts`           | the predicted demand for a time step         |
| `Path`                    | `addresses_addresses` | the distance and route between two addresses |
| `ReplaySimulation`        | `replay_simulations`  | a simulation of the routing in a city        |
| `ReplayedOrder`           | `replayed_orders`     | an order as it went in a simulation          |


They are connected like this:

```mermaid
erDiagram
    City ||..|{ Address : ""
    City ||..|{ Grid : ""
    City ||..o{ ReplaySimulation : ""
    Address ||..o{ Address : "primary"
    Address ||--o{ AddressPixelAssociation : ""
    Address ||..o{ Order : "delivery"
    Address ||..o{ Order : "pickup"
    Address ||--o{ Path : "first"
    Address ||--o{ Path : "second"
    Address ||..o{ Restaurant : ""
    Restaurant ||..|{ Order : ""
    Customer ||..o{ Order : ""
    Courier |o..|{ Order : ""
    Courier |o..o{ ReplayedOrder : ""
    Order ||--o{ ReplayedOrder : ""
    Grid ||..|{ Pixel : ""
    Grid ||..|{ AddressPixelAssociation : ""
    Pixel ||..o{ Forecast : ""
    Pixel ||--|{ AddressPixelAssociation : ""
    ReplaySimulation ||--o{ ReplayedOrder : ""
```

The database enforces the number of entries on the left side.
"At least one" on the right side is a result of the data cleaning and the gridification.
Solid lines lead to association tables, which are identified by the entries they connect.
All other tables have an ID of their own.


When using the data, note that:
- All times are in the "Europe/Paris" time zone,
  except for `Path.fetched_at`, which is in UTC
- Only ad-hoc `Order`s count as demand in the forecasts
- For many columns in `Order`,
  there is a `*_corrected` column
  that tells if the data cleaning changed or removed the value
- `Address`es of the same place share a `primary_id`


## Command Line Interface

The `velofy` package comes with a `manage` command line tool:

| Command                     | Purpose                              |
|-----------------------------|--------------------------------------|
| `manage gridify`            | Create pixel grids for the cities    |
| `manage tactical-forecasts` | Predict demand for pixels in a city  |
| `manage sync-paths`         | Fetch bicycle paths from Google Maps |

Add `--help` to a command to see all its options.


### Setup

The commands read their settings from environment variables
or from an `.env` file in the project's root folder:

- `DATABASE_URI`: the PostgreSQL database with the raw and cleaned data
- `R_LIBS`: the folder with the [R](https://www.r-project.org/) packages,
  which are needed for the forecasts (see [notebook](notebooks/00_r_dependencies.ipynb))
- `GOOGLE_MAPS_API_KEY`: needed to fetch the paths

The tables with the cleaned data are defined
    with [sqlalchemy](https://www.sqlalchemy.org/)
    and maintained with [alembic](https://alembic.sqlalchemy.org/) migrations.
This [notebook](notebooks/01_clean_data.ipynb) explains
    how the original data were cleaned.
The data processing steps afterwards usually
    involve new or changed database tables
    that are then filled with `manage` commands.


### Example

This command predicts the demand in Paris with the "hets" model:

`uv run manage tactical-forecasts --city paris --side-length 1000 --time-step 60 --train-horizon 8 --offset 15 --model hets`

The options mean that:
- the pixels have a `--side-length` of 1000 meters,
- each forecast covers a `--time-step` of 60 minutes,
- the model is trained with a `--train-horizon` of the 8 weeks before, and
- the forecasts start with an `--offset` of 15 minutes after the full hour.

Without the `--model` option,
the command chooses the most promising model for each pixel and day,
which only works for 7 and 8 weeks of training.

`Forecast`s that already exist are neither made again nor overwritten.
So, an interrupted command continues where it left off when it is run again.
Several commands may run at the same time as long as their options differ.


## Installation & Contribution

To play with the code developed for the analyses,
you can clone the project with [git](https://git-scm.com/)
and install the contained `velofy` package
and all its dependencies
in a [virtual environment](https://docs.python.org/3/tutorial/venv.html)
with [uv](https://docs.astral.sh/uv/):

`git clone ssh://git@git.webartifex.de/alexander/velofy.git`

and

`uv sync --extra research`

The `--extra` option is necessary as the non-develop dependencies
are structured in the [pyproject.toml](pyproject.toml) file
into dependencies related to only the `velofy` source code package
and dependencies used to run the [Jupyter](https://jupyter.org/) environment
with the analyses.

Contributions are welcome.
Use the [issues](https://code.webartifex.de/alexander/velofy/issues) tab.
The project is licensed under the [MIT license](LICENSE.txt).
