from __future__ import annotations

from datetime import date, timedelta

from ds_agent.models import Document, MetricDefinition, TableColumn, TableSchema

REFERENCE_DATE = date(2026, 5, 3)


METRICS: dict[str, MetricDefinition] = {
    "gmv": MetricDefinition(
        name="gmv",
        business_name="Gross Merchandise Value",
        description="Total paid order value after discounts and before refunds.",
        table="fact_order_daily",
        column="gmv_usd",
        owner="revenue-analytics",
        grain="date x feature x segment",
    ),
    "orders": MetricDefinition(
        name="orders",
        business_name="Paid Orders",
        description="Count of paid orders.",
        table="fact_order_daily",
        column="orders",
        owner="revenue-analytics",
        grain="date x feature x segment",
    ),
    "checkout_conversion": MetricDefinition(
        name="checkout_conversion",
        business_name="Checkout Conversion",
        description="Completed checkouts divided by checkout starts.",
        table="fact_funnel_daily",
        column="checkout_conversion",
        owner="growth-analytics",
        grain="date x feature x segment",
    ),
}


TABLE_SCHEMAS: dict[str, TableSchema] = {
    "fact_order_daily": TableSchema(
        name="fact_order_daily",
        owner="data-platform",
        columns=(
            TableColumn("ds", "date", "Partition date"),
            TableColumn("feature", "string", "Product feature"),
            TableColumn("segment", "string", "User segment"),
            TableColumn("gmv_usd", "float", "Gross merchandise value in USD"),
            TableColumn("orders", "integer", "Paid order count"),
        ),
        allowed_joins=("dim_feature",),
    ),
    "fact_funnel_daily": TableSchema(
        name="fact_funnel_daily",
        owner="data-platform",
        columns=(
            TableColumn("ds", "date", "Partition date"),
            TableColumn("feature", "string", "Product feature"),
            TableColumn("segment", "string", "User segment"),
            TableColumn("checkout_starts", "integer", "Checkout starts"),
            TableColumn("checkout_completes", "integer", "Checkout completions"),
            TableColumn("checkout_conversion", "float", "Completion rate"),
        ),
        allowed_joins=("dim_feature",),
    ),
}


DOCUMENTS: tuple[Document, ...] = (
    Document(
        doc_id="prd-bundle-2026q2",
        doc_type="prd",
        title="Bundle Discount Q2 Pricing Experiment",
        body=(
            "Bundle Discount gives repeat buyers a dynamic discount on combined "
            "cart purchases. On 2026-04-23, experiment exp-bundle-floor-17 raised "
            "the minimum order value for discount eligibility on returning users."
        ),
        feature="bundle_discount",
        owner="pricing-growth",
        updated_at=date(2026, 4, 22),
        source_url="fake://prd/bundle-discount/q2",
        entities=("bundle discount", "gmv", "returning users"),
    ),
    Document(
        doc_id="metric-gmv",
        doc_type="metric_def",
        title="GMV Metric Definition",
        body=(
            "GMV is computed from fact_order_daily.gmv_usd. Dashboard snapshot "
            "dash-bundle-growth still labels this as gross sales, which is an old alias."
        ),
        feature="bundle_discount",
        owner="revenue-analytics",
        updated_at=date(2026, 4, 15),
        source_url="fake://metric-registry/gmv",
        entities=("gmv", "gross sales", "fact_order_daily"),
    ),
    Document(
        doc_id="dash-bundle-growth",
        doc_type="dashboard",
        title="Bundle Growth Weekly Monitor",
        body=(
            "Dashboard shows a GMV decline beginning 2026-04-23, concentrated in "
            "returning users. Dashboard uses the legacy label gross sales."
        ),
        feature="bundle_discount",
        owner="growth-analytics",
        updated_at=date(2026, 4, 27),
        source_url="fake://dashboard/dash-bundle-growth",
        entities=("bundle discount", "gmv", "gross sales", "returning users"),
    ),
    Document(
        doc_id="lark-bundle-apr24",
        doc_type="lark",
        title="Lark Q&A: Bundle discount complaint spike",
        body=(
            "Support reported on 2026-04-24 that returning users were confused by "
            "discount eligibility messaging after exp-bundle-floor-17 launched."
        ),
        feature="bundle_discount",
        owner="support-ops",
        updated_at=date(2026, 4, 24),
        source_url="fake://lark/thread/bundle-apr24",
        entities=("bundle discount", "returning users", "exp-bundle-floor-17"),
    ),
    Document(
        doc_id="prd-flash-sale",
        doc_type="prd",
        title="Flash Sale Launch Notes",
        body="Flash Sale is a separate promotion and did not change during the Bundle Discount window.",
        feature="flash_sale",
        owner="growth",
        updated_at=date(2026, 4, 21),
        source_url="fake://prd/flash-sale",
        entities=("flash sale", "promotion"),
    ),
)


def _date_range(start: date, days: int) -> list[date]:
    return [start + timedelta(days=offset) for offset in range(days)]


def synthetic_order_rows() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    segments = ("new_users", "returning_users")
    for day in _date_range(date(2026, 4, 6), 28):
        for segment in segments:
            base_gmv = 18500 if segment == "returning_users" else 9400
            base_orders = 410 if segment == "returning_users" else 230
            weekday_factor = 1.08 if day.weekday() in (0, 1, 2) else 0.96
            experiment_drop = 0.72 if segment == "returning_users" and day >= date(2026, 4, 23) else 1.0
            rows.append(
                {
                    "ds": day.isoformat(),
                    "feature": "bundle_discount",
                    "segment": segment,
                    "gmv_usd": round(base_gmv * weekday_factor * experiment_drop, 2),
                    "orders": int(base_orders * weekday_factor * experiment_drop),
                }
            )
    return rows


def synthetic_funnel_rows() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for day in _date_range(date(2026, 4, 6), 28):
        for segment in ("new_users", "returning_users"):
            starts = 1000 if segment == "returning_users" else 610
            baseline = 0.424 if segment == "returning_users" else 0.376
            conversion = baseline - (0.071 if segment == "returning_users" and day >= date(2026, 4, 23) else 0)
            rows.append(
                {
                    "ds": day.isoformat(),
                    "feature": "bundle_discount",
                    "segment": segment,
                    "checkout_starts": starts,
                    "checkout_completes": int(starts * conversion),
                    "checkout_conversion": round(conversion, 4),
                }
            )
    return rows


WAREHOUSE_TABLES: dict[str, list[dict[str, object]]] = {
    "fact_order_daily": synthetic_order_rows(),
    "fact_funnel_daily": synthetic_funnel_rows(),
}


DASHBOARDS: dict[str, dict[str, object]] = {
    "dash-bundle-growth": {
        "dashboard_id": "dash-bundle-growth",
        "title": "Bundle Growth Weekly Monitor",
        "updated_at": "2026-04-27T09:00:00Z",
        "notes": "GMV drop starts on 2026-04-23; returning_users line accounts for most variance.",
        "source_url": "fake://dashboard/dash-bundle-growth",
    }
}


EXPERIMENTS: dict[str, dict[str, object]] = {
    "exp-bundle-floor-17": {
        "experiment_id": "exp-bundle-floor-17",
        "feature": "bundle_discount",
        "started_at": "2026-04-23T10:00:00Z",
        "change": "Raised minimum order value for returning user discount eligibility.",
        "owner": "pricing-growth",
        "source_url": "fake://experiments/exp-bundle-floor-17",
    }
}


LARK_THREADS: dict[str, dict[str, object]] = {
    "bundle-apr24": {
        "thread_id": "bundle-apr24",
        "title": "Bundle discount complaint spike",
        "feature": "bundle_discount",
        "updated_at": "2026-04-24",
        "participants": ("support-ops", "pricing-growth", "checkout-pm"),
        "summary": "Support saw returning-user confusion after exp-bundle-floor-17 launched.",
        "source_url": "fake://lark/thread/bundle-apr24",
        "messages": (
            {
                "author": "support-ops",
                "sent_at": "2026-04-24T09:12:00Z",
                "text": "Seeing a spike in returning-user complaints about bundle discount eligibility messaging.",
            },
            {
                "author": "pricing-growth",
                "sent_at": "2026-04-24T09:18:00Z",
                "text": "This started after exp-bundle-floor-17 raised the minimum order value threshold yesterday.",
            },
            {
                "author": "checkout-pm",
                "sent_at": "2026-04-24T09:31:00Z",
                "text": "Checkout conversion is also down for returning users; we should compare this with the warehouse read.",
            },
        ),
    },
    "bundle-apr26": {
        "thread_id": "bundle-apr26",
        "title": "Checkout confusion follow-up",
        "feature": "bundle_discount",
        "updated_at": "2026-04-26",
        "participants": ("support-ops", "growth-analytics"),
        "summary": "Support confirmed the complaint spike persisted through the weekend for returning users.",
        "source_url": "fake://lark/thread/bundle-apr26",
        "messages": (
            {
                "author": "support-ops",
                "sent_at": "2026-04-26T14:03:00Z",
                "text": "Complaint volume stayed elevated through Sunday, mostly from returning users expecting the old threshold.",
            },
            {
                "author": "growth-analytics",
                "sent_at": "2026-04-26T14:15:00Z",
                "text": "Dashboard still points to returning-users as the primary variance driver.",
            },
        ),
    },
    "flash-sale-apr25": {
        "thread_id": "flash-sale-apr25",
        "title": "Flash sale routine update",
        "feature": "flash_sale",
        "updated_at": "2026-04-25",
        "participants": ("growth",),
        "summary": "No notable issues for flash sale this week.",
        "source_url": "fake://lark/thread/flash-sale-apr25",
        "messages": (
            {
                "author": "growth",
                "sent_at": "2026-04-25T11:00:00Z",
                "text": "Flash sale is stable and unrelated to bundle discount performance this week.",
            },
        ),
    },
}
