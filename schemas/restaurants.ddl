-- Restaurant Management System DDL

CREATE TABLE restaurants (
    restaurant_id   SERIAL PRIMARY KEY,
    name            VARCHAR(200) NOT NULL,
    cuisine_type    VARCHAR(100),
    address         TEXT,
    city            VARCHAR(100),
    phone           VARCHAR(20),
    email           VARCHAR(200),
    rating          NUMERIC(3,1),
    opened_date     DATE
);

CREATE TABLE menu_categories (
    category_id     SERIAL PRIMARY KEY,
    restaurant_id   INTEGER NOT NULL REFERENCES restaurants(restaurant_id),
    name            VARCHAR(100) NOT NULL,
    display_order   INTEGER DEFAULT 0
);

CREATE TABLE menu_items (
    item_id         SERIAL PRIMARY KEY,
    category_id     INTEGER NOT NULL REFERENCES menu_categories(category_id),
    name            VARCHAR(200) NOT NULL,
    description     TEXT,
    price           NUMERIC(10,2) NOT NULL,
    is_vegetarian   BOOLEAN DEFAULT FALSE,
    is_available    BOOLEAN DEFAULT TRUE
);

CREATE TABLE customers (
    customer_id     SERIAL PRIMARY KEY,
    first_name      VARCHAR(100) NOT NULL,
    last_name       VARCHAR(100) NOT NULL,
    email           VARCHAR(200) UNIQUE,
    phone           VARCHAR(20),
    loyalty_points  INTEGER DEFAULT 0
);

CREATE TABLE orders (
    order_id        SERIAL PRIMARY KEY,
    restaurant_id   INTEGER NOT NULL REFERENCES restaurants(restaurant_id),
    customer_id     INTEGER REFERENCES customers(customer_id),
    order_date      TIMESTAMP NOT NULL DEFAULT NOW(),
    status          VARCHAR(30) NOT NULL DEFAULT 'pending',
    total_amount    NUMERIC(10,2),
    notes           TEXT
);

CREATE TABLE order_items (
    order_item_id   SERIAL PRIMARY KEY,
    order_id        INTEGER NOT NULL REFERENCES orders(order_id),
    item_id         INTEGER NOT NULL REFERENCES menu_items(item_id),
    quantity        INTEGER NOT NULL DEFAULT 1,
    unit_price      NUMERIC(10,2) NOT NULL,
    subtotal        NUMERIC(10,2)
);
