# Super Clinic Doctor Assistant

Angular frontend + Flask (Python) backend + MySQL + OpenAI Responses API.

## 1. Requirements
- Python 3.10+
- Node.js 20+ and npm
- MySQL 8+
- OpenAI API key

## 2. Database setup
1. Open MySQL Workbench or MySQL command line.
2. Run `database/clinic_db.sql`.
3. The script creates `clinic_db`, the `doctors`, `availability`, and `appointments` tables, and sample doctors/schedules.

Weekday values use Python's convention: Monday=0 ... Sunday=6. Sample availability is illustrative; replace it with the clinic's real schedule.

## 3. Backend setup (Windows PowerShell)
```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```
Edit `backend/.env` and set your own credentials:
```env
OPENAI_API_KEY=your_api_key_here
OPENAI_MODEL=gpt-5.5
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=your_mysql_password
MYSQL_DATABASE=clinic_db
FLASK_SECRET_KEY=replace_with_a_long_random_secret
```
Do not commit `.env` to Git. Never put API keys in Angular code or notebooks committed to GitHub.

Start Flask:
```powershell
python app.py
```
API runs at `http://localhost:5000`.

## 4. Angular setup
Open a second terminal:
```powershell
cd frontend
npm install
npm start
```
Open `http://localhost:4200`.

## 5. How the chat works
- `get_doctors`: reads doctor names and specialties from MySQL.
- `check_availability`: validates date/time, looks up the doctor's weekday schedule, checks existing BOOKED appointments, and returns up to five available alternatives.
- `book_appointment`: rechecks availability, then inserts the booking. A unique database key prevents double-booking.
- The assistant uses `previous_response_id` to preserve conversation context.
- The assistant must receive the patient's explicit confirmation of the exact doctor/date/time and the patient's name before booking.

## 6. Test
Try:
- "Which doctors are available?"
- "I want to meet Dr. X."
- "Can I book Dr. X tomorrow at 10 AM?"
- Give your name when requested, then explicitly confirm the exact appointment.

The assistant uses the current clinic date/time in `Asia/Kolkata` to interpret "tomorrow".

## 7. Important notes
- This is a development starter, not a production-ready medical system.
- It handles appointment administration only; it is not a diagnosis or emergency service.
- Add authentication, rate limiting, HTTPS, CSRF/session hardening, logging/monitoring, privacy notices, backups, and deployment secrets before production.
- Do not use real patient information in development.
- Replace the sample doctor availability with verified clinic data.


## Booking troubleshooting (updated)
- A doctor appearing in the Angular panel confirms only that `/api/doctors` can read the `doctors` table. An available slot confirms only that the schedule query succeeded; neither action inserts an appointment.
- An appointment row is inserted only after the patient gives a name and explicitly confirms the exact doctor, date, and time, and the assistant executes `book_appointment`.
- The backend now logs booking-tool execution and the underlying MySQL insert exception. Start Flask in a terminal and watch that terminal while testing a booking.
- Verify the same database configured in `backend/.env` (`MYSQL_DATABASE`) in MySQL Workbench:
  `SELECT DATABASE();`
  `SELECT * FROM appointments ORDER BY id DESC;`
- If the log says no booking tool was executed, continue the chat by providing the patient name and then explicitly confirming the exact appointment. If it logs a MySQL exception, use the full traceback to identify the schema/permission/connection problem.
