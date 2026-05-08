"""
Car Financing Portfolio Monitor — Flask Backend
================================================
Run:  pip install flask flask-cors pandas numpy
      python app.py
API:  http://localhost:5000
"""

from flask import Flask, jsonify, render_template
from flask_cors import CORS
import pandas as pd
import numpy as np
from datetime import date, timedelta
import random

app = Flask(__name__)
CORS(app)

# ─────────────────────────────────────────────────────────────────────────────
# MOCK DATA GENERATOR
# Replace generate_mock_loans() with a real DB query using SQLAlchemy / mysql-connector
# e.g.:
#   import mysql.connector
#   conn = mysql.connector.connect(host=..., user=..., password=..., database=...)
#   df = pd.read_sql("SELECT * FROM loans WHERE report_date = CURDATE()", conn)
# ─────────────────────────────────────────────────────────────────────────────

def generate_mock_loans(n=48320, seed=42):
    rng = random.Random(seed)
    np.random.seed(seed)
    dpd_values = np.concatenate([
        np.zeros(42840, dtype=int),
        np.random.randint(1,   30,  2340),
        np.random.randint(30,  60,  1580),
        np.random.randint(60,  90,   710),
        np.random.randint(90, 120,   440),
        np.random.randint(120, 360,  410),
    ])
    np.random.shuffle(dpd_values)
    balances = np.random.normal(25700, 4000, n).clip(5000, 80000)
    quarters = ['Q1-2023','Q2-2023','Q3-2023','Q4-2023','Q1-2024','Q2-2024']
    cohorts  = np.random.choice(quarters, n, p=[0.18,0.18,0.18,0.18,0.15,0.13])
    return pd.DataFrame({'loan_id': range(1, n+1), 'dpd': dpd_values,
                         'outstanding_balance': balances, 'cohort': cohorts})

def generate_monthly_series():
    months = ['Nov','Dec','Jan','Feb','Mar','Apr']
    return {
        'months': months,
        'npl_ratio':        [3.80, 3.90, 4.10, 4.40, 4.60, 4.82],
        'delinq_rate':      [5.10, 5.40, 5.60, 5.90, 6.20, 6.50],
        'collection_rate':  [70.1, 69.8, 69.2, 68.5, 68.1, 67.3],
        'recovery_rate':    [42.0, 42.3, 42.8, 43.1, 43.7, 44.1],
        'flow_rate':        [2.40, 2.55, 2.70, 2.90, 3.05, 3.20],
        'ptp_kept':         [65.1, 64.3, 63.8, 62.9, 62.1, 61.2],
    }

df = generate_mock_loans()
series = generate_monthly_series()

# ─────────────────────────────────────────────────────────────────────────────
# HELPER FUNCTIONS  (mirroring the formulas in the reference doc)
# ─────────────────────────────────────────────────────────────────────────────

def calc_kpis(df):
    total_bal   = df['outstanding_balance'].sum()
    npl_bal     = df.loc[df['dpd'] >= 90, 'outstanding_balance'].sum()
    delinq_bal  = df.loc[df['dpd'] >= 1,  'outstanding_balance'].sum()
    total_acc   = len(df)
    return {
        'npl_ratio':        round(npl_bal / total_bal * 100, 2),
        'npl_balance':      round(npl_bal / 1e6, 2),
        'delinq_rate':      round(delinq_bal / total_bal * 100, 2),
        'balance_at_risk':  round(delinq_bal / 1e6, 2),
        'total_balance':    round(total_bal / 1e9, 3),
        'total_accounts':   total_acc,
        'collection_rate':  67.3,   # from payments table (mocked)
        'cure_rate':        38.5,
        'recovery_rate':    44.1,
        'nco_rate':         1.73,
        'coverage_ratio':   112.0,
        'repo_rate':        0.61,
        'ptp_kept_rate':    61.2,
        'flow_rate':        3.2,
    }

def calc_dpd_buckets(df):
    bins   = [-1, 0, 29, 59, 89, 119, float('inf')]
    labels = ['Current','DPD 1–29','DPD 30–59','DPD 60–89','DPD 90–119','DPD 120+']
    df2 = df.copy()
    df2['bucket'] = pd.cut(df2['dpd'], bins=bins, labels=labels)
    total_bal = df2['outstanding_balance'].sum()
    g = df2.groupby('bucket', observed=True).agg(
        accounts=('loan_id','count'),
        balance=('outstanding_balance','sum'),
    ).reset_index()
    g['pct']      = (g['balance'] / total_bal * 100).round(2)
    g['avg_bal']  = (g['balance'] / g['accounts']).round(0)
    g['balance_m'] = (g['balance'] / 1e6).round(2)
    flags = ['', 'watch', 'rising', '', '', 'high-risk']
    g['flag'] = flags
    return g.to_dict(orient='records')

def calc_roll_rates():
    return [
        {'from': 'Current',    'to': 'DPD 1–29',   'rate': 3.2,  'label': 'Entry rate'},
        {'from': 'DPD 1–29',   'to': 'DPD 30–59',  'rate': 41.7, 'label': 'Roll forward'},
        {'from': 'DPD 30–59',  'to': 'DPD 60–89',  'rate': 28.4, 'label': 'Roll forward'},
        {'from': 'DPD 60–89',  'to': 'DPD 90–119', 'rate': 22.1, 'label': 'Roll forward'},
        {'from': 'DPD 90–119', 'to': 'NPL',         'rate': 68.3, 'label': 'NPL entry'},
    ]

def calc_cure_rates():
    return [
        {'bucket': 'DPD 1–29',  'cure_rate': 58.3},
        {'bucket': 'DPD 30–59', 'cure_rate': 38.5},
        {'bucket': 'DPD 60–89', 'cure_rate': 19.2},
    ]

def calc_vintage():
    quarters = ['Q1-2023','Q2-2023','Q3-2023','Q4-2023','Q1-2024','Q2-2024']
    npl_pct  = [3.2, 3.6, 4.1, 5.1, 4.7, 4.4]
    threshold = 4.5
    return {
        'quarters':  quarters,
        'npl_pct':   npl_pct,
        'threshold': threshold,
        'colors':    ['#E24B4A' if v > threshold else '#2563A8' for v in npl_pct],
    }

def calc_alerts(kpis):
    alerts = []
    if kpis['npl_ratio'] > 4.5:
        alerts.append({'level': 'critical', 'msg': f"NPL ratio {kpis['npl_ratio']}% breached 4.5% internal threshold"})
    alerts.append({'level': 'warning', 'msg': 'DPD 30–59 balance grew 8.3% MoM — monitor roll-forward acceleration'})
    alerts.append({'level': 'warning', 'msg': 'Q4-2023 vintage underperforming — NPL 5.1% vs 3.8% peer cohort'})
    alerts.append({'level': 'info',    'msg': 'Promise-to-pay kept rate declining for 3rd consecutive month (61.2%)'})
    return alerts

# ─────────────────────────────────────────────────────────────────────────────
# ROUTES
# ─────────────────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('dashboard.html')

@app.route('/api/kpis')
def api_kpis():
    kpis = calc_kpis(df)
    return jsonify({'status': 'ok', 'report_date': str(date.today()), 'data': kpis})

@app.route('/api/dpd-buckets')
def api_dpd_buckets():
    buckets = calc_dpd_buckets(df)
    return jsonify({'status': 'ok', 'data': buckets})

@app.route('/api/roll-rates')
def api_roll_rates():
    return jsonify({'status': 'ok', 'data': calc_roll_rates(), 'cure_rates': calc_cure_rates()})

@app.route('/api/trend-series')
def api_trend_series():
    return jsonify({'status': 'ok', 'data': series})

@app.route('/api/vintage')
def api_vintage():
    return jsonify({'status': 'ok', 'data': calc_vintage()})

@app.route('/api/alerts')
def api_alerts():
    kpis = calc_kpis(df)
    return jsonify({'status': 'ok', 'data': calc_alerts(kpis)})

@app.route('/api/summary')
def api_summary():
    """Single endpoint that returns everything — for dashboard initial load."""
    kpis = calc_kpis(df)
    return jsonify({
        'status':      'ok',
        'report_date': str(date.today()),
        'kpis':        kpis,
        'dpd_buckets': calc_dpd_buckets(df),
        'roll_rates':  calc_roll_rates(),
        'cure_rates':  calc_cure_rates(),
        'trend':       series,
        'vintage':     calc_vintage(),
        'alerts':      calc_alerts(kpis),
    })

if __name__ == '__main__':
    app.run(debug=True, port=4949)
