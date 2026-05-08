# Car Financing Portfolio Monitor — Flask App

## Project Structure

```
flask_dashboard/
├── app.py                  ← Flask backend (routes + calculations)
├── requirements.txt
├── templates/
│   └── dashboard.html      ← Full dashboard (HTML + CSS + JS)
└── README.md
```

## Setup

```bash
pip install -r requirements.txt
python app.py
# → Open http://localhost:5000
```

## API Endpoints

| Endpoint           | Description                              |
|--------------------|------------------------------------------|
| GET /              | Renders the dashboard HTML               |
| GET /api/summary   | All data in one call (dashboard load)    |
| GET /api/kpis      | 8 headline KPI values                    |
| GET /api/dpd-buckets | DPD bucket breakdown table             |
| GET /api/roll-rates  | Roll rate + cure rate data             |
| GET /api/trend-series| 6-month monthly series                 |
| GET /api/vintage     | Vintage NPL by origination quarter     |
| GET /api/alerts      | Active risk alerts                     |

## Connecting to MySQL

Replace the `generate_mock_loans()` call in `app.py` with:

```python
import mysql.connector, pandas as pd
from dotenv import load_dotenv
import os
load_dotenv()

def get_df():
    conn = mysql.connector.connect(
        host     = os.getenv("DB_HOST"),
        user     = os.getenv("DB_USER"),
        password = os.getenv("DB_PASSWORD"),
        database = os.getenv("DB_NAME"),
    )
    df = pd.read_sql("""
        SELECT loan_id, outstanding_balance, dpd, cohort, report_date
        FROM loans
        WHERE report_date = DATE_FORMAT(CURDATE(), '%Y-%m-01')
    """, conn)
    conn.close()
    return df
```

Create a `.env` file:
```
DB_HOST=localhost
DB_USER=your_user
DB_PASSWORD=your_password
DB_NAME=your_database
```
