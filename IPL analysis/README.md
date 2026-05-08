# 🏏 IPL Data Analysis — ETL + EDA

> End-to-end data pipeline on the IPL Ball-by-Ball dataset (2008–2023), covering raw ingestion, cleaning, feature engineering, and exploratory analysis.

---

## 📌 Key Findings

- Average first-innings scores have climbed steadily since 2008, reflecting the shift toward aggressive batting
- Teams choosing to **field first** after winning the toss win at a higher rate — driven by the "chasing advantage" at neutral venues
- Run scoring spikes sharply in overs 1–3 and 17–20, with a consistent trough around over 11 (strategic consolidation phase)
- **Caught** dismissals account for ~55% of all wickets; LBW and bowled follow
- Venues in Bengaluru and Hyderabad consistently produce higher totals vs coastal/neutral venues

---

## 📂 Project Structure

```
ipl-analysis/
├── data/
│   ├── raw/                    # Original Kaggle CSVs (not committed)
│   └── processed/              # Cleaned CSVs + SQLite DB
├── notebooks/
│   ├── 01_etl_cleaning.ipynb   # Ingestion, cleaning, SQLite load
│   ├── 02_eda_matches.ipynb    # Match-level analysis
│   ├── 03_eda_players.ipynb    # Player performance deep dive
│   └── 04_win_prediction.ipynb # Logistic regression on match outcome
├── outputs/                    # All chart exports (PNG)
├── requirements.txt
└── README.md
```

---

## 🗃️ Dataset

**Source:** [IPL Complete Dataset 2008–2020 — Kaggle](https://www.kaggle.com/datasets/patrickb1912/ipl-complete-dataset-20082020)

| File | Rows | Description |
|------|------|-------------|
| `matches.csv` | ~950 | One row per match — teams, venue, toss, result |
| `deliveries.csv` | ~179,000 | One row per delivery — batsman, bowler, runs, wicket |

---

## ⚙️ ETL Pipeline

```
Raw CSVs
  └─▶ Franchise name standardisation (Delhi Daredevils → Delhi Capitals, etc.)
  └─▶ Date parsing + season extraction
  └─▶ Null audit + DL-method flagging
  └─▶ Phase bucketing (Powerplay / Middle / Death)
  └─▶ Career batting & bowling aggregation tables
  └─▶ SQLite load with indexed match_batting and match_bowling views
```

---

## 📊 Analyses Covered

**Match Level**
- Season-wise average first innings score trend
- Toss decision split and win rate impact
- Run rate by over (with phase shading)

**Player Level**
- Top 15 run scorers (min 30 innings)
- Batting average vs strike rate scatter (bubble = runs, colour = sixes)
- Bowling economy vs wickets bubble chart
- Dismissal type distribution

**Venue & Team Level**
- Top 15 batter-friendly venues by average 1st innings score
- Head-to-head win % heatmap (all franchise combinations)
- Death overs economy by team

---

## 🛠️ Tech Stack

| Tool | Usage |
|------|-------|
| `pandas` | ETL, aggregation, feature engineering |
| `numpy` | Derived metrics, null handling |
| `matplotlib` | All custom charts |
| `seaborn` | Heatmaps, distribution plots |
| `sqlite3` | Persistent storage, SQL views |

---

## 🚀 How to Run

```bash
# 1. Clone and set up environment
git clone https://github.com/yourusername/ipl-analysis.git
cd ipl-analysis
pip install -r requirements.txt

# 2. Download dataset from Kaggle and place in data/raw/
#    kaggle datasets download -d patrickb1912/ipl-complete-dataset-20082020

# 3. Run notebooks in order
jupyter notebook notebooks/01_etl_cleaning.ipynb
```

---

## 📦 Requirements

```
pandas>=1.5.0
numpy>=1.23.0
matplotlib>=3.6.0
seaborn>=0.12.0
jupyter>=1.0.0
```

---

*Built as a portfolio project to demonstrate data analysis, ETL, and EDA skills.*
