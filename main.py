from src.data.generator import generate_data
from src.features.feature_engineering import build_features
from src.features.target import create_target
from src.models.train_model import train_model
from src.evaluation.evaluate import create_reports

print("🚀 FOOD REDISTRIBUTION ML PIPELINE STARTED")

df = generate_data()
print("✅ Data Generated")

df = build_features(df)
print("✅ Features Created")

df = create_target(df)
print("✅ Target Created")

pipeline, metrics, threshold, X_test, y_test, probs = train_model(df)

create_reports(
    pipeline,
    df.drop(columns=["urgent"]),
    metrics
)

print("\n🎯 FINAL RESULTS")
print(metrics)

print("\n✅ PIPELINE COMPLETED SUCCESSFULLY")