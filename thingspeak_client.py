import os
import requests

DEFAULT_CHANNEL_ID = os.environ.get("THINGSPEAK_CHANNEL_ID", "")
DEFAULT_READ_API_KEY = os.environ.get("THINGSPEAK_READ_API_KEY", "")
DEFAULT_WRITE_API_KEY = os.environ.get("THINGSPEAK_WRITE_API_KEY", "")
THINGSPEAK_BASE_URL = "https://api.thingspeak.com"


def _to_float(val, default=0.0):
    try:
        if val is None or str(val).strip() == "":
            return default
        return float(val)
    except (TypeError, ValueError):
        return default


class ThingSpeakClient:
    """REST client for reading ESP32 sensor feeds and uploading patient records to ThingSpeak."""

    def __init__(self, channel_id=None, read_api_key=None, write_api_key=None, timeout=8):
        self.channel_id = (channel_id or DEFAULT_CHANNEL_ID).strip()
        self.read_api_key = (read_api_key if read_api_key is not None else DEFAULT_READ_API_KEY).strip()
        self.write_api_key = (write_api_key if write_api_key is not None else DEFAULT_WRITE_API_KEY).strip()
        self.timeout = timeout

    def fetch_recent_feeds(self, results=10):
        """Fetch recent feed entries from ThingSpeak channel."""
        if not self.channel_id:
            return {"ok": False, "error": "ThingSpeak Channel ID is not configured.", "feeds": []}

        url = f"{THINGSPEAK_BASE_URL}/channels/{self.channel_id}/feeds.json"
        params = {"results": results}
        if self.read_api_key:
            params["api_key"] = self.read_api_key

        try:
            resp = requests.get(url, params=params, timeout=self.timeout)
            if resp.status_code != 200:
                return {
                    "ok": False,
                    "error": f"ThingSpeak returned HTTP {resp.status_code}. Check Channel ID or Read API Key.",
                    "feeds": [],
                }
            payload = resp.json()
            channel_info = payload.get("channel", {})
            raw_feeds = payload.get("feeds", [])
            parsed_feeds = []
            for feed in raw_feeds:
                parsed_feeds.append(
                    {
                        "entry_id": feed.get("entry_id"),
                        "created_at": feed.get("created_at"),
                        "temperature": _to_float(feed.get("field1")),
                        "spo2": _to_float(feed.get("field2")),
                        "heart_rate": int(round(_to_float(feed.get("field3")))),
                        "ecg_value": _to_float(feed.get("field4")),
                        "patient_tag": feed.get("field5") or "",
                        "status": feed.get("field6") or "",
                    }
                )
            return {
                "ok": True,
                "channel": channel_info,
                "feeds": parsed_feeds,
            }
        except requests.RequestException as exc:
            return {
                "ok": False,
                "error": f"Could not connect to ThingSpeak Cloud: {exc}",
                "feeds": [],
            }

    def fetch_latest_reading(self):
        """Fetch the single latest sensor reading from ThingSpeak."""
        res = self.fetch_recent_feeds(results=1)
        if not res["ok"]:
            return {"ok": False, "error": res["error"], "reading": None}
        if not res["feeds"]:
            return {
                "ok": False,
                "error": "No sensor entries found in this ThingSpeak channel yet.",
                "reading": None,
            }
        return {"ok": True, "reading": res["feeds"][-1], "channel": res.get("channel", {})}

    def upload_patient_record(
        self,
        temperature,
        spo2,
        heart_rate,
        ecg_value,
        patient_email="",
        prediction_label="",
    ):
        """Push patient vital signs and prediction status to ThingSpeak Cloud."""
        if not self.write_api_key:
            return {"ok": False, "error": "ThingSpeak Write API Key is not configured."}

        url = f"{THINGSPEAK_BASE_URL}/update"
        params = {
            "api_key": self.write_api_key,
            "field1": round(float(temperature), 2),
            "field2": round(float(spo2), 2),
            "field3": int(round(float(heart_rate))),
            "field4": round(float(ecg_value), 3),
        }
        if patient_email:
            params["field5"] = patient_email
        if prediction_label:
            params["field6"] = prediction_label
            params["status"] = f"Patient: {patient_email or 'Unknown'} | Status: {prediction_label}"

        try:
            resp = requests.get(url, params=params, timeout=self.timeout)
            text = resp.text.strip()
            if resp.status_code == 200 and text.isdigit() and int(text) > 0:
                return {"ok": True, "entry_id": text}
            if text == "0":
                return {
                    "ok": False,
                    "error": "ThingSpeak rate limit (15s interval on free tier). Saved locally.",
                }
            return {"ok": False, "error": f"ThingSpeak upload returned: {text or resp.status_code}"}
        except requests.RequestException as exc:
            return {"ok": False, "error": f"ThingSpeak upload failed: {exc}"}
