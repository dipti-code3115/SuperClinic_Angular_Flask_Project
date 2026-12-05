import json
import logging
import os
from datetime import datetime
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from openai import OpenAI

from clinic_service import get_doctors, check_availability, book_appointment

load_dotenv()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-5.5")
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
logger = logging.getLogger(__name__)

TOOLS = [
    {
        "type": "function",
        "name": "get_doctors",
        "description": "Retrieve all doctors and their specialties from the clinic database. Use this rather than inventing doctors.",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "check_availability",
        "description": "Check a doctor's availability for a requested date and time. Returns alternatives if unavailable.",
        "parameters": {
            "type": "object",
            "properties": {
                "doctor_name": {"type": "string"},
                "appointment_date": {"type": "string", "description": "YYYY-MM-DD"},
                "appointment_time": {"type": "string", "description": "24-hour HH:MM"},
            },
            "required": ["doctor_name", "appointment_date", "appointment_time"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "book_appointment",
        "description": "Create a booking ONLY after the patient has explicitly confirmed the exact doctor, date and time, and provided their name.",
        "parameters": {
            "type": "object",
            "properties": {
                "doctor_name": {"type": "string"},
                "patient_name": {"type": "string"},
                "appointment_date": {"type": "string"},
                "appointment_time": {"type": "string"},
            },
            "required": ["doctor_name", "patient_name", "appointment_date", "appointment_time"],
            "additionalProperties": False,
        },
        "strict": True,
    },
]

def _execute_tool(name, args):
    if name == "get_doctors":
        return get_doctors()
    if name == "check_availability":
        return check_availability(**args)
    if name == "book_appointment":
        return book_appointment(**args)
    return {"error": f"Unknown function: {name}"}

def doctor_assistant(user_message, previous_response_id=None):
    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    instructions = f"""
You are the friendly receptionist for Super Clinic.

Current clinic date and time: {now.strftime("%Y-%m-%d %H:%M")}
Timezone: Asia/Kolkata.

Rules:
- Answer doctor and specialty questions using get_doctors. Never invent doctors or clinic data.
- Ask which doctor, date, and time the patient wants if any are missing.
- Interpret relative dates such as "tomorrow" using the current clinic date above.
- Convert dates to YYYY-MM-DD and times to 24-hour HH:MM before calling tools.
- Always call check_availability before offering or booking a slot.
- If a requested slot is unavailable, offer only alternatives returned by the tool.
- Ask the patient to choose one exact doctor/date/time and repeat those exact details before asking for confirmation.
- Ask for the patient's name if it has not been provided.
- Treat a clear affirmative reply (for example: yes, confirm, book it, proceed) as confirmation ONLY when the immediately preceding assistant turn asked the patient to confirm one exact doctor/date/time and the patient's name is known.
- Never call book_appointment until that confirmation condition is met and the patient's name is known.
- After confirmation, call book_appointment immediately. Do not restart the availability conversation or ask for confirmation again.
- Only say an appointment is booked when book_appointment returns success=true.
- If booking fails, state the returned failure message and ask whether the patient wants another slot.
- Do not repeat the same generic response. Ask one clear next question when information is missing.
- This is an appointment receptionist, not a doctor. Do not diagnose or recommend treatment.
- For urgent or emergency symptoms, advise contacting local emergency services or going to the nearest emergency department.
- Be concise, polite, and conversational.
"""
    request = {
        "model": OPENAI_MODEL,
        "instructions": instructions,
        "input": user_message,
        "tools": TOOLS,
        "parallel_tool_calls": False,
    }
    if previous_response_id:
        request["previous_response_id"] = previous_response_id

    response = client.responses.create(**request)
    # Handle one or more sequential tool-call rounds.
    for _ in range(8):
        calls = [item for item in response.output if item.type == "function_call"]
        if not calls:
            return response.output_text or "I’m sorry, I could not prepare a response.", response.id

        outputs = []
        booking_result = None
        for call in calls:
            try:
                args = json.loads(call.arguments)
                logger.info("Executing chatbot tool: %s", call.name)
                result = _execute_tool(call.name, args)
                if call.name == "book_appointment":
                    booking_result = result
                    logger.info("Booking tool result: success=%s", result.get("success", False))
            except Exception:
                logger.exception("Chatbot tool execution failed: %s", call.name)
                result = {"success": False, "error": "Tool execution failed. Check Flask logs."}
                if call.name == "book_appointment":
                    booking_result = result
            outputs.append({
                "type": "function_call_output",
                "call_id": call.call_id,
                "output": json.dumps(result, default=str),
            })

        response = client.responses.create(
            model=OPENAI_MODEL,
            instructions=instructions,
            previous_response_id=response.id,
            input=outputs,
            tools=TOOLS,
            parallel_tool_calls=False,
        )

        # Use a server-authored result after the database operation. This prevents
        # the model from repeating a generic message or claiming a failed booking.
        if booking_result is not None:
            if booking_result.get("success"):
                reply = (
                    "Your appointment is booked successfully.\n"
                    f"Booking ID: {booking_result['appointment_id']}\n"
                    f"Patient: {booking_result['patient']}\n"
                    f"Doctor: {booking_result['doctor']} ({booking_result['specialty']})\n"
                    f"Date: {booking_result['date']}\n"
                    f"Time: {booking_result['time']}"
                )
            else:
                reply = booking_result.get("message") or booking_result.get("error") or "The appointment could not be booked. Please try another slot."
            return reply, response.id
    raise RuntimeError("The assistant exceeded the maximum number of tool-call rounds.")
