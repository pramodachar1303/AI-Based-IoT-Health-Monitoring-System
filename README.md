# AI-Based IoT Health Monitoring With Primary Suggestion and Alerts

An end-to-end **AI + IoT Healthcare Monitoring System** that collects real-time physiological vitals (Temperature, SpO2, Heart Rate, and ECG) via an **ESP32 microcontroller**, streams telemetry to **ThingSpeak Cloud**, classifies patient health conditions using a **Random Forest** machine learning model, delivers **primary health suggestions** on a **Python Flask web dashboard**, and triggers **GSM/SMS emergency alerts** for abnormal readings.

---

## System Architecture

```mermaid
flowchart LR
    A["Biomedical Sensors<br/>(DHT11, MAX30102, AD8232)"] --> B["ESP32 Microcontroller<br/>+ 16x2 I2C LCD"]
    B -->|Wi-Fi HTTP| C["ThingSpeak Cloud<br/>(Patient Telemetry)"]
    B -->|UART AT Commands| D["GSM SIM800L<br/>(Emergency SMS Alerts)"]
    C <-->|REST API| E["Python Flask Backend<br/>+ SQLite Auth & History"]
    E --> F["Random Forest AI Model<br/>(Health Classification)"]
    F --> G["Web Dashboard<br/>(Live Vitals, History & Suggestions)"]
```

---

## Key Features

- **User Authentication & Patient Profiles (`/login`, `/register`)**
  - Secure account registration and login with password hashing (`werkzeug.security`), profile image upload, guardian alert contact, and per-patient ThingSpeak channel settings.
  - Automatically prompts unregistered users to create an account via `/register`.
- **Real-Time & Manual Health Monitoring (`/profile`, `/health-check`)**
  - **Live ThingSpeak Prediction**: Pulls the latest ESP32 sensor feeds (`field1`–`field4`) from ThingSpeak Cloud and runs AI evaluation.
  - **Manual Checkup**: Allows manual vital-sign entry with normal-range guidance and optional cloud sync back to ThingSpeak.
- **Random Forest AI Diagnosis & Primary Suggestions**
  - Classifies vitals into **Healthy**, **Fever**, **Low SpO2 Warning**, **Health Problem**, or **Critical** with confidence scores and actionable primary care suggestions.
  - Includes sensor-sanity validation to detect disconnected probes or invalid readings (e.g., `-999`, `-1`).
- **Automated Emergency Alert System**
  - Dispatches and logs SMS-formatted alert notifications to the registered doctor/guardian when abnormal or critical readings are detected (supports physical SIM800L GSM via serial port or simulation mode).
- **ThingSpeak Cloud Viewer (`/thingspeak`)**
  - Displays live ThingSpeak channel feed entries and lets users update their Channel ID, Read API Key, Write API Key, and emergency contact number.

---

## Tech Stack

- **Backend & Web Frontend**: Python, Flask, Jinja2, HTML5, CSS3, Bootstrap 5
- **Machine Learning**: Scikit-learn (`RandomForestClassifier`), Pandas, NumPy, Joblib
- **Database & Cloud**: SQLite (`healthcare.db`), ThingSpeak IoT Cloud REST API
- **Embedded Hardware**: ESP32, DHT11, MAX30102, AD8232 ECG, 16x2 I2C LCD, SIM800L GSM (Arduino C++)

---

## Project Structure

```text
AI-monitered-health-system/
├── app.py                     # Main Flask application & routes
├── database.py                # SQLite schema initialization
├── models.py                  # User, HealthParameter, and AlertLog models
├── prediction_model.py        # Random Forest predictor & suggestion engine
├── train_model.py             # Model training & evaluation script
├── dataset.csv                # Labeled vital-sign dataset
├── thingspeak_client.py       # ThingSpeak Cloud REST API client
├── alert_service.py           # GSM/SMS alert formatter & dispatcher
├── test_system.py             # Automated unit & integration tests
├── requirements.txt           # Python dependencies
├── .env.example               # Environment variable template
├── esp32/
│   └── esp32_health_monitor/
│       └── esp32_health_monitor.ino  # ESP32 Arduino IDE firmware
├── static/
│   ├── css/style.css
│   ├── images/default_avatar.svg
│   └── uploads/
└── templates/
    ├── base.html
    ├── login.html
    ├── register.html
    ├── profile.html
    ├── health_check.html
    └── thingspeak.html
```

---

## Getting Started

### 1. Software Setup (Python / Flask)

```powershell
# Clone repository and enter directory
cd AI-monitered-health-system

# Create and activate virtual environment
python -m venv venv
.\venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt

# Configure environment variables (optional, or configure via UI)
copy .env.example .env

# Run automated tests
python test_system.py

# Start the web application
python app.py
```

Open `http://127.0.0.1:5000` in your browser, register a patient account, and try **Manual Checkup** or **Live Prediction (ThingSpeak)**.

### 2. Hardware Setup (ESP32 in Arduino IDE)

Open [esp32_health_monitor.ino](esp32/esp32_health_monitor/esp32_health_monitor.ino) in Arduino IDE:

- **Libraries**: `SparkFun MAX3010x`, `DHT sensor library`, `LiquidCrystal I2C`, `ThingSpeak`
- **Pin Mapping**:
  - `DHT11` Data -> `GPIO 4`
  - `MAX30102` & `16x2 I2C LCD (0x27)` -> `SDA = GPIO 21`, `SCL = GPIO 22`
  - `AD8232 ECG` Analog Output -> `GPIO 34` (ADC1)
  - Optional `SIM800L GSM` -> `RX = GPIO 16`, `TX = GPIO 17`
- Replace `YOUR_WIFI_SSID`, `YOUR_WIFI_PASSWORD`, `channelID`, and `YOUR_THINGSPEAK_WRITE_API_KEY` before flashing.

---

> **Disclaimer**: This is an academic/educational prototype. AI predictions and primary suggestions are advisory only and do not substitute professional medical diagnosis.
