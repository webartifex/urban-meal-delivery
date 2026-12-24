# Database

This sub-package contains the ORM models for all tables in the `clean` schema.
The project's [README](../../../README.md#database) shows the big picture.



## Tables

| Model                       | Table                 | One row is ...                               |
|-----------------------------|-----------------------|----------------------------------------------|
| [`City`]                    | `cities`              | a city in which the platform operates        |
| [`Address`]                 | `addresses`           | an address of a customer or restaurant       |
| [`Path`]                    | `addresses_addresses` | the distance and route between two addresses |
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
    except for [`Path.fetched_at`][`Path`], which is in UTC.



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

    Path {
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
    Address ||--o{ Path : "first"
    Address ||--o{ Path : "second"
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
           `.city_id` in [`Path`], and
           `.ad_hoc` in [`ReplayedOrder`]).

The database enforces "exactly one" and "none or one"
    while "at least one" is a result of the data cleaning and the gridification.

[`AddressPixelAssociation`], [`Path`], and [`ReplayedOrder`]
    are identified by the entries they connect.
As [`AddressPixelAssociation`] holds no data on its own,
    all other diagrams show it as a many-to-many connection.



## Orders

- An [`Order`] is always picked up at the [`Address`] of its [`Restaurant`]
- Some [`Order`]s have no [`Courier`]
  (e.g., they were `.cancelled` before being assigned)
- For many columns in [`Order`],
  there is a `*_corrected` column
  that tells if the data cleaning changed or removed a value
- [`Address`]es of the same place share a `.primary_id`
  (see the two "Deduplicate" sections in this [notebook](../../../notebooks/01_clean_data.ipynb))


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

There is only one [`Path`] for two [`Address`]es,
    no matter in which direction it is used.


```mermaid
erDiagram
    City ||--|{ Address : ""
    Address ||--o{ Path : "first"
    Address ||--o{ Path : "second"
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
[`Path`]: addresses_addresses.py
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
