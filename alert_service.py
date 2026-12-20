import os
from datetime import datetime
from models import AlertLog


def format_alert_sms(patient_name, temperature, spo2, heart_rate, ecg_value, status_label):
    """Build SMS message matching the report's GSM alert format (Figure 5.5.1.9)."""
    ecg_status = "Normal" if 0.7 <= float(ecg_value) <= 1.5 else f"Abnormal ({float(ecg_value):.2f})"
    if status_label == "Healthy":
        return (
            f"Health Summary ({patient_name}):\n"
            f"Temp: {float(temperature):.1f}°C | SpO2: {float(spo2):.0f}% | "
            f"HR: {int(round(float(heart_rate)))} BPM | ECG: {ecg_status}\n"
            f"Status: Stable and Healthy. No abnormalities detected.\n"
            f"- AI IoT Health Monitoring System"
        )
    return (
        f"Health Summary ({patient_name}):\n"
        f"Temp: {float(temperature):.1f}°C | SpO2: {float(spo2):.0f}% | "
        f"HR: {int(round(float(heart_rate)))} BPM | ECG: {ecg_status}\n"
        f"Status: {status_label} - Abnormalities Detected.\n"
        f"Immediate Doctor Consultation Required.\n"
        f"- AI IoT Health Monitoring System"
    )


def send_gsm_serial_sms(phone_number, message):
    """Attempt physical GSM module AT-command SMS if GSM_SERIAL_PORT is configured."""
    serial_port = os.environ.get("GSM_SERIAL_PORT", "").strip()
    if not serial_port:
        return False, "simulated"

    try:
        import serial  # Optional dependency (pyserial) only if hardware GSM is attached
        baud = int(os.environ.get("GSM_BAUD_RATE", "9600"))
        with serial.Serial(serial_port, baud, timeout=3) as gsm:
            gsm.write(b"AT+CMGF=1\r")
            gsm.write(f'AT+CMGS="{phone_number}"\r'.encode("utf-8"))
            gsm.write(message.encode("utf-8") + b"\x1A")
        return True, f"gsm_serial:{serial_port}"
    except Exception:
        return False, "simulated"


def dispatch_health_alert(user, reading, prediction):
    """Log and dispatch an alert when abnormal/critical vitals are detected."""
    if not prediction.get("trigger_alert"):
        return None

    recipient = user.get("guardian_phone") or user.get("phone")
    if not recipient:
        return None

    sms_text = format_alert_sms(
        patient_name=user.get("name", "Patient"),
        temperature=reading["temperature"],
        spo2=reading["spo2"],
        heart_rate=reading["heart_rate"],
        ecg_value=reading["ecg_value"],
        status_label=prediction["label"],
    )

    _, mode = send_gsm_serial_sms(recipient, sms_text)
    AlertLog.create(
        user_id=user["id"],
        recipient_phone=recipient,
        status_level=prediction["label"],
        message=sms_text,
        delivery_mode=mode,
    )
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ALERT ({mode}) -> {recipient}\n{sms_text}")
    return {
        "recipient": recipient,
        "mode": mode,
        "message": sms_text,
    }
