# Food Redistribution Intelligence Platform

An AI-powered food redistribution prototype that predicts donation urgency and recommends suitable NGOs to help prioritize food donations before they expire.

## Project Overview

Food donations are time-sensitive. This project explores how machine learning can help prioritize donations based on expiry time, perishability, delivery conditions, food quantity, and NGO capacity.

The system combines an ML prediction pipeline with a Streamlit dashboard and NGO recommendation functionality.

**Dataset:** Synthetic data generated for experimentation. Model performance should not be interpreted as validated real-world performance.

## Key Features

- Synthetic food donation data generation
- Feature engineering and urgency classification
- Logistic Regression with polynomial features
- Cross-validation and business-focused threshold optimization
- Precision-constrained threshold selection (minimum precision: 90%)
- Model evaluation and coefficient reports
- NGO recommendation based on capacity, distance, and efficiency
- Streamlit dashboard
- PDF donation reports
- MLflow experiment-tracking integration

## Machine Learning Approach

The model predicts whether a food donation is urgent.

The threshold selection strategy prioritizes recall while maintaining a minimum cross-validation precision of 90%.

This reflects the project's business objective: reduce the number of genuinely urgent donations that are missed.

### Latest Test Results

| Metric | Result |
|---|---:|
| Precision | 91.28% |
| Recall | 98.31% |
| F1 Score | 94.66% |
| ROC-AUC | 96.42% |
| Average Precision | 99.25% |
| Accuracy | 90.80% |
| Specificity | 54.12% |
| Selected Threshold | 0.05 |

**Evaluation note:** These results come from a held-out test split of synthetic data. Real-world validation is required before operational use.

The selected threshold was chosen using out-of-fold predictions on the training split, with a minimum precision constraint of 0.90.

## Project Structure

```text
foodRedistributionProject/
|
|-- app/
|   |-- api.py
|   |-- streamlit_app.py
|
|-- artifacts/
|   |-- plots/
|   |-- reports/
|
|-- src/
|   |-- data/
|   |-- evaluation/
|   |-- features/
|   |-- models/
|   |-- utils/
|
|-- main.py
|-- requirements.txt
|-- README.md
|-- .gitignore
```

## Installation

Clone the repository:

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
cd foodRedistributionProject
```

Create a virtual environment:

```bash
python -m venv .venv
```

Activate it on Windows:

```bash
.venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

## Run the ML Pipeline

```bash
python main.py
```

This generates synthetic data, engineers features, trains the model, evaluates its performance, and saves model and report artifacts locally.

## Run the Streamlit Dashboard

After running the ML pipeline:

```bash
streamlit run app/streamlit_app.py
```

## Limitations and Future Improvements

- Validate the model using real food donation data.
- Compare baseline and polynomial models.
- Improve probability calibration and threshold robustness.
- Enhance NGO matching using delivery time and food expiry constraints.
- Strengthen automated testing and API integration.
- Improve reproducibility and deployment using Docker.

## Technologies

Python | Pandas | NumPy | Scikit-learn | Streamlit | MLflow | Matplotlib | Joblib

## Project Status

Actively under development.
