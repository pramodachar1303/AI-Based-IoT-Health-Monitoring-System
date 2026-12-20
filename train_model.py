import os
import random
import csv
import joblib
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, classification_report

DATASET_PATH = os.path.join(os.path.dirname(__file__), "dataset.csv")
MODEL_PATH = os.path.join(os.path.dirname(__file__), "rf_model.pkl")


def generate_dataset(output_path=DATASET_PATH, samples_per_class=200, seed=42):
    """Generate a clinically grounded synthetic dataset matching dataset.csv schema."""
    rng = random.Random(seed)
    rows = []

    # 0: Healthy (Normal vital parameters)
    for _ in range(samples_per_class):
        rows.append([
            round(rng.uniform(36.1, 37.4), 4),
            round(rng.uniform(95.0, 100.0), 4),
            rng.randint(60, 99),
            round(rng.uniform(0.75, 1.25), 4),
            0,
        ])

    # 1: Fever (Elevated temperature, otherwise stable or mildly elevated HR)
    for _ in range(samples_per_class):
        rows.append([
            round(rng.uniform(37.6, 39.8), 4),
            round(rng.uniform(94.0, 99.5), 4),
            rng.randint(75, 118),
            round(rng.uniform(0.75, 1.35), 4),
            1,
        ])

    # 2: Low SpO2 / Respiratory Warning (SpO2 below 94%)
    for _ in range(samples_per_class):
        rows.append([
            round(rng.uniform(36.0, 38.2), 4),
            round(rng.uniform(86.0, 93.8), 4),
            rng.randint(70, 125),
            round(rng.uniform(0.70, 1.40), 4),
            2,
        ])

    # 3: Health Problem / Cardiac Irregularity (Abnormal HR or ECG)
    for _ in range(samples_per_class):
        abnormal_hr = rng.choice([rng.randint(40, 54), rng.randint(115, 165)])
        abnormal_ecg = rng.choice([
            round(rng.uniform(0.20, 0.65), 4),
            round(rng.uniform(1.55, 6.50), 4),
        ])
        rows.append([
            round(rng.uniform(36.0, 38.5), 4),
            round(rng.uniform(92.0, 99.0), 4),
            abnormal_hr,
            abnormal_ecg,
            3,
        ])

    # 4: Critical Condition (Severe hypothermia/hyperpyrexia, severe hypoxemia, or multi-vital collapse)
    for _ in range(samples_per_class):
        critical_temp = rng.choice([
            round(rng.uniform(33.5, 35.4), 4),
            round(rng.uniform(39.9, 42.0), 4),
        ])
        rows.append([
            critical_temp,
            round(rng.uniform(72.0, 88.5), 4),
            rng.choice([rng.randint(30, 48), rng.randint(145, 185)]),
            rng.choice([round(rng.uniform(0.05, 0.45), 4), round(rng.uniform(2.50, 9.50), 4)]),
            4,
        ])

    rng.shuffle(rows)
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["temperature", "spo2", "heart_rate", "ecg_value", "category"])
        writer.writerows(rows)

    return output_path


def train_and_save_model(dataset_path=DATASET_PATH, model_path=MODEL_PATH):
    """Train RandomForestClassifier on dataset.csv and save to rf_model.pkl."""
    if not os.path.exists(dataset_path):
        generate_dataset(dataset_path)

    df = pd.read_csv(dataset_path)
    feature_cols = ["temperature", "spo2", "heart_rate", "ecg_value"]
    X = df[feature_cols]
    y = df["category"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    model = RandomForestClassifier(
        n_estimators=150,
        max_depth=12,
        random_state=42,
    )
    model.fit(X_train, y_train)

    y_pred = model.predict(X_test)
    acc = accuracy_score(y_test, y_pred)
    print(f"Random Forest Model Accuracy: {acc * 100:.2f}%")
    print(classification_report(y_test, y_pred))

    joblib.dump(model, model_path)
    print(f"Saved trained model to {model_path}")
    return model, acc


if __name__ == "__main__":
    generate_dataset()
    train_and_save_model()
