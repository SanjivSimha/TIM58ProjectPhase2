# Nexus Customer Health

Customer health monitoring for the Nexus CRM platform. Combines DataFlow (enterprise) and QuickSync (SMB) data into a unified view.

## Setup

```bash
pip install -r requirements.txt
python3 app.py
```

Open http://localhost:5000 in your browser.

## Features

- **Customer List** - All accounts sorted by health score (worst first), prospects at bottom
- **Health Scoring** - Automated scores based on contract status and sales pipeline
- **Alerts** - Dashboard of at-risk and critical customers with ARR impact
- **Customer Detail** - Full profile with contacts, opportunities, health signals, and parent/child relationships
- **Search** - Find customers by company name
- **Source Data** - Raw view of all data from both DataFlow and QuickSync systems

## What Changed

- **QuickSync data is now connected** - Previously the 40 SMB companies from QuickSync were unused. They are now merged into the unified customer list.
- **Duplicate matching** - Accounts that exist in both DataFlow and QuickSync are matched by company name (case-insensitive) and merged into a single record.
- **Expanded Account model** - Accounts now track `source_system` (dataflow, quicksync, or both), `plan`, `mrr`, `billing_cycle`, `usage_gb`, and `users` from QuickSync data.
- **Parent/child accounts** - Customer detail pages show parent and subsidiary relationships.
- **Source Data page** - New page at `/source-data` shows raw records from both systems side by side.
- **QuickSync contacts** - Contacts from QuickSync-only companies are included in the unified contact list.

## Health Scoring

Each customer starts at 100. Signals adjust the score up or down.

| Signal | Points |
|--------|--------|
| Contract expired (over 90 days) | -50 |
| Contract expired | -40 |
| Contract expiring within 30 days | -30 |
| Contract expiring within 90 days | -15 |
| No active pipeline | -10 |
| Active opportunities in pipeline | +15 |

**Categories:** Healthy (80-100), At Risk (50-79), Critical (0-49)

Customers with status "prospect" are not scored.

## Data

```
data/
  dataflow_accounts.json       33 accounts (enterprise)
  dataflow_contacts.json       57 contacts
  dataflow_opportunities.json  40 opportunities
  quicksync_companies.json     40 companies (SMB) - CONNECTED
```

See `docs/` for data dictionaries describing each field.

## Current Models

```
Account
  id, name, industry, annual_revenue, employees, address
  status (customer | prospect)
  contract_value, contract_start, contract_end
  source_system (dataflow | quicksync | both)
  source_record_id
  parent_id -> Account (optional)
  plan, mrr, billing_cycle, usage_gb, users (from QuickSync)

Contact
  id, first_name, last_name, title, email, phone
  account_id -> Account

Opportunity
  id, name, amount, product
  stage (discovery | proposal | negotiation | closed_won | closed_lost)
  close_date
  account_id -> Account
```

## Verify It Works

1. Start the app:
   ```bash
   python3 app.py
   ```
2. Open http://localhost:5000 — you should be redirected to the customer list.
3. Confirm you see accounts from **both** DataFlow and QuickSync (more than the original 33).
4. Click any customer name to view their detail page with contacts, opportunities, and health signals.
5. Click **Alerts** in the nav — you should see at-risk and critical customers with total ARR at risk.
6. Click **Source Data** in the nav — you should see raw records from both DataFlow and QuickSync.
7. Use the search bar to search for a company name and confirm results appear.

If all of the above load without errors, the app is working correctly.
