from datetime import date, datetime, time, timedelta
import logging
from zoneinfo import ZoneInfo

from mysql.connector import IntegrityError, Error

from database import db_cursor

CLINIC_TIMEZONE = ZoneInfo("Asia/Kolkata")
logger = logging.getLogger(__name__)

def get_doctors():
    with db_cursor() as (_, cursor):
        cursor.execute(
            "SELECT id, name, specialty FROM doctors ORDER BY name"
        )
        return cursor.fetchall()

def find_doctor(cursor, doctor_name):
    name = (doctor_name or "").strip()
    cursor.execute(
        "SELECT id, name, specialty FROM doctors WHERE LOWER(name)=LOWER(%s)",
        (name,),
    )
    doctor = cursor.fetchone()
    if doctor:
        return doctor

    cursor.execute(
        "SELECT id, name, specialty FROM doctors WHERE name LIKE %s ORDER BY name",
        (f"%{name}%",),
    )
    matches = cursor.fetchall()
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        return {"ambiguous": True, "matches": matches}
    return None

def _mysql_time(value):
    if isinstance(value, timedelta):
        return (datetime.min + value).time()
    return value if isinstance(value, time) else time.fromisoformat(str(value))

def check_availability(doctor_name, appointment_date, appointment_time):
    try:
        requested_date = date.fromisoformat(appointment_date)
        requested_time = time.fromisoformat(appointment_time)
        if requested_time.second or requested_time.microsecond:
            raise ValueError
    except (TypeError, ValueError):
        return {
            "available": False,
            "message": "Use date YYYY-MM-DD and time HH:MM (24-hour format).",
        }

    now = datetime.now(CLINIC_TIMEZONE).replace(tzinfo=None)
    requested_dt = datetime.combine(requested_date, requested_time)
    if requested_date < now.date():
        return {"available": False, "message": "That date is in the past."}
    if requested_dt <= now:
        return {"available": False, "message": "That time has already passed."}

    with db_cursor() as (_, cursor):
        doctor = find_doctor(cursor, doctor_name)
        if not doctor:
            return {"available": False, "message": "Doctor not found."}
        if doctor.get("ambiguous"):
            return {
                "available": False,
                "message": "More than one doctor matched. Ask the patient to select one.",
                "matches": doctor["matches"],
            }

        cursor.execute(
            """
            SELECT start_time, end_time, slot_minutes
            FROM availability
            WHERE doctor_id=%s AND weekday=%s
            ORDER BY start_time LIMIT 1
            """,
            (doctor["id"], requested_date.weekday()),
        )
        schedule = cursor.fetchone()
        if not schedule:
            return {
                "available": False,
                "doctor": doctor["name"],
                "message": "The doctor does not have clinic hours on that day.",
                "alternative_slots": [],
            }

        start_time = _mysql_time(schedule["start_time"])
        end_time = _mysql_time(schedule["end_time"])
        slot_minutes = int(schedule["slot_minutes"])
        if slot_minutes <= 0:
            return {"available": False, "message": "The clinic schedule has an invalid slot interval."}

        within_hours = start_time <= requested_time < end_time
        if within_hours:
            elapsed = int(
                (datetime.combine(requested_date, requested_time)
                 - datetime.combine(requested_date, start_time)).total_seconds() // 60
            )
            within_hours = elapsed % slot_minutes == 0

        cursor.execute(
            """
            SELECT appointment_time
            FROM appointments
            WHERE doctor_id=%s AND appointment_date=%s AND status='BOOKED'
            """,
            (doctor["id"], requested_date),
        )
        booked_times = {_mysql_time(row["appointment_time"]) for row in cursor.fetchall()}
        is_booked = requested_time in booked_times
        available = within_hours and not is_booked

        alternatives = []
        current_dt = datetime.combine(requested_date, start_time)
        end_dt = datetime.combine(requested_date, end_time)
        while current_dt < end_dt and len(alternatives) < 5:
            slot = current_dt.time()
            if slot not in booked_times and current_dt > now and slot != requested_time:
                alternatives.append(slot.strftime("%H:%M"))
            current_dt += timedelta(minutes=slot_minutes)

        if available:
            return {
                "available": True,
                "doctor": doctor["name"],
                "specialty": doctor["specialty"],
                "date": requested_date.isoformat(),
                "time": requested_time.strftime("%H:%M"),
                "message": "The requested appointment slot is available.",
            }

        reason = "That slot is already booked." if is_booked else (
            "That time is outside working hours or does not match the appointment interval."
        )
        return {
            "available": False,
            "doctor": doctor["name"],
            "date": requested_date.isoformat(),
            "message": reason,
            "alternative_slots": alternatives,
        }

def book_appointment(doctor_name, patient_name, appointment_date, appointment_time):
    """Insert one appointment and return success only after MySQL commits it."""
    patient_name = (patient_name or "").strip()
    if not patient_name:
        return {"success": False, "message": "Patient name is required."}
    if len(patient_name) > 100:
        return {"success": False, "message": "Patient name must be 100 characters or fewer."}

    try:
        requested_date = date.fromisoformat(appointment_date)
        requested_time = time.fromisoformat(appointment_time)
        if requested_time.second or requested_time.microsecond:
            raise ValueError("Appointment time must use HH:MM format.")
    except (TypeError, ValueError):
        return {"success": False, "message": "Use appointment date YYYY-MM-DD and time HH:MM (24-hour format)."}

    # Check schedule first for a helpful response. The unique MySQL key remains
    # the final protection against two people booking the same slot concurrently.
    availability = check_availability(
        doctor_name, requested_date.isoformat(), requested_time.strftime("%H:%M")
    )
    if not availability.get("available"):
        return {
            "success": False,
            "message": availability.get("message", "The selected slot is not available."),
            "availability": availability,
        }

    connection = None
    cursor = None
    try:
        connection_context = db_cursor()
        with connection_context as (connection, cursor):
            doctor = find_doctor(cursor, doctor_name)
            if not doctor or doctor.get("ambiguous"):
                return {"success": False, "message": "Could not identify one doctor. Please select the doctor by full name."}

            cursor.execute(
                """
                INSERT INTO appointments
                    (doctor_id, patient_name, appointment_date, appointment_time, status)
                VALUES (%s, %s, %s, %s, 'BOOKED')
                """,
                (doctor["id"], patient_name, requested_date, requested_time),
            )
            appointment_id = cursor.lastrowid
            connection.commit()

            # Verify the inserted row is visible after commit before reporting success.
            cursor.execute(
                "SELECT id FROM appointments WHERE id=%s AND status='BOOKED'",
                (appointment_id,),
            )
            saved = cursor.fetchone()
            if not saved:
                connection.rollback()
                logger.error("Appointment %s was not found after commit", appointment_id)
                return {"success": False, "message": "The database did not confirm the appointment. Please try again."}

            return {
                "success": True,
                "appointment_id": appointment_id,
                "doctor": doctor["name"],
                "specialty": doctor["specialty"],
                "patient": patient_name,
                "date": requested_date.isoformat(),
                "time": requested_time.strftime("%H:%M"),
                "message": "Appointment booked successfully.",
            }
    except IntegrityError as exc:
        if connection:
            connection.rollback()
        # MySQL 1062 is the duplicate-slot unique-key error. Other integrity
        # errors (for example a foreign-key problem) must not be mislabeled.
        if getattr(exc, "errno", None) == 1062:
            logger.warning(
                "Duplicate appointment slot (doctor=%r, date=%r, time=%r)",
                doctor_name, requested_date, requested_time,
            )
            return {"success": False, "message": "This slot has just been booked by someone else. Please choose another slot."}
        logger.exception("MySQL integrity error while inserting appointment")
        return {"success": False, "message": "The database rejected this appointment. Check the Flask log for details."}
    except Error:
        if connection:
            connection.rollback()
        logger.exception(
            "MySQL error while inserting appointment (doctor=%r, date=%r, time=%r)",
            doctor_name, requested_date, requested_time,
        )
        return {"success": False, "message": "A database error prevented the booking. Check the Flask terminal for the exact error."}
    except Exception:
        if connection:
            connection.rollback()
        logger.exception("Unexpected error while booking appointment")
        return {"success": False, "message": "An unexpected error prevented the booking. Check the Flask terminal."}
