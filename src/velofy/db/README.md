# Database

This sub-package contains the ORM models for all tables in the `clean` schema.
The project's [README](../../../README.md#database) shows the big picture.



## Tables

| Model                       | Table                 | One row is ...                               |
|-----------------------------|-----------------------|----------------------------------------------|
| [`City`]                    | `cities`              | a city in which the platform operates        |
| [`Address`]                 | `addresses`           | an address of a customer or restaurant       |
| [`GooglePath`]              | `addresses_addresses` | the distance and route between two addresses |
| [`Restaurant`]              | `restaurants`         | a restaurant with its pickup address         |
| [`Customer`]                | `customers`           | a customer buying meals                      |
| [`Courier`]                 | `couriers`            | a courier delivering meals                   |
| [`Order`]                   | `orders`              | an order from its placement to its delivery  |
| [`Grid`]                    | `grids`               | a grid with a given pixel size in a city     |
| [`Pixel`]                   | `pixels`              | a pixel in a grid                            |
| [`AddressPixelAssociation`] | `addresses_pixels`    | the pixel of a pickup address in a grid      |
| [`Forecast`]                | `forecasts`           | the predicted demand for a time step         |
| [`ReplaySimulation`]        | `replay_simulations`  | a simulation of the routing in a city        |
| [`ReplayedOrder`]           | `replayed_orders`     | an order as it went in a simulation          |


All times are in the "Europe/Paris" time zone,
    except for [`GooglePath.fetched_at`][`GooglePath`], which is in UTC.

Prices and pay are in cents,
    durations in seconds,
    distances in meters, and
    speeds in km/h.
Only [`Forecast.time_step`][`Forecast`] is in minutes.



## All Connections

This diagram shows the primary keys (= PK) and foreign keys (= FK):

```mermaid
erDiagram

    City {
        int id PK
    }

    Address {
        int id PK
        int primary_id FK
        int city_id FK
    }

    GooglePath {
        int first_address_id PK, FK
        int second_address_id PK, FK
    }

    Restaurant {
        int id PK
        int address_id FK
    }

    Customer {
        int id PK
    }

    Courier {
        int id PK
    }

    Order {
        int id PK
        int customer_id FK
        int restaurant_id FK
        int courier_id FK
        int pickup_address_id FK
        int delivery_address_id FK
    }

    Grid {
        int id PK
        int city_id FK
    }

    Pixel {
        int id PK
        int grid_id FK
    }

    AddressPixelAssociation {
        int address_id PK, FK
        int pixel_id PK, FK
    }

    Forecast {
        int id PK
        int pixel_id FK
    }

    ReplaySimulation {
        int id PK
        int city_id FK
    }

    ReplayedOrder {
        int simulation_id PK, FK
        int actual_order_id PK, FK
        int courier_id FK
    }

    City ||--|{ Address : ""
    City ||--|{ Grid : ""
    City ||--o{ ReplaySimulation : ""

    Address ||--o{ Address : "primary"
    Address ||--o{ GooglePath : "first"
    Address ||--o{ GooglePath : "second"
    Address ||--o{ Restaurant : ""
    Address ||--o{ Order : "pickup"
    Address ||--o{ Order : "delivery"
    Address ||--o{ AddressPixelAssociation : ""

    Restaurant ||--|{ Order : ""
    Customer ||--o{ Order : ""
    Courier |o--|{ Order : ""
    Courier |o--o{ ReplayedOrder : ""
    Order ||--o{ ReplayedOrder : ""

    Grid ||--|{ Pixel : ""
    Pixel ||--|{ AddressPixelAssociation : ""
    Pixel ||--o{ Forecast : ""

    ReplaySimulation ||--o{ ReplayedOrder : ""
```

Each line is one foreign key.
Columns that only ensure consistency are left out
    (i.e., `.city_id` and `.grid_id` in [`AddressPixelAssociation`],
           `.city_id` in [`GooglePath`], and
           `.ad_hoc` in [`ReplayedOrder`]).

The database enforces "exactly one" and "none or one"
    while "at least one" is a result of the data cleaning and the gridification.

[`AddressPixelAssociation`], [`GooglePath`], and [`ReplayedOrder`]
    are identified by the entries they connect.
As [`AddressPixelAssociation`] holds no data on its own,
    all other diagrams show it as a many-to-many connection.



## Orders

- An [`Order`] is always picked up at the [`Address`] of its [`Restaurant`]
- About half of the `.cancelled` [`Order`]s have no [`Courier`];
  all others have one
- For many columns in [`Order`],
  there is a `*_corrected` column
  that tells if the data cleaning changed or removed a value
- [`Address`]es of the same place share a `.primary_id`
  (i.e., the same street and house number, but maybe another floor or spelling;
  see this [notebook](../../../notebooks/02_primary_addresses.ipynb))
- About 95% of the [`Address`]es have a `.house_id`,
  `.house_latitude`, and `.house_longitude`
  from the official French register of addresses
  (see this [notebook](../../../notebooks/03_locations_of_the_houses.ipynb))
- The `.latitude` and `.longitude` of 1,057 [`Address`]es are corrected
  because the ones in the original data are wrong
  (see this [notebook](../../../notebooks/05_locations_from_the_couriers.ipynb))
- About 12% of the [`Order`]s are scheduled;
  yet, if scheduled less than 30 minutes ahead, we count them as "ad-hoc"
- Half of the ad-hoc [`Order`]s are delivered within 34 minutes
- About 90% of the [`Order`]s are delivered within 2 km of air distance
- [`Order`]s outside the operating hours from 11 am to 11 pm were removed
- About 4% of the [`Order`]s were `.cancelled`,
  and 40% of them have no `.cancelled_at`
  because it was only filled in later,
  with a system change on October 18, 2016
- `.estimated_prep_duration` was only logged from May 24, 2016 on;
  earlier values are calculated, and all values are capped at 45 minutes
- The platform was closed on December 25
  and had far fewer orders on December 24 and 31;
  the center of Lyon was closed in the evenings from December 8 to 10
  (see this [notebook](../../../notebooks/13_study_period.ipynb))


```mermaid
erDiagram
    City ||--|{ Address : ""
    Address ||--o{ Restaurant : ""
    Address ||--o{ Order : "pickup"
    Address ||--o{ Order : "delivery"
    Restaurant ||--|{ Order : ""
    Customer ||--o{ Order : ""
    Courier |o--|{ Order : ""
```


### Timestamps

Completed [`Order`]s have these timestamps:

| Timestamp                  | Set    | Corrected | Note                                        |
|----------------------------|--------|-----------|---------------------------------------------|
| `.placed_at`               | 100.0% |           |                                             |
| `.restaurant_notified_at`  | 100.0% | 0.4%      |                                             |
| `.restaurant_confirmed_at` | 99.4%  | 0.0%      | No effect on the dispatching                |
| `.dispatch_at`             | 99.1%  | 9.7%      |                                             |
| `.courier_notified_at`     | 48.3%  | 16.2%     |                                             |
| `.courier_accepted_at`     | 100.0% | 0.0%      |                                             |
| `.reached_pickup_at`       | 83.3%  |           | Calculated from a logged duration           |
| `.pickup_at`               | 100.0% | 6.0%      |                                             |
| `.left_pickup_at`          | 46.0%  | 0.0%      | Many removed from September 6 to October 17 |
| `.reached_delivery_at`     | 95.5%  |           | Calculated from a logged duration           |
| `.delivery_at`             | 100.0% | 8.5%      |                                             |

If a [`Courier`] did not confirm the pickup or delivery correctly
    (i.e., `.pickup_not_confirmed` in 5.5% and
           `.delivery_not_confirmed` in 2.2% of the cases),
    the timestamp tends to be too late, unless it was corrected.



## Couriers

- About 94% of the [`Courier`]s earn EUR 7.50 per hour and EUR 2 per [`Order`]
- Missing values were set to these "default" numbers



## Forecasts

- A [`City`] has one [`Grid`] per `.side_length`
- A [`Pixel`] only exists if it contains at least one pickup [`Address`]
- A pickup [`Address`] lies in at most one [`Pixel`] per [`Grid`]
- There is only one [`Forecast`] per [`Pixel`],
  `.start_at` time, length of the `.time_step`,
  `.train_horizon` in weeks, and forecasting `.model`
- Only ad-hoc [`Order`]s count as demand to be forecasted


```mermaid
erDiagram
    City ||--|{ Address : ""
    City ||--|{ Grid : ""
    Address }|--o{ Pixel : "AddressPixelAssociation"
    Grid ||--|{ Pixel : ""
    Pixel ||--o{ Forecast : ""
```



## Paths

There is only one [`GooglePath`] for two [`Address`]es,
    no matter in which direction it is used.


```mermaid
erDiagram
    City ||--|{ Address : ""
    Address ||--o{ GooglePath : "first"
    Address ||--o{ GooglePath : "second"
```



## Simulations

- A [`ReplaySimulation`] is one run of a routing strategy in a [`City`]
- It contains each actual [`Order`] at most once


```mermaid
erDiagram
    City ||--o{ ReplaySimulation : ""
    Courier |o--o{ ReplayedOrder : ""
    Order ||--o{ ReplayedOrder : ""
    ReplaySimulation ||--o{ ReplayedOrder : ""
```


[`City`]: cities.py
[`Address`]: addresses.py
[`GooglePath`]: addresses_addresses.py
[`Restaurant`]: restaurants.py
[`Customer`]: customers.py
[`Courier`]: couriers.py
[`Order`]: orders.py
[`Grid`]: grids.py
[`Pixel`]: pixels.py
[`AddressPixelAssociation`]: addresses_pixels.py
[`Forecast`]: forecasts.py
[`ReplaySimulation`]: replay/simulations.py
[`ReplayedOrder`]: replay/orders.py
