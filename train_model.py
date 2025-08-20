# train_model.py
import pandas as pd
import joblib
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_squared_error

def train_and_save():
    # Load dataset (replace with your file)
    df = pd.read_csv("destinations.csv")

    # Example features (adjust according to your dataset)
    features = ["nights", "safety_score", "weather_score"]
    target = "budget"

    # Handle categorical columns if any
    if "season" in df.columns:
        df = pd.get_dummies(df, columns=["season"], drop_first=True)

    X = df[features]
    y = df[target]

    # Split
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42
    )

    # Train model
    model = RandomForestRegressor(n_estimators=100, random_state=42)
    model.fit(X_train, y_train)

    # Evaluate
    y_pred = model.predict(X_test)
    mse = mean_squared_error(y_test, y_pred)
    print(f"✅ Model trained. MSE: {mse:.2f}")

    # Save
    joblib.dump(model, "budget_model.joblib")
    print("💾 Model saved as budget_model.joblib")

if __name__ == "__main__":
    train_and_save()
