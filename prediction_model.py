import os
import joblib
import numpy as np
from train_model import DATASET_PATH, MODEL_PATH, train_and_save_model


CATEGORY_INFO = {
    0: {
        "label": "Healthy",
        "severity": "normal",
        "suggestion": (
            "All vital parameters are within normal physiological limits. "
            "Maintain regular hydration, balanced nutrition, and routine activity."
        ),
    },
    1: {
        "label": "Fever",
        "severity": "warning",
        "suggestion": (
            "Elevated body temperature detected. Rest in a cool environment, "
            "drink plenty of fluids, monitor temperature every 2 hours, and consult a doctor if fever persists."
        ),
    },
    2: {
        "label": "Low SpO2 Warning",
        "severity": "warning",
        "suggestion": (
            "Blood oxygen saturation is below the normal 95% threshold. "
            "Sit upright, practice slow deep breathing, ensure good ventilation, and seek medical evaluation promptly."
        ),
    },
    3: {
        "label": "Health Problem",
        "severity": "warning",
        "suggestion": (
            "Irregular heart rate or ECG reading detected. Avoid physical exertion, "
            "rest calmly, re-check sensor placement, and consult a physician for cardiac evaluation."
        ),
    },
    4: {
        "label": "Critical",
        "severity": "critical",
        "suggestion": (
            "CRITICAL ABNORMALITY DETECTED across vital parameters. "
            "Immediate medical consultation or emergency care is strongly recommended. Guardian/doctor alert triggered."
        ),
    },
}


class HealthPredictor:
    """Random Forest AI predictor with primary suggestions and sensor sanity checks."""

    def __init__(self, model_path=MODEL_PATH, dataset_path=DATASET_PATH):
        self.model_path = model_path
        self.dataset_path = dataset_path
        self.model = self._load_or_train()

    def _load_or_train(self):
        if os.path.exists(self.model_path):
            return joblib.load(self.model_path)
        model, _ = train_and_save_model(self.dataset_path, self.model_path)
        return model

    @staticmethod
    def validate_readings(temperature, spo2, heart_rate, ecg_value):
        """Detect disconnected sensors or sentinel values (e.g. -999, -1)."""
        issues = []
        if temperature <= 0 or temperature > 50:
            issues.append("Temperature sensor reading out of valid range")
        if spo2 <= 0 or spo2 > 100:
            issues.append("SpO2 sensor reading invalid or finger not placed")
        if heart_rate <= 0 or heart_rate > 250:
            issues.append("Heart rate sensor reading invalid or disconnected")
        if ecg_value < 0:
            issues.append("ECG reading invalid")
        return issues

    def predict(self, temperature, spo2, heart_rate, ecg_value):
        """Classify vital parameters and return label, severity, confidence, and suggestion."""
        temp = float(temperature)
        ox = float(spo2)
        hr = float(heart_rate)
        ecg = float(ecg_value)

        sensor_issues = self.validate_readings(temp, ox, hr, ecg)
        if sensor_issues:
            return {
                "category": -1,
                "label": "Sensor Error",
                "severity": "error",
                "confidence": 0.0,
                "suggestion": (
                    "Invalid sensor reading detected (" + "; ".join(sensor_issues) + "). "
                    "Please check ESP32 sensor connections (MAX30102 finger placement / DHT11 / AD8232 leads) and retry."
                ),
                "trigger_alert": False,
            }

        features = np.array([[temp, ox, hr, ecg]])
        category = int(self.model.predict(features)[0])

        confidence = 0.0
        if hasattr(self.model, "predict_proba"):
            probs = self.model.predict_proba(features)[0]
            confidence = round(float(np.max(probs)) * 100, 1)

        # Safety clinical guardrail: escalate to Critical if life-threatening thresholds are breached
        if temp >= 40.0 or temp <= 35.0 or ox < 88.0 or hr >= 150 or hr <= 42:
            category = 4

        info = CATEGORY_INFO.get(category, CATEGORY_INFO[3])
        return {
            "category": category,
            "label": info["label"],
            "severity": info["severity"],
            "confidence": confidence,
            "suggestion": self._build_detailed_suggestion(temp, ox, hr, ecg, info["suggestion"]),
            "trigger_alert": info["severity"] in ("warning", "critical"),
        }

    @staticmethod
    def _build_detailed_suggestion(temp, ox, hr, ecg, base_suggestion):
        notes = []
        if temp > 37.5:
            notes.append(f"High temperature ({temp:.1f}°C)")
        elif temp < 35.8:
            notes.append(f"Low temperature ({temp:.1f}°C)")
        if ox < 95.0:
            notes.append(f"Low SpO2 ({ox:.1f}%)")
        if hr > 100:
            notes.append(f"Elevated heart rate ({int(round(hr))} BPM)")
        elif hr < 60:
            notes.append(f"Low heart rate ({int(round(hr))} BPM)")
        if ecg < 0.7 or ecg > 1.5:
            notes.append(f"Abnormal ECG ({ecg:.2f})")

        if not notes:
            return base_suggestion
        return f"Findings: {', '.join(notes)}. {base_suggestion}"
