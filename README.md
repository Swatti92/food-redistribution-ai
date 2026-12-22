# FoodRescue AI

**An AI-powered food redistribution platform that connects surplus food donors with suitable NGOs before food expires.**

FoodRescue AI predicts donation urgency, automatically matches food donations with eligible NGOs, and manages the offer and reassignment process. Donors can track their donations, NGOs can manage incoming offers and pickups, and administrators handle unmatched donations and operational exceptions.

[![CI](https://github.com/Swatti92/food-redistribution-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/Swatti92/food-redistribution-ai/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11-blue)
![License](https://img.shields.io/badge/License-MIT-green)

## Application Screenshots

| Login | Donor Donation | Donor Progress |
|---|---|---|
| ![Login](https://raw.githubusercontent.com/Swatti92/food-redistribution-ai/polish-v1/docs/screenshots/login.png) | ![Donor Donation](https://raw.githubusercontent.com/Swatti92/food-redistribution-ai/polish-v1/docs/screenshots/donor-donate.png) | ![Donor Progress](https://raw.githubusercontent.com/Swatti92/food-redistribution-ai/polish-v1/docs/screenshots/donor-progress.png) |

| NGO Inbox | Admin Dashboard |
|---|---|
| ![NGO Inbox](https://raw.githubusercontent.com/Swatti92/food-redistribution-ai/polish-v1/docs/screenshots/ngo-inbox.png) | ![Admin Dashboard](https://raw.githubusercontent.com/Swatti92/food-redistribution-ai/polish-v1/docs/screenshots/admin-attention.png) |

## Key Features

### Donor Portal
- Create an account and submit surplus food donations.
- Provide food category, quantity, expiry information and pickup address.
- Track donation progress and matching status.
- Cancel eligible donations before pickup.
- View personal donation and impact summaries.

### NGO Portal
- View dashboard statistics and incoming donation offers.
- Receive offer notifications with countdowns and alarm alerts.
- Accept or decline offers with a reason.
- View pickup information and donor contact details after accepting an offer.
- Manage available capacity, city, accepted food categories and availability.
- Track completed donations, donation history and impact statistics.

### Administrator Portal
- Monitor donations that could not be automatically matched.
- Retry matching for unmatched donations.
- Manage NGO settings and accounts.
- Create, deactivate and reset user accounts.
- Review donation activity through recorded events and audit history.

## How the Matching Engine Works

The matching engine automates the donation assignment process.

1. **Urgency prediction:** A trained scikit-learn model estimates donation urgency using food expiry, perishability, quantity and delivery-related features.
2. **NGO eligibility:** The system filters NGOs based on active status, accepted food categories and available capacity.
3. **NGO ranking:** Eligible NGOs are ranked using matching factors:
   - City match: 35%
   - NGO efficiency: 30%
   - Available capacity: 20%
   - Current workload: 15%
4. **Offer creation:** The highest-ranked eligible NGO receives an offer. The response deadline is 15 minutes for urgent donations and 60 minutes for other donations.
5. **Automatic reassignment:** If an NGO declines or an offer expires, the system can offer the donation to the next eligible NGO.
6. **Exception handling:** If no suitable NGO is available, the donation is marked unmatched for administrator attention.

Capacity reservation and assignment updates are handled through database transactions to protect against conflicting assignments.

A background process checks for expired offers every 20 seconds.

## Donation Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Offered: Donation submitted and matched
    Offered --> Accepted: NGO accepts
    Offered --> Offered: Declined or expired; next NGO
    Offered --> Unmatched: No eligible NGO remains
    Unmatched --> Offered: Retry matching
    Accepted --> Collected: NGO completes pickup
    Offered --> Cancelled: Donor cancels
    Accepted --> Cancelled: Eligible cancellation
    Collected --> [*]
```

## System Architecture

FoodRescue AI uses a modular architecture separating the user interface, API, machine learning model, matching engine and database.

```mermaid
flowchart TD
    D[Donor] --> UI
    N[NGO] --> UI
    A[Administrator] --> UI

    UI[Streamlit Role-Based Interface]
    UI -->|REST API and Bearer Token| API[FastAPI Backend]

    API --> AUTH[Authentication and Role Guards]
    API --> ML[Scikit-learn Urgency Model]
    API --> MATCH[Automatic Matching Engine]

    AUTH --> DB[(PostgreSQL)]
    MATCH --> DB
    API --> DB

    BG[Background Offer Expiry Sweeper] --> MATCH
```

### Main Components

| Component | Responsibility |
|---|---|
| Streamlit | User interface and role-specific dashboards |
| FastAPI | Backend API and application endpoints |
| Authentication | Password hashing, JWT authentication and role validation |
| Matching Engine | NGO eligibility, ranking, offers and reassignment |
| Machine Learning | Donation urgency prediction |
| PostgreSQL | Users, NGOs, donations, assignments and event records |
| Background Sweeper | Checks expired offers and triggers reassignment |
| MLflow | Experiment tracking during model training |

## Database Design

The application uses PostgreSQL to manage user accounts, NGO information, donations, assignments and donation events.

```mermaid
erDiagram
    USERS ||--o{ DONATIONS : submits
    NGOS ||--o{ USERS : has
    DONATIONS ||--o{ DONATION_ASSIGNMENTS : receives
    NGOS ||--o{ DONATION_ASSIGNMENTS : handles
    DONATIONS ||--o{ DONATION_EVENTS : records
```

Database schema changes are managed through numbered SQL migrations in the `migrations/` directory.

## Machine Learning Model

The project uses a Logistic Regression classification pipeline with polynomial feature engineering.

### Training Pipeline

1. Prepare the donation dataset.
2. Generate and engineer relevant features.
3. Split the dataset using stratified sampling.
4. Apply polynomial feature transformation.
5. Standardize the features.
6. Train a Logistic Regression classifier.
7. Use stratified cross-validation to select a decision threshold.
8. Evaluate the model on held-out test data.
9. Save the trained model and threshold using Joblib.
10. Track experiments using MLflow.

### Model Evaluation

The training dataset is **synthetic**. Its urgency labels are generated using a predefined rule-based formula with added noise. Therefore, high evaluation scores show how well the model learns the generated labels; they do not establish real-world prediction performance.

The following results are from the project's held-out evaluation:

| Model | Precision | Recall | F1 | ROC-AUC |
|---|---:|---:|---:|---:|
| Always urgent | 0.830 | 1.000 | 0.907 | N/A |
| Expires within 16 hours | 0.965 | 0.201 | 0.333 | 0.592 |
| Expires within 16 hours or highly perishable | 0.926 | 0.454 | 0.610 | 0.633 |
| Plain Logistic Regression | 0.979 | 0.881 | 0.927 | 0.959 |
| **Project model** | **0.913** | **0.983** | **0.947** | **0.964** |

The project model uses polynomial features and a decision threshold of 0.05. This threshold favours recall, helping identify more urgent donations, at the cost of lower specificity.

**Important limitation:** Real donation outcome data is needed to validate the model's practical performance.

## Security

Security measures implemented in the application include:

- Password hashing using salted PBKDF2-SHA256 with 310,000 iterations.
- Signed JWT authentication tokens with a 60-minute expiry.
- Database-backed role validation on requests.
- Separate donor, NGO and administrator access controls.
- Failed-login protection.
- Request validation using Pydantic.
- Parameterized SQL queries.
- Restricted access to donor contact details until an NGO accepts an offer.
- Database schema changes through numbered migrations.

## Technology Stack

| Area | Technologies |
|---|---|
| Programming Language | Python 3.11 |
| Frontend | Streamlit |
| Backend | FastAPI |
| Database | PostgreSQL 17 |
| Machine Learning | Scikit-learn, NumPy, Pandas |
| Model Storage | Joblib |
| Experiment Tracking | MLflow |
| Authentication | PyJWT |
| Testing | Pytest, HTTPX |
| Deployment | Docker, Docker Compose |
| CI | GitHub Actions |
| Visualization | Matplotlib |

## Project Structure

```text
foodRedistributionProject/
│
├── app/
│   ├── api.py
│   ├── auth.py
│   ├── matching.py
│   ├── routers/
│   │   ├── account.py
│   │   ├── admin.py
│   │   ├── alerts.py
│   │   ├── donor.py
│   │   ├── ngo.py
│   │   └── shared.py
│   └── ui/
│       ├── views/
│       │   ├── admin.py
│       │   ├── donor.py
│       │   └── ngo.py
│       ├── api_client.py
│       ├── components.py
│       └── alarm.py
│
├── artifacts/
│   ├── models/
│   │   ├── model.pkl
│   │   └── threshold.pkl
│   ├── plots/
│   └── reports/
│
├── data/
├── db/
│   └── init/
├── docs/
│   └── screenshots/
├── migrations/
│   ├── 001_roles_and_donor_link.sql
│   ├── 002_auto_matching.sql
│   └── 003_ngo_metrics.sql
├── scripts/
├── src/
├── tests/
│
├── .env.example
├── .env.docker.example
├── .gitignore
├── Dockerfile
├── docker-compose.yml
├── main.py
├── requirements.txt
├── requirements-dev.txt
└── README.md
```

## Installation and Setup

### Requirements

- Python 3.11
- PostgreSQL
- Git
- Docker and Docker Compose (for Docker setup)

### Option 1: Run with Docker

Clone the repository:

```bash
git clone https://github.com/Swatti92/food-redistribution-ai.git
cd food-redistribution-ai
```

Create the Docker environment file:

```bash
cp .env.docker.example .env.docker
```

Edit `.env.docker` and replace the example database password and JWT secret with secure values.

Build and start the application:

```bash
docker compose --env-file .env.docker up --build
```

In a second terminal, seed the demo data and create an administrator:

```bash
docker compose --env-file .env.docker exec api python scripts/seed_demo.py

docker compose --env-file .env.docker exec api python scripts/create_user.py --username admin --role admin
```

Open the application:

```text
http://localhost:8501
```

NGO accounts can be created using the user creation script with the appropriate NGO ID.

### Option 2: Run Locally on Windows

Clone the repository and enter the project directory:

```powershell
git clone https://github.com/Swatti92/food-redistribution-ai.git
cd food-redistribution-ai
```

Create and activate a virtual environment:

```powershell
python -m venv .venv
.venv\Scripts\activate
```

Install dependencies:

```powershell
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

Create your environment file:

```powershell
Copy-Item .env.example .env
```

Edit `.env` and configure your PostgreSQL connection and JWT secret.

Train the urgency model and generate its saved artifacts:

```powershell
python main.py
```

Apply database migrations:

```powershell
python scripts\migrate.py
```

Generate the administrator password hash:

```powershell
python scripts\hash_password.py
```

Copy the printed `APP_ADMIN_PASSWORD_HASH` value into `.env`, and configure the administrator username as required.

Start the FastAPI backend in the first terminal:

```powershell
python -m uvicorn app.api:app --port 8000
```

Start the Streamlit application in a second terminal:

```powershell
python -m streamlit run app\streamlit_app.py
```

## Testing

Install development dependencies:

```powershell
pip install -r requirements-dev.txt
```

Run the automated tests:

```powershell
pytest -q
```

The test suite covers:

- Authentication and access control.
- Role separation.
- Administrator endpoint protection.
- NGO and donor portal operations.
- Automatic matching and reassignment.
- Offer expiry and cancellation.
- Capacity accounting.
- Machine learning feature pipeline.

**Latest verified result: 58 tests passed.**

Tests require a separate test database with a `_test` database name. The test suite checks this requirement to prevent accidental execution against a non-test database.

GitHub Actions runs the automated test suite against PostgreSQL during CI.

## Limitations and Future Improvements

- The urgency model currently uses synthetic training data. Real donation data is required for practical validation.
- Distance, traffic and weather features use fixed defaults. Future work can incorporate map coordinates and estimated travel times.
- Notifications are currently in-app. Email, SMS or WhatsApp notifications could improve response times.
- Login lockout is process-local and resets when the API restarts. A shared store would be more suitable for production.
- A public production deployment with HTTPS and a reverse proxy remains future work.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE).
