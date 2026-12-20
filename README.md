# FoodRescue AI

**Automatically match surplus food to the right NGO before it spoils.**
Donors submit food in under a minute. The system predicts how urgent it is, offers it to the best NGO, and moves to the next one if they decline or do not reply in time. Administrators only handle the exceptions.

[![CI](https://github.com/Swatti92/food-redistribution-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/Swatti92/food-redistribution-ai/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11-blue)
![License](https://img.shields.io/badge/license-MIT-green)

| Sign in | Donor | NGO | Admin |
|---|---|---|---|
| ![Login](docs/screenshots/login.png) | ![Donor](docs/screenshots/donor-donate.png) | ![NGO](docs/screenshots/ngo-inbox.png) | ![Admin](docs/screenshots/admin-attention.png) |

## What it does

| Role | Experience |
|---|---|
| **Donor** | Creates an account, describes the food (type, quantity, expiry, pickup address), and sees live progress such as "Offered to Helping Hands, waiting for their reply". Can cancel before pickup. |
| **NGO** | Gets an urgent banner and alarm sound for new offers. Accepts or declines (with a reason), sees the donor's address and phone only after accepting, and can update free capacity or pause. |
| **Admin** | Sees only what automation could not place, with a one-click retry. Every step of every donation is recorded in an audit trail. |

## How matching works

```mermaid
stateDiagram-v2
    [*] --> Offered: donor submits (automatic match)
    Offered --> Accepted: NGO accepts
    Offered --> Offered: declined or no reply, next NGO
    Offered --> Unmatched: no suitable NGO left
    Unmatched --> Offered: capacity frees up or admin retries
    Accepted --> Collected: NGO marks collected
    Offered --> Cancelled: donor cancels
    Accepted --> Cancelled: donor cancels
    Collected --> [*]
```

1. **Predict urgency.** A scikit-learn model estimates how urgent the donation is from expiry time, perishability, quantity and delivery conditions.
2. **Filter NGOs.** Only active NGOs with enough free capacity that accept this food type are considered.
3. **Rank.** Score = 35% same city, 30% NGO efficiency, 20% free capacity, 15% current workload.
4. **Offer with a deadline.** 15 minutes for urgent food, 60 minutes otherwise. Space is reserved atomically, so two donations can never claim the same capacity.
5. **Escalate automatically.** Declined or expired offers go to the next-ranked NGO. A background sweeper runs every 20 seconds. If nobody is left, an administrator is alerted.

## Architecture

```mermaid
flowchart LR
    D[Donor] --> UI
    N[NGO] --> UI
    A[Admin] --> UI
    UI["Streamlit dashboard<br/>role-based screens"] -->|"REST + Bearer token"| API
    API["FastAPI<br/>JWT and role guards"] --> ML["Urgency model<br/>scikit-learn"]
    API --> M["Matching engine<br/>rank, offer, expire, reassign"]
    M --> DB[("PostgreSQL")]
    API --> DB
    W["Background sweeper<br/>every 20 s"] --> M
```

```mermaid
erDiagram
    USERS ||--o{ DONATIONS : "donor submits"
    NGOS ||--o{ USERS : "NGO staff"
    DONATIONS ||--o{ DONATION_ASSIGNMENTS : "offered via"
    NGOS ||--o{ DONATION_ASSIGNMENTS : receives
    DONATIONS ||--o{ DONATION_EVENTS : "audit trail"
```

## Security

- Passwords are stored as salted PBKDF2-SHA256 hashes (310,000 iterations), never in plain text.
- Login returns a signed JWT that expires after 60 minutes. Roles are re-checked against the database on every request, so a deactivated account loses access immediately.
- Role guards on every endpoint: donors, NGOs and admins can only reach their own routes. The original administrative endpoints are admin-only.
- Failed-login lockout, input validation (Pydantic), parameterised SQL only, and NGO contact details hidden until an offer is accepted.
- Database changes are additive SQL migrations in [`migrations/`](migrations), applied once each.

## Quick start (Docker)

```bash
cp .env.docker.example .env.docker        # then edit both values
docker compose --env-file .env.docker up --build

# in a second terminal
docker compose --env-file .env.docker exec api python scripts/seed_demo.py
docker compose --env-file .env.docker exec api python scripts/create_user.py --username admin --role admin
```

Open <http://localhost:8501>. Create a donor account on the login page, and create NGO accounts with
`scripts/create_user.py --role ngo --ngo-id <id>`.

## Run locally (Windows)

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py                       # trains the urgency model
copy .env.example .env               # fill in DB settings and JWT_SECRET
python scripts\migrate.py
python scripts\hash_password.py      # for the admin account in .env

python -m uvicorn app.api:app --port 8000           # terminal 1
python -m streamlit run app\streamlit_app.py        # terminal 2
```

## Tests and CI

```bash
python main.py
pytest -q
```

38 automated tests cover authentication, role separation, the locked admin endpoints, matching, escalation, expiry, cancellation, capacity accounting and the ML feature pipeline. They run against a separate `*_test` database (the suite refuses to run otherwise). GitHub Actions runs the same suite against PostgreSQL on every push.

## The ML model: what the numbers mean

The training data is **synthetic**: the urgency label is generated by a hand-written formula over the same inputs, plus noise (see [`src/features/target.py`](src/features/target.py)). A high score therefore shows the model can re-learn that formula, **not** that it predicts real-world urgency. To keep the claims honest, [`src/evaluation/baseline_comparison.py`](src/evaluation/baseline_comparison.py) compares it with simple baselines on the same held-out split:

| Model | Precision | Recall | F1 | ROC-AUC |
|---|---:|---:|---:|---:|
| Always "urgent" (no model) | 0.830 | 1.000 | 0.907 | n/a |
| Rule: expires within 16 h | 0.965 | 0.201 | 0.333 | 0.592 |
| Rule: expires < 16 h or highly perishable | 0.926 | 0.454 | 0.610 | 0.633 |
| Plain logistic regression | 0.979 | 0.881 | 0.927 | 0.959 |
| **Project model** (polynomial features, threshold 0.05) | 0.913 | 0.983 | 0.947 | 0.964 |

Reproduce with `python -m src.evaluation.baseline_comparison`.

What this shows: about 83% of the generated labels are "urgent", so "flag everything" already scores F1 0.907, and a plain logistic regression is nearly as good as the polynomial model. The low decision threshold (0.05) favours recall at the cost of specificity (54%). Real validation needs real donation outcomes.

## Project structure

```text
app/            FastAPI API, auth, matching engine, Streamlit screens
  routers/      role-based endpoints (donor, NGO, admin, alerts)
  ui/           login, theme, donor/NGO portals
migrations/     additive SQL migrations
scripts/        migrate, create_user, hash_password, seed_demo
src/            data generation, features, training, evaluation
tests/          pytest suite (runs against a *_test database)
db/init/        base tables for a fresh Docker database
```

## Limitations and roadmap

- Trained on synthetic data; real validation is the main open item.
- Distance, traffic and weather use fixed defaults for donor submissions. Next: map coordinates and travel time.
- Alerts are in-app only. Next: email and SMS or WhatsApp for NGOs who are not looking at the screen.
- Login lockout is per API process and resets on restart. A production deployment would use a shared store and HTTPS behind a reverse proxy.
- Not yet deployed publicly.

## Tech stack

Python 3.11, FastAPI, PostgreSQL 17, psycopg 3, Streamlit, scikit-learn, pandas, MLflow, PyJWT, pytest, Docker, GitHub Actions.

## License

MIT. See [LICENSE](LICENSE).
