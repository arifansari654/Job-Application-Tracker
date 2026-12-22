# Job Application Tracker

A web app to track job applications, built with Flask and MySQL.

## Features
- Register and log in (passwords are hashed)
- Add, edit and delete applications
- Search by company or role, filter by status
- Dashboard with status counts and follow-up reminders
- Interview round tracking
- CSV export and pagination
- REST API with token authentication (GET and POST /api/applications)
- Automated tests with GitHub Actions
- CSRF protection; users see only their own data

## Run with Docker
`docker compose up --build`, then open http://127.0.0.1:5000

## Setup without Docker
1. Create the database in MySQL: `CREATE DATABASE job_tracker;`
2. `python -m venv venv` and activate it (`venv\Scripts\activate` on Windows, `source venv/bin/activate` elsewhere)
3. `pip install -r requirements.txt`
4. Copy `.env.example` to `.env` and set your password and secret key
5. `flask --app app init-db`
6. `flask --app app run`, then open http://127.0.0.1:5000

## Tests
`python -m pytest`
