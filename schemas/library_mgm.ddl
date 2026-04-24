-- Library Management System DDL
-- Sample schema for testing data generation

CREATE TABLE authors (
    author_id   SERIAL PRIMARY KEY,
    first_name  VARCHAR(100) NOT NULL,
    last_name   VARCHAR(100) NOT NULL,
    birth_date  DATE,
    nationality VARCHAR(50),
    bio         TEXT
);

CREATE TABLE genres (
    genre_id    SERIAL PRIMARY KEY,
    name        VARCHAR(50) NOT NULL UNIQUE,
    description TEXT
);

CREATE TABLE books (
    book_id     SERIAL PRIMARY KEY,
    title       VARCHAR(255) NOT NULL,
    author_id   INTEGER NOT NULL REFERENCES authors(author_id),
    genre_id    INTEGER REFERENCES genres(genre_id),
    isbn        VARCHAR(20) UNIQUE,
    published_year INTEGER,
    copies_total   INTEGER NOT NULL DEFAULT 1,
    copies_available INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE members (
    member_id   SERIAL PRIMARY KEY,
    first_name  VARCHAR(100) NOT NULL,
    last_name   VARCHAR(100) NOT NULL,
    email       VARCHAR(200) NOT NULL UNIQUE,
    phone       VARCHAR(20),
    join_date   DATE NOT NULL DEFAULT CURRENT_DATE,
    active      BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE loans (
    loan_id     SERIAL PRIMARY KEY,
    book_id     INTEGER NOT NULL REFERENCES books(book_id),
    member_id   INTEGER NOT NULL REFERENCES members(member_id),
    loan_date   DATE NOT NULL DEFAULT CURRENT_DATE,
    due_date    DATE NOT NULL,
    return_date DATE,
    status      VARCHAR(20) NOT NULL DEFAULT 'active'
);
