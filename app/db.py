"""Read-only access to LaneSure's claims database. Every query is parameterised; the file is opened with mode=ro,
so nothing the assistant does can change a record (API rule: the assistant never changes the database)."""
import os
import sqlite3

from config import DATA_DIR

DB_PATH = os.path.join(DATA_DIR, "database", "lanesure_claims.db")
OPEN_STATUSES = ("intimated", "surveyed", "assessed", "approved", "referred")


def _connect():
    uri = "file:" + os.path.abspath(DB_PATH).replace("\\", "/") + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


CON = _connect()


def rows(sql, *args):
    return [dict(r) for r in CON.execute(sql, args).fetchall()]


def one(sql, *args):
    r = rows(sql, *args)
    return r[0] if r else None


def claim(claim_no):
    return one("""select k.*, p.customer_id, p.start_date, p.end_date, p.wording_version, p.make, p.model, p.engine_cc,
                         p.registration_date, p.idv, p.voluntary_deductible, p.addons, p.ncb_pct
                  from claims k join policies p on p.policy_no = k.policy_no where k.claim_no = ?""", claim_no)


def policy(policy_no):
    return one("select * from policies where policy_no = ?", policy_no)


def customer(customer_id):
    return one("select * from customers where customer_id = ?", customer_id)


def staff(staff_id):
    return one("select * from staff where staff_id = ?", staff_id)


def garage(garage_id):
    return one("select * from garages where garage_id = ?", garage_id)


def items(claim_no):
    return rows("select * from claim_items where claim_no = ? order by item_id", claim_no)


def surveys(claim_no):
    return rows("select * from surveys where claim_no = ? order by survey_date", claim_no)


def payments(claim_no):
    return rows("select * from payments where claim_no = ? order by paid_on", claim_no)


def claims_of_customer(customer_id):
    return rows("""select k.claim_no, k.status, k.loss_date, k.policy_no from claims k
                   join policies p on p.policy_no = k.policy_no where p.customer_id = ? order by k.intimation_date""",
                customer_id)


def policy_year_claims(policy_no):
    """Claims on one policy in order of intimation (add-on clause N3 counts them this way)."""
    return rows("select claim_no, intimation_date, status from claims where policy_no = ? order by intimation_date, claim_no",
                policy_no)


def distinct(column, table):
    return [r[column] for r in rows(f"select distinct {column} from {table} where {column} is not null")]


CITIES = sorted(distinct("loss_city", "claims"), key=len, reverse=True)
STATUSES = distinct("status", "claims")
CAUSES = distinct("cause", "claims")


def _traced(fn):
    """Record each read-only query a request runs in its query plan (telemetry.plan_live)."""
    import functools

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        import telemetry
        telemetry.plan_live(f"sql:{fn.__name__}")
        return fn(*args, **kwargs)
    return wrapper


for _name in ("claim", "policy", "customer", "staff", "garage", "items", "surveys", "payments", "claims_of_customer",
              "policy_year_claims", "one"):
    globals()[_name] = _traced(globals()[_name])
