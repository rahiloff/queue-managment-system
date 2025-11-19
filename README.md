Queue Management System (Barbershop Edition)

A modern, lightweight queue management solution designed for barbershops, salons, and small service businesses.
This system makes it easy for customers to view wait times and for admins to manage tokens efficiently — all through a clean and responsive web interface.

Overview

This project provides:

>Customer View

Get a new token instantly

Check the current “Now Serving” number

See your position in the queue

Select your service (Haircut, Shave, Kids Cut, etc.)

Get an accurate estimated wait time (ETA)

Auto-refreshing UI every few seconds

 >Admin Dashboard

Call next, skip, or complete tokens

View total queue length

Reset the queue (with safety confirmation)

Control average minutes per token

Real-time updates with a clean and friendly UI

>Service Types (with durations)

Each service has a preset estimated duration:

Service	Time
Haircut	20 min
Shave	10 min
Haircut + Shave	30 min
Kids Haircut	15 min
General Service	12 min

These values can be edited any time inside main.py.

 >Project Structure
queue-management-system/
│── main.py            # FastAPI backend + API logic
│── admin_ui.html      # Admin dashboard (browser-based)
│── customer_ui.html   # Customer-facing token page
│── queue.db           # SQLite database (generated automatically)
│── README.md          # Documentation

 >Running the Application
1. Install the required Python packages
pip install fastapi uvicorn


If you're using a virtual environment (venv), activate it first.

2. Start the server
uvicorn main:app --host 0.0.0.0 --port 8000

3. Open the interfaces in your browser

Customer UI:
http://127.0.0.1:8000/customer-ui

Admin Dashboard:
http://127.0.0.1:8000/admin-ui

API Documentation (Swagger UI):
http://127.0.0.1:8000/docs

 >Technology Stack

Python 3

FastAPI (backend + API)

SQLite (lightweight database)

HTML / CSS / JavaScript (frontend)

Uvicorn (server)

 How it Works 

Customer chooses a service → system assigns a token.

Token and service details are saved in a SQLite database.

Admin dashboard controls the queue:

Call next

Skip

Complete

Customer page auto-checks:

Current token being served

Their queue position

Estimated wait time based on service duration

Everything updates in real-time.

 Future Improvements (Optional)

Secure admin login

Multi-barber / multi-chair support

SMS / WhatsApp notifications

Mobile app version (Flutter or React Native)

Cloud deployment (AWS / Azure / Render)

If you'd like to expand the project, I can help build these features.

>Notes

This system is built for learning + real-world practice.

Simple, clean, and easy to maintain.

Suitable for small shops running on a laptop, local server, or VM
