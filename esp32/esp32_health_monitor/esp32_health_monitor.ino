/*
 * AI-Based IoT Health Monitoring With Primary Suggestion And Alerts
 * ESP32 Firmware (Arduino IDE)
 *
 * Sensors & Peripherals:
 *  - DHT11 (Body Temperature & Humidity) -> GPIO 4
 *  - MAX30102 / MAX30105 (Heart Rate & SpO2) -> I2C (SDA=21, SCL=22)
 *  - AD8232 (ECG Sensor) -> Analog GPIO 34 (ADC1)
 *  - 16x2 I2C LCD Display (0x27) -> I2C (SDA=21, SCL=22)
 *  - Optional GSM Module (SIM800L) -> Serial2 (RX=16, TX=17)
 *
 * ThingSpeak Fields (matches Python backend thingspeak_client.py):
 *  - Field 1: Temperature (°C)
 *  - Field 2: SpO2 (%)
 *  - Field 3: Heart Rate (BPM)
 *  - Field 4: ECG Value (V / normalized)
 */

#include <Wire.h>
#include <MAX30105.h>
#include "heartRate.h"
#include "spo2_algorithm.h"
#include <DHT.h>
#include <LiquidCrystal_I2C.h>
#include <WiFi.h>
#include <ThingSpeak.h>

// WiFi Credentials (update with your WiFi / mobile hotspot)
const char* ssid = "YOUR_WIFI_SSID";
const char* password = "YOUR_WIFI_PASSWORD";
WiFiClient client;

// ThingSpeak Channel Configuration (replace with your channel credentials)
unsigned long channelID = 0000000;
const char* writeAPIKey = "YOUR_THINGSPEAK_WRITE_API_KEY";

// Auxiliary Control Pins (from hardware prototype)
const int m1 = 12;
const int m2 = 14;
const int buttonPin = 23;

// DHT11 Configuration
#define DHTPIN 4
#define DHTTYPE DHT11
DHT dht(DHTPIN, DHTTYPE);

// AD8232 ECG Configuration (ADC1 pin so it works reliably alongside WiFi)
#define ECG_PIN 34
#define ECG_LO_PLUS 32
#define ECG_LO_MINUS 33

// LCD (I2C address may be 0x27 or 0x3F)
LiquidCrystal_I2C lcd(0x27, 16, 2);

// MAX30102 / MAX30105 Configuration
MAX30105 particleSensor;
#define BUFFER_SIZE 100
uint32_t irBuffer[BUFFER_SIZE];
uint32_t redBuffer[BUFFER_SIZE];
int32_t spo2Value = 0;
int8_t validSPO2 = 0;
int32_t heartRateValue = 0;
int8_t validHeartRate = 0;

// BPM Averaging
#define RATE_SIZE 4
byte rates[RATE_SIZE];
byte rateSpot = 0;
long lastBeat = 0;
float beatsPerMinute = 0;
int beatAvg = 0;

// Optional GSM SIM800L (UART2)
HardwareSerial gsmSerial(2);
const char* emergencyPhone = "+91XXXXXXXXXX";  // Update guardian/doctor phone
const bool ENABLE_GSM_SMS = false;             // Set true when SIM800L is connected

unsigned long lastUploadMs = 0;
const unsigned long UPLOAD_INTERVAL_MS = 16000;  // ThingSpeak free-tier min is 15s
unsigned long lastSmsAlertMs = 0;
const unsigned long SMS_COOLDOWN_MS = 60000;

void connectWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;

  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("Connecting WiFi");
  Serial.print("Connecting to WiFi: ");
  Serial.println(ssid);

  WiFi.mode(WIFI_STA);
  WiFi.begin(ssid, password);

  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 25) {
    delay(500);
    Serial.print(".");
    attempts++;
  }

  lcd.clear();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("\nWiFi Connected! IP: " + WiFi.localIP().toString());
    lcd.setCursor(0, 0);
    lcd.print("WiFi Connected");
    delay(1000);
  } else {
    Serial.println("\nWiFi Connection Failed (will retry)");
    lcd.setCursor(0, 0);
    lcd.print("WiFi Failed");
    delay(1000);
  }
}

void sendGsmAlert(float tempC, float spo2, int hr, float ecgVal) {
  if (!ENABLE_GSM_SMS) return;
  if (millis() - lastSmsAlertMs < SMS_COOLDOWN_MS) return;

  lastSmsAlertMs = millis();
  String msg = "ALERT! Abnormal Vitals - Temp: " + String(tempC, 1) +
               "C | SpO2: " + String(spo2, 0) +
               "% | HR: " + String(hr) +
               " BPM | ECG: " + String(ecgVal, 2) +
               ". Immediate medical attention required.";

  gsmSerial.println("AT+CMGF=1");
  delay(300);
  gsmSerial.print("AT+CMGS=\"");
  gsmSerial.print(emergencyPhone);
  gsmSerial.println("\"");
  delay(300);
  gsmSerial.print(msg);
  delay(200);
  gsmSerial.write(26);  // Ctrl+Z
  delay(1000);

  Serial.println("GSM SMS Alert sent.");
}

float readECGVoltage() {
  // Sample 10 quick readings and average to reduce noise
  long sum = 0;
  for (int i = 0; i < 10; i++) {
    sum += analogRead(ECG_PIN);
    delay(2);
  }
  float avgRaw = sum / 10.0;
  // Convert 12-bit ADC (0-4095) to 0.0 - 3.3V range
  return (avgRaw / 4095.0) * 3.3;
}

void readMAX30102(int &outHR, float &outSpO2) {
  long irValue = particleSensor.getIR();

  if (irValue < 50000) {
    // Finger not placed on sensor
    outHR = -1;
    outSpO2 = -999.0;
    return;
  }

  for (byte i = 0; i < BUFFER_SIZE; i++) {
    while (!particleSensor.available()) {
      particleSensor.check();
    }
    redBuffer[i] = particleSensor.getRed();
    irBuffer[i] = particleSensor.getIR();
    particleSensor.nextSample();
  }

  maxim_heart_rate_and_oxygen_saturation(
    irBuffer, BUFFER_SIZE, redBuffer,
    &spo2Value, &validSPO2, &heartRateValue, &validHeartRate
  );

  if (validHeartRate == 1 && heartRateValue > 30 && heartRateValue < 220) {
    outHR = (int)heartRateValue;
  } else if (beatAvg > 30 && beatAvg < 220) {
    outHR = beatAvg;
  } else {
    outHR = -1;
  }

  if (validSPO2 == 1 && spo2Value >= 50 && spo2Value <= 100) {
    outSpO2 = (float)spo2Value;
  } else {
    outSpO2 = -999.0;
  }
}

void setup() {
  Serial.begin(115200);
  Wire.begin(21, 22);

  pinMode(m1, OUTPUT);
  pinMode(m2, OUTPUT);
  pinMode(buttonPin, INPUT_PULLUP);
  pinMode(ECG_PIN, INPUT);

  // Initialize LCD
  lcd.init();
  lcd.backlight();
  lcd.setCursor(0, 0);
  lcd.print("AI Health System");
  lcd.setCursor(0, 1);
  lcd.print("Initializing...");

  // Initialize DHT11
  dht.begin();

  // Initialize MAX30102 / MAX30105
  if (!particleSensor.begin(Wire, I2C_SPEED_FAST)) {
    Serial.println("MAX30102 was not found. Check wiring/power.");
    lcd.clear();
    lcd.print("MAX30102 Error!");
  } else {
    particleSensor.setup(60, 4, 2, 100, 411, 4096);
    particleSensor.setPulseAmplitudeRed(0x0A);
    particleSensor.setPulseAmplitudeGreen(0);
  }

  // Optional GSM Serial2
  if (ENABLE_GSM_SMS) {
    gsmSerial.begin(9600, SERIAL_8N1, 16, 17);
  }

  connectWiFi();
  ThingSpeak.begin(client);
}

void loop() {
  // Continuously update pulse beat detection
  long irValue = particleSensor.getIR();
  if (checkForBeat(irValue)) {
    long delta = millis() - lastBeat;
    lastBeat = millis();
    beatsPerMinute = 60.0 / (delta / 1000.0);
    if (beatsPerMinute < 255 && beatsPerMinute > 20) {
      rates[rateSpot++] = (byte)beatsPerMinute;
      rateSpot %= RATE_SIZE;
      beatAvg = 0;
      for (byte x = 0; x < RATE_SIZE; x++) beatAvg += rates[x];
      beatAvg /= RATE_SIZE;
    }
  }

  // Periodically sample all sensors, display on LCD, and upload to ThingSpeak
  if (millis() - lastUploadMs >= UPLOAD_INTERVAL_MS) {
    lastUploadMs = millis();

    float temperature = dht.readTemperature();
    if (isnan(temperature)) {
      Serial.println("Failed to read from DHT11 sensor!");
      temperature = -999.0;
    }

    int heartRate = -1;
    float spo2 = -999.0;
    readMAX30102(heartRate, spo2);

    float ecgVal = readECGVoltage();

    // Print to Serial Monitor
    Serial.printf("Temp: %.1f C | SpO2: %.1f %% | HR: %d BPM | ECG: %.2f V\n",
                  temperature, spo2, heartRate, ecgVal);

    // Update 16x2 LCD Display
    lcd.clear();
    lcd.setCursor(0, 0);
    lcd.print("T:");
    lcd.print(temperature, 1);
    lcd.print("C O2:");
    if (spo2 > 0) lcd.print((int)spo2);
    else lcd.print("--");
    lcd.print("%");

    lcd.setCursor(0, 1);
    lcd.print("HR:");
    if (heartRate > 0) lcd.print(heartRate);
    else lcd.print("--");
    lcd.print(" ECG:");
    lcd.print(ecgVal, 2);

    // Check basic critical thresholds for local GSM alert
    bool validReadings = (temperature > 0 && spo2 > 0 && heartRate > 0);
    if (validReadings && (temperature >= 38.0 || spo2 < 94.0 || heartRate > 120 || heartRate < 50)) {
      sendGsmAlert(temperature, spo2, heartRate, ecgVal);
    }

    // Upload to ThingSpeak Cloud
    connectWiFi();
    if (WiFi.status() == WL_CONNECTED) {
      ThingSpeak.setField(1, temperature);
      ThingSpeak.setField(2, spo2);
      ThingSpeak.setField(3, heartRate);
      ThingSpeak.setField(4, ecgVal);

      int httpCode = ThingSpeak.writeFields(channelID, writeAPIKey);
      if (httpCode == 200) {
        Serial.println("ThingSpeak channel update successful.");
      } else {
        Serial.println("ThingSpeak update error. HTTP code: " + String(httpCode));
      }
    }
  }
}
