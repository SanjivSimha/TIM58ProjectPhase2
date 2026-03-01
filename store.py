import json
from pathlib import Path
from datetime import datetime, date
from models import Account, Contact, Opportunity, Company, HealthSignal, HealthScore, Alert

DATA_DIR = Path(__file__).parent / "data"

def parse_date(date_str):
    if date_str:
        return datetime.strptime(date_str, "%Y-%m-%d").date()
    return None


def _split_contact_name(full_name: str) -> tuple[str, str]:
    """Split a full name into (first_name, last_name)."""
    parts = full_name.rsplit(" ", 1)
    if len(parts) == 2:
        return parts[0], parts[1]
    return full_name, ""


# --- Raw data loaders (for source data page and internal use) ---

def _load_dataflow_accounts_raw() -> list[dict]:
    with open(DATA_DIR / "dataflow_accounts.json") as f:
        return json.load(f)

def _load_dataflow_contacts_raw() -> list[dict]:
    with open(DATA_DIR / "dataflow_contacts.json") as f:
        return json.load(f)

def _load_dataflow_opportunities_raw() -> list[dict]:
    with open(DATA_DIR / "dataflow_opportunities.json") as f:
        return json.load(f)

def _load_quicksync_companies_raw() -> list[dict]:
    with open(DATA_DIR / "quicksync_companies.json") as f:
        return json.load(f)


# --- Unified data builder ---

def _build_unified_data():
    """
    Load DataFlow and QuickSync data, perform duplicate matching
    (case-insensitive name), merge matched records, normalize revenue,
    and return unified accounts and contacts.

    Returns (accounts, contacts, merged_qs_ids).
    """
    df_raw = _load_dataflow_accounts_raw()
    qs_raw = _load_quicksync_companies_raw()
    df_contacts_raw = _load_dataflow_contacts_raw()

    # Step 1: Create unified Account objects from DataFlow
    accounts = []
    name_to_index = {}  # lowered name -> index in accounts list

    for a in df_raw:
        account = Account(
            id=a["id"],
            name=a["name"],
            parent_id=a.get("parent_id"),
            industry=a["industry"],
            annual_revenue=a["annual_revenue"],
            employees=a["employees"],
            address=a["address"],
            status=a["status"],
            contract_value=a.get("contract_value"),
            contract_start=parse_date(a.get("contract_start")),
            contract_end=parse_date(a.get("contract_end")),
            source_system="dataflow",
            source_record_id=a["id"],
        )
        accounts.append(account)
        name_to_index[account.name.lower()] = len(accounts) - 1

    # Step 2: Process QuickSync companies - match and merge, or create new
    merged_qs_ids = set()

    for c in qs_raw:
        key = c["company_name"].lower()
        qs_id = c["id"]

        if key in name_to_index:
            # Match found - merge QuickSync fields into existing DataFlow account
            idx = name_to_index[key]
            existing = accounts[idx]
            existing.plan = c["plan"]
            existing.mrr = c["mrr"]
            existing.billing_cycle = c["billing_cycle"]
            existing.usage_gb = c["usage_gb"]
            existing.users = c["users"]
            existing.source_system = "both"
            merged_qs_ids.add(qs_id)
        else:
            # No match - create new account from QuickSync data
            num = qs_id.split("-")[1]  # "qs-1" -> "1"
            new_id = f"qs-a{num}"
            account = Account(
                id=new_id,
                name=c["company_name"],
                status="customer",
                source_system="quicksync",
                source_record_id=qs_id,
                contract_value=c["mrr"] * 12,
                contract_start=parse_date(c["signup_date"]),
                contract_end=parse_date(c["renewal_date"]),
                plan=c["plan"],
                mrr=c["mrr"],
                billing_cycle=c["billing_cycle"],
                usage_gb=c["usage_gb"],
                users=c["users"],
            )
            accounts.append(account)

    # Step 3: Build unified contacts
    # DataFlow contacts
    contacts = [Contact(**c) for c in df_contacts_raw]

    # QuickSync contacts (only for non-merged companies)
    for c in qs_raw:
        if c["id"] in merged_qs_ids:
            continue  # DataFlow contacts already cover this account
        num = c["id"].split("-")[1]
        first_name, last_name = _split_contact_name(c["contact_name"])
        contact = Contact(
            id=f"qs-c{num}",
            account_id=f"qs-a{num}",
            first_name=first_name,
            last_name=last_name,
            title="",
            email=c["contact_email"],
            phone="",
        )
        contacts.append(contact)

    return accounts, contacts, merged_qs_ids


# --- Public data access functions ---

def load_accounts() -> list[Account]:
    accounts, _, _ = _build_unified_data()
    return accounts

def load_contacts() -> list[Contact]:
    _, contacts, _ = _build_unified_data()
    return contacts

def load_opportunities() -> list[Opportunity]:
    data = _load_dataflow_opportunities_raw()
    opportunities = []
    for o in data:
        opportunities.append(Opportunity(
            id=o["id"],
            account_id=o["account_id"],
            name=o["name"],
            amount=o["amount"],
            stage=o["stage"],
            close_date=parse_date(o["close_date"]),
            product=o["product"]
        ))
    return opportunities

def load_companies() -> list[Company]:
    data = _load_quicksync_companies_raw()
    return [Company(
        id=c["id"],
        company_name=c["company_name"],
        contact_name=c["contact_name"],
        contact_email=c["contact_email"],
        plan=c["plan"],
        mrr=c["mrr"],
        billing_cycle=c["billing_cycle"],
        signup_date=parse_date(c["signup_date"]),
        renewal_date=parse_date(c["renewal_date"]),
        usage_gb=c["usage_gb"],
        users=c["users"],
    ) for c in data]


# --- Lookup helpers ---

def get_account(account_id: str) -> Account | None:
    accounts = load_accounts()
    return next((a for a in accounts if a.id == account_id), None)

def get_contacts_for_account(account_id: str) -> list[Contact]:
    contacts = load_contacts()
    return [c for c in contacts if c.account_id == account_id]

def get_opportunities_for_account(account_id: str) -> list[Opportunity]:
    opportunities = load_opportunities()
    return [o for o in opportunities if o.account_id == account_id]

def get_child_accounts(parent_id: str) -> list[Account]:
    accounts = load_accounts()
    return [a for a in accounts if a.parent_id == parent_id]

def get_parent_account(account: Account) -> Account | None:
    if account.parent_id:
        return get_account(account.parent_id)
    return None

def search_accounts(query: str) -> list[Account]:
    accounts = load_accounts()
    query = query.lower()
    return [a for a in accounts if query in a.name.lower()]


# Health scoring

ALERT_THRESHOLD = 80

def calculate_health_score(account: Account, opportunities: list[Opportunity]) -> HealthScore | None:
    # Skip prospects
    if account.status != "customer":
        return None

    signals = []
    today = date.today()

    # Contract signals
    if account.contract_end:
        days_remaining = (account.contract_end - today).days
        if days_remaining < -90:
            signals.append(HealthSignal("contract_expired_long", "Contract expired over 90 days ago", "critical", -50))
        elif days_remaining < 0:
            signals.append(HealthSignal("contract_expired", "Contract expired", "critical", -40))
        elif days_remaining <= 30:
            signals.append(HealthSignal("contract_expiring_30", "Contract expiring within 30 days", "critical", -30))
        elif days_remaining <= 90:
            signals.append(HealthSignal("contract_expiring_90", "Contract expiring within 90 days", "warning", -15))

    # Pipeline signals
    open_stages = {"discovery", "proposal", "negotiation"}
    open_opps = [o for o in opportunities if o.stage in open_stages]
    if open_opps:
        signals.append(HealthSignal("active_pipeline", f"{len(open_opps)} active opportunity(s) in pipeline", "positive", 15))
    else:
        signals.append(HealthSignal("no_pipeline", "No active opportunities in pipeline", "warning", -10))

    score = max(0, min(100, 100 + sum(s.points for s in signals)))

    if score >= 80:
        category = "healthy"
    elif score >= 50:
        category = "at_risk"
    else:
        category = "critical"

    return HealthScore(score=score, category=category, signals=signals)


def get_all_alerts() -> list[Alert]:
    accounts = load_accounts()
    opportunities = load_opportunities()
    alerts = []

    for account in accounts:
        account_opps = [o for o in opportunities if o.account_id == account.id]
        health = calculate_health_score(account, account_opps)
        if health and health.score < ALERT_THRESHOLD:
            arr = account.contract_value or 0
            alerts.append(Alert(
                account_id=account.id,
                account_name=account.name,
                health_score=health,
                arr=arr,
            ))

    alerts.sort(key=lambda a: a.health_score.score)
    return alerts
