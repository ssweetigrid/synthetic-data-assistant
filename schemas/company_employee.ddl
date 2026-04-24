-- Company & Employee Management DDL

CREATE TABLE departments (
    department_id   SERIAL PRIMARY KEY,
    name            VARCHAR(100) NOT NULL,
    budget          NUMERIC(15,2),
    location        VARCHAR(100)
);

CREATE TABLE employees (
    employee_id     SERIAL PRIMARY KEY,
    first_name      VARCHAR(100) NOT NULL,
    last_name       VARCHAR(100) NOT NULL,
    email           VARCHAR(200) NOT NULL UNIQUE,
    department_id   INTEGER REFERENCES departments(department_id),
    manager_id      INTEGER REFERENCES employees(employee_id),
    job_title       VARCHAR(150),
    salary          NUMERIC(12,2),
    hire_date       DATE NOT NULL,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE projects (
    project_id      SERIAL PRIMARY KEY,
    name            VARCHAR(200) NOT NULL,
    department_id   INTEGER REFERENCES departments(department_id),
    start_date      DATE,
    end_date        DATE,
    budget          NUMERIC(15,2),
    status          VARCHAR(30) DEFAULT 'active'
);

CREATE TABLE project_assignments (
    assignment_id   SERIAL PRIMARY KEY,
    project_id      INTEGER NOT NULL REFERENCES projects(project_id),
    employee_id     INTEGER NOT NULL REFERENCES employees(employee_id),
    role            VARCHAR(100),
    hours_per_week  INTEGER,
    assigned_date   DATE NOT NULL DEFAULT CURRENT_DATE
);

CREATE TABLE performance_reviews (
    review_id       SERIAL PRIMARY KEY,
    employee_id     INTEGER NOT NULL REFERENCES employees(employee_id),
    reviewer_id     INTEGER NOT NULL REFERENCES employees(employee_id),
    review_date     DATE NOT NULL,
    score           NUMERIC(3,1),
    comments        TEXT,
    goals_next      TEXT
);
