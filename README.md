# EL AL × Starlink: Ancillary Revenue & Loyalty BI Project

> 🚧 **Work in progress.** Final submission is in February 2027. Boards 1 and 2 are done; Board 3 and the written report are being finished.

An end-to-end Business Intelligence project built for the *Business Intelligence* course at Ruppin Academic Center (Industrial Engineering & Management, 2026–27), by a team of three students.

It goes from a business question to a data spec, a data-quality check, a Python ETL, a dimensional model and Tableau dashboards. The team's work was coordinated by an AI "project manager" agent built in Claude Code (see [the PM agent](#the-ai-project-manager-agent)).

![Board 1: ancillary revenue](docs/images/board-1-ancillary-revenue.png)

## The business question

EL AL plans to roll out Starlink in-flight connectivity from 2027. The project asks:

**How can EL AL use a Starlink in-flight portal to raise frequent-flyer club sign-ups by 15% and grow ancillary revenue (paid seats, bags, upgrades) by 10% among Economy passengers on long-haul flights?**

The 2024–2025 data is treated as a **pre-Starlink baseline**. The dashboards show where a portal should aim (long-haul Economy, non-members, the digital channel); they do not measure the portal itself.

## Pipeline

```mermaid
flowchart LR
    A["Data spec<br/>db_plan.xlsx"] --> B["Course-generated dataset<br/>data/raw (5 tables)"]
    B --> C["data_quality.py<br/>15 automated checks"]
    C --> D["etl.py (pandas)<br/>clean · flag · calculate"]
    D --> E["data/dashboard<br/>5 tables · 29 fields"]
    E --> F["Tableau<br/>dashboard.twb"]
```

| Step | What happens | Result |
|---|---|---|
| **1. Data spec** | The team defined tables, columns, ranges and distribution weights. The weights come from EL AL's public annual and quarterly reports (e.g. 43% digital sales, 47% club members). | [`data/db_plan.xlsx`](data/db_plan.xlsx) |
| **2. Dataset** | The course lecturer generated the dataset from the team's spec, with data-quality issues planted on purpose. It is synthetic: no real EL AL customer data. | [`data/raw/`](data/raw) · 1,025 transactions, 51 customer rows |
| **3. Data quality** | Checks for duplicates, primary and foreign keys, missing values, value ranges, allowed values and IQR outliers, then 15 sanity checks against expected counts. | [`data_quality.py`](data_quality.py) · 15 / 15 pass |
| **4. ETL** | Removes exact duplicates, imputes invalid quantities with the median and flags them, fills missing categories with `Unknown`, flags logical conflicts instead of deleting rows, and builds calculated fields (revenue, age group, member group, time of day, target segment). | [`etl.py`](etl.py) · 1,000 transactions, 50 customers |
| **5. Model** | One fact table and four dimensions; `dim_aircraft` hangs off `dim_routes` (a star schema with one snowflaked dimension). Only the 29 fields the dashboards use are written. | [`model.dbml`](model.dbml) · [ERD](docs/images/erd.png) |
| **6. Dashboards** | Three Tableau boards, one per goal, each with a headline KPI, four charts and filters. Labels are in Hebrew. | [`dashboard.twb`](dashboard.twb) |

### Data quality decisions (examples)

| Issue found | Count | Decision |
|---|---|---|
| Exact duplicate transactions | 25 | Removed (the only rows removed) |
| `quantity` missing or outside the 1–3 range | 105 | Replaced with the median, flagged `quantity_fixed` |
| Product's haul type differs from the route's | 443 | Kept, flagged `haul_mismatch`; segment set by the route |
| Upgrade product that can't apply to the passenger's class or fare | 92 | Kept, flagged `upgrade_mismatch` |
| Non-members with a club join date | 30 | Join date cleared |

## Data model

![ERD](docs/images/erd.png)

`fact_ancillary_sales` has one row per ancillary purchase and links to `dim_customers`, `dim_products` and `dim_routes`; `dim_routes` links to `dim_aircraft`. The full model, with notes on every calculated field, is in [`model.dbml`](model.dbml) (paste it into [dbdiagram.io](https://dbdiagram.io) to view it).

## Dashboards

| Board | Goal | Headline KPI | Status |
|---|---|---|---|
| **1. Ancillary revenue** | +10% ancillary revenue, long-haul Economy | Target-segment revenue, Jan–Jun 2025 vs Jan–Jun 2024: **87,529 vs 118,180 USD (−25.9%)** | ✅ Done |
| **2. Frequent-flyer club** | +15% club sign-ups | Members' share of ancillary revenue: **40.5% in 2025 vs 34.4% in 2024 (+6.1 pts)** | ✅ Done |
| **3. The portal opportunity** | The digital channel as the lever | Digital share of purchases vs EL AL's 43% benchmark and 50% target for 2030 | 🚧 In progress |

![Board 2: frequent-flyer club](docs/images/board-2-loyalty-club.png)

### Limitations

- **Small customer sample:** 50 customers, 18 of them club members. Board 2 shows the shape of membership, not figures to project onto the whole club.
- **Fewer transactions from July 2025:** the generated data thins out in the second half of 2025. The lecturer confirmed this is a by-product of how the data was generated, so revenue KPIs compare January–June to January–June.
- **Baseline only:** Starlink launches in 2027, so the data describes the situation before the portal.

## The AI project manager agent

Each of the three students worked with their own AI assistant. To keep everyone's work consistent, I built a **project manager agent in Claude Code** that sits on the shared project folder. Its instructions and commands are in [`pm-agent/`](pm-agent) (in Hebrew, with private paths and contact details removed).

**What it does**

- **Merges the team's work:** `/ingest` reads each teammate's prompts and AI outputs, checks them against the course requirements and earlier decisions, and marks every item as OK, duplicate, conflict or gap. Conflicts go to an "open decisions" list with a recommendation; it never decides them alone.
- **Runs the schedule:** `/sync` pulls deadlines from the course calendar (read-only iCal feed), `/plan` breaks each deliverable into steps with owners and internal deadlines, and `/status` gives a 15-line snapshot.
- **Briefs the other agents:** `/brief` writes a self-contained prompt a teammate can paste into their own assistant, so it works with the same definitions, field names and decisions.
- **Reports to the team:** `/weekly` drafts the weekly WhatsApp update for a person to send.
- **Keeps a single source of truth:** `status.md`, `timeline.md` and a `decisions.md` log, and every number is checked against the source page before it is used.

**Guardrails.** The agent can read but cannot act on websites. Clicks, typing, form filling, uploads, in-browser JavaScript, `curl` and `wget` are blocked at the permission level in [`pm-agent/settings.json`](pm-agent/settings.json), not just asked for in text. Every submission, email and message is sent by a person.

## Team and my part

A team of three Industrial Engineering & Management students.

- **Me (Or Bettach):** Tableau boards 1 and 2, the data-quality script and its run, finishing the ETL, the AI project manager agent, and the class presentation.
- **Teammate:** data spec, original data model, ERD and first ETL draft.
- **Teammate:** company and business-challenge chapters of the written report.

## Run it

Requires Python 3 with `pandas` and `openpyxl`, and Tableau Desktop 2026.3 or later (the free edition works).

```bash
pip install pandas openpyxl
python data_quality.py   # prints the quality report, writes nothing
python etl.py            # reads data/raw, writes data/dashboard
```

Then open `dashboard.twb` in Tableau from the repository folder; it reads `data/dashboard/` through relative paths.

## Repository layout

```
├── data/
│   ├── raw/              # dataset as received (never modified)
│   ├── dashboard/        # ETL output used by Tableau
│   └── db_plan.xlsx      # the team's data spec
├── docs/images/          # dashboard screenshots and ERD
├── pm-agent/             # Claude Code project manager: instructions, commands, permissions
├── data_quality.py
├── etl.py
├── model.dbml
└── dashboard.twb
```

## Data and sources

The dataset was generated by the course lecturer for this project, and is shared here with the lecturer's and teammates' permission. Distribution weights in the data spec are based on EL AL's public reports to the Tel Aviv Stock Exchange (2025 annual report and Q2 2026 report). This is a student project and is not affiliated with EL AL.
