"""Create the Klarity dashboard in Metabase from SQL on the Gold layer.

Do the one-time Metabase steps first (docs/dashboard-metabase.md): create your admin account and add the
Snowflake connection named "Klarity Gold". Then run this once:

    python scripts/setup_metabase.py --url http://localhost:3000 --user you@example.com
    (the password is read from the METABASE_PASSWORD environment variable, or you are asked)

It creates a collection "Klarity" with one question per chart and one dashboard with five tabs.
Run it again with --replace to rebuild. Uses only the Python standard library.
"""
import argparse
import getpass
import json
import os
import sys
import urllib.error
import urllib.request

G = "GOLD.MART"
LIVE = "order_status not in ('canceled', 'unavailable')"

# (tab, title, display, sql, width, height). Scalars are 4 wide, charts 12, wide tables 24.
CARDS = [
    ("Overview", "Revenue (R$)", "scalar", f"select round(sum(order_value)) as revenue from {G}.fct_orders where {LIVE}", 4, 3),
    ("Overview", "Orders", "scalar", f"select count(*) as orders from {G}.fct_orders where {LIVE}", 4, 3),
    ("Overview", "Average order (R$)", "scalar", f"select round(avg(order_value), 1) as avg_order from {G}.fct_orders where {LIVE}", 4, 3),
    ("Overview", "On-time delivery (%)", "scalar",
     f"select round(100 * avg(case when delivered_at is not null then case when is_late then 0.0 else 1.0 end end), 1) as on_time from {G}.fct_orders where {LIVE}", 4, 3),
    ("Overview", "Average review (of 5)", "scalar", f"select round(avg(review_score), 2) as avg_review from {G}.fct_orders where {LIVE}", 4, 3),
    ("Overview", "Repeat customers (%)", "scalar",
     f"select round(100 * avg(case when n >= 2 then 1.0 else 0.0 end), 1) as repeat_pct from (select customer_unique_id, count(*) n from {G}.fct_orders where {LIVE} and customer_unique_id is not null group by 1)", 4, 3),
    ("Overview", "Orders per month", "bar",
     f"select cast(date_trunc('month', purchase_date) as date) as month, count(*) as orders from {G}.fct_orders where {LIVE} group by 1 order by 1", 12, 6),
    ("Overview", "Revenue per month (R$)", "line",
     f"select cast(date_trunc('month', purchase_date) as date) as month, round(sum(order_value)) as revenue from {G}.fct_orders where {LIVE} group by 1 order by 1", 12, 6),

    ("Revenue and products", "Top 10 categories by revenue (R$)", "row",
     f"select p.category_name_english as category, round(sum(i.item_total)) as revenue from {G}.fct_order_items i join {G}.dim_product p on p.product_id = i.product_id where i.{LIVE} group by 1 order by 2 desc limit 10", 12, 7),
    ("Revenue and products", "Payment methods (R$)", "row",
     f"select 'Credit card' as payment_type, round(sum(paid_credit_card)) as amount from {G}.fct_orders union all select 'Boleto', round(sum(paid_boleto)) from {G}.fct_orders union all select 'Voucher', round(sum(paid_voucher)) from {G}.fct_orders union all select 'Debit card', round(sum(paid_debit_card)) from {G}.fct_orders", 12, 7),
    ("Revenue and products", "Revenue by state where the customer lived at purchase (R$)", "bar",
     f"select customer_state_at_purchase as state, round(sum(order_value)) as revenue from {G}.fct_orders where {LIVE} and customer_state_at_purchase is not null group by 1 order by 2 desc limit 12", 12, 6),
    ("Revenue and products", "Revenue by state using today's address (R$)", "bar",
     f"select cur.state as state, round(sum(f.order_value)) as revenue from {G}.fct_orders f join {G}.dim_customer v on v.customer_sk = f.customer_sk join {G}.dim_customer cur on cur.customer_id = v.customer_id and cur.is_current where f.{LIVE} group by 1 order by 2 desc limit 12", 12, 6),

    ("Customers", "Customers per segment (RFM)", "row",
     f"select segment, count(*) as customers from {G}.mart_customer_rfm group by 1 order by 2 desc", 12, 7),
    ("Customers", "Segment details", "table",
     f"select segment, count(*) as customers, round(avg(monetary), 2) as avg_spend_r, round(avg(recency_days)) as avg_days_since_order from {G}.mart_customer_rfm group by 1 order by 2 desc", 12, 7),
    ("Customers", "Share of customers who order again, by months after first order (%)", "bar",
     f"select months_since_first, round(100 * avg(retention_rate), 2) as avg_return_pct from {G}.mart_cohort_retention where months_since_first between 1 and 12 and cohort_size >= 100 group by 1 order by 1", 12, 6),
    ("Customers", "Customers who moved", "scalar",
     f"select count(distinct customer_id) as customers_moved from {G}.dim_customer where version_no >= 2", 4, 3),
    ("Customers", "Orders that belong to a different state today", "scalar",
     f"select count(*) as orders from {G}.fct_orders f join {G}.dim_customer v on v.customer_sk = f.customer_sk join {G}.dim_customer cur on cur.customer_id = v.customer_id and cur.is_current where f.customer_state_at_purchase <> cur.state", 8, 3),
    ("Customers", "Address history of customers who moved", "table",
     f"select customer_id, version_no, city, state, effective_from, effective_to, is_current from {G}.dim_customer where customer_id in (select customer_id from {G}.dim_customer where version_no >= 2) order by customer_id, version_no limit 200", 24, 8),

    ("Delivery and reviews", "Average review score by how late the order was", "bar",
     f"select lateness_bucket, avg_review_score from {G}.mart_late_delivery_impact order by lateness_bucket", 12, 6),
    ("Delivery and reviews", "Share of one-star reviews by lateness (%)", "bar",
     f"select lateness_bucket, round(100 * share_one_star, 1) as one_star_pct from {G}.mart_late_delivery_impact order by lateness_bucket", 12, 6),
    ("Delivery and reviews", "Orders per day and 7-day average", "line",
     f"select date_key, orders, round(rolling_avg_7d, 1) as avg_7d from {G}.mart_daily_orders_anomaly order by 1", 24, 6),
    ("Delivery and reviews", "Unusual days (more than 3 standard deviations from normal)", "table",
     f"select date_key, orders, round(rolling_avg_7d, 1) as avg_7d, round(z_score, 2) as z_score from {G}.mart_daily_orders_anomaly where is_anomaly order by date_key desc limit 50", 24, 6),
    ("Delivery and reviews", "Hours spent at each delivery stage", "table",
     f"select lateness_bucket, orders, avg_hours_to_approval, avg_hours_to_carrier, avg_hours_in_transit from {G}.mart_late_delivery_impact order by lateness_bucket", 24, 5),

    ("Data health", "Rows set aside (quarantine) by reason", "table",
     f"select object_name as table_name, metric as reason, value as row_count from {G}.mart_data_health where metric_group = 'quarantine' order by value desc", 12, 7),
    ("Data health", "Rows flagged but kept", "table",
     f"select object_name as table_name, metric as flag, value as row_count from {G}.mart_data_health where metric_group = 'dq_flag' order by value desc", 12, 7),
    ("Data health", "Row counts: Silver", "row",
     f"select object_name as table_name, value as row_count from {G}.mart_data_health where metric_group = 'rows_silver' order by value desc", 12, 7),
    ("Data health", "Row counts: Gold", "row",
     f"select object_name as table_name, value as row_count from {G}.mart_data_health where metric_group = 'rows_gold' order by value desc", 12, 7),
]


class Metabase:
    def __init__(self, url):
        self.url, self.token = url.rstrip("/"), None

    def call(self, method, path, body=None):
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["X-Metabase-Session"] = self.token
        req = urllib.request.Request(self.url + path, method=method, headers=headers,
                                     data=json.dumps(body).encode() if body is not None else None)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            raise SystemExit(f"Metabase said {e.code} for {method} {path}: {e.read().decode()[:400]}")


def pack(cards):
    """Place cards left to right in a 24-column grid, one tab at a time. Returns {tab: [(card, x, y, w, h)]}."""
    layout, rows = {}, {}
    for tab, card_id, w, h in cards:
        r = rows.setdefault(tab, {"x": 0, "y": 0, "row_h": 0})
        if r["x"] + w > 24:
            r["x"], r["y"], r["row_h"] = 0, r["y"] + r["row_h"], 0
        layout.setdefault(tab, []).append((card_id, r["x"], r["y"], w, h))
        r["x"] += w
        r["row_h"] = max(r["row_h"], h)
    return layout


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--url", default=os.environ.get("METABASE_URL", "http://localhost:3000"))
    ap.add_argument("--user", default=os.environ.get("METABASE_USER"))
    ap.add_argument("--database", default="Klarity Gold", help="name of the Snowflake connection in Metabase")
    ap.add_argument("--replace", action="store_true", help="delete the existing Klarity dashboard and questions first")
    args = ap.parse_args(argv)
    if not args.user:
        raise SystemExit("Give your Metabase login with --user (the email you used to create the account).")
    password = os.environ.get("METABASE_PASSWORD") or getpass.getpass("Metabase password: ")

    mb = Metabase(args.url)
    mb.token = mb.call("POST", "/api/session", {"username": args.user, "password": password})["id"]

    dbs = mb.call("GET", "/api/database")
    dbs = dbs.get("data", dbs) if isinstance(dbs, dict) else dbs
    match = [d for d in dbs if d["name"] == args.database]
    if not match:
        raise SystemExit(f'No connection named "{args.database}" in Metabase. Found: {[d["name"] for d in dbs]}')
    db_id = match[0]["id"]

    collections = mb.call("GET", "/api/collection")
    existing = [c for c in collections if c.get("name") == "Klarity" and not c.get("archived")]
    if existing and args.replace:
        mb.call("PUT", f"/api/collection/{existing[0]['id']}", {"archived": True})
        existing = []
    if existing:
        raise SystemExit("A Klarity collection already exists. Run again with --replace to rebuild it.")
    coll = mb.call("POST", "/api/collection", {"name": "Klarity", "description": "Questions on the Gold layer"})["id"]

    placed = []
    for tab, title, display, sql, w, h in CARDS:
        card = mb.call("POST", "/api/card", {
            "name": title, "display": display, "collection_id": coll, "visualization_settings": {},
            "dataset_query": {"type": "native", "database": db_id, "native": {"query": sql}}})
        placed.append((tab, card["id"], w, h))
        print(f"  question: {title}")

    dash = mb.call("POST", "/api/dashboard", {"name": "Klarity", "collection_id": coll,
                                              "description": "Olist retail analytics, read from the Gold layer"})["id"]
    layout = pack(placed)
    tabs = [{"id": -(i + 1), "name": name} for i, name in enumerate(layout)]
    tab_id = {t["name"]: t["id"] for t in tabs}
    dashcards, n = [], 0
    for tab, items in layout.items():
        for card_id, x, y, w, h in items:
            n += 1
            dashcards.append({"id": -n, "card_id": card_id, "dashboard_tab_id": tab_id[tab], "row": y, "col": x,
                              "size_x": w, "size_y": h, "series": [], "visualization_settings": {}, "parameter_mappings": []})
    mb.call("PUT", f"/api/dashboard/{dash}", {"tabs": tabs, "dashcards": dashcards})
    print(f"\nDone. Open {args.url}/dashboard/{dash}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
