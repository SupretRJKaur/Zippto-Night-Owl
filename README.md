# Zippto Night Owl

**Are late-night orders making or losing money?**

> **Losing.** Each night order loses Rs 21.52 after store costs, while each day order makes Rs 97.17.

| Live dashboard | Report and CFO memo | 12 answers |
|:---:|:---:|:---:|
| [Open]([PASTE_YOUR_STREAMLIT_LINK](https://zippto-night-owl-neversleeps.streamlit.app/)) | [Read](report/report.pdf) | [View](results/answer_table.md) |

If the app is asleep, click "Yes, get this app back up!" and wait about a minute.

## Night against day
Orders since 28 September 2026.

| Metric | Night (00:00-04:00) | Day |
|---|---:|---:|
| Average order value | Rs 475.08 | Rs 575.30 |
| On-time delivery | 80.31% | 66.58% |
| Refund rate | 2.72% | 1.81% |
| **Contribution per order** | **-Rs 21.52** | **Rs 97.17** |

Night orders are promised in 15 minutes and day orders in 10, so the on-time rates are not like for like.

## Key findings
| Area | Finding |
|---|---|
| Demand | Night is 16.89% of orders |
| Repeat | 85.72% of night customers ordered at night at least twice |
| Weakest city | Hyderabad, -Rs 52.14 per night order |
| Free delivery | +14.85% night orders per user overall |
| Novelty | Weekly lift fell from 36.57% to about zero by week 8 |

**Recommendation:** keep night delivery, but do not expand it or continue blanket free delivery. Test a minimum basket or a targeted offer, judged on contribution per user.

## Data cleaning
| Step | Rows left |
|---|---:|
| Raw data | 340,249 |
| Duplicates removed | 336,547 |
| Test orders removed | 335,647 |
| Refunds separated | 325,642 |
| Delivered orders only | 316,981 |

UTC timestamps were converted to IST, and city spellings were merged into 4 cities.

## Repository
| Path | Contents |
|---|---|
| `analyze.py` | Cleaning, metrics and experiment |
| `queries.sql` | SQL for the 12 questions |
| `colab_check.ipynb` | Check of the core numbers |
| `app/` | Streamlit dashboard |
| `results/` | Answers and dashboard data |
| `report/` | Report and CFO memo |
| `AI_JUDGMENT.md` | AI use and checks |

## Run the dashboard
```bash
pip install -r requirements.txt
streamlit run app/dashboard.py
```

To rebuild the analysis, unzip the challenge dataset next to `analyze.py` and run `python analyze.py`.

## AI use
AI tools helped draft the code, SQL, dashboard and report. See [AI_JUDGMENT.md](AI_JUDGMENT.md).
