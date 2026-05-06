from __future__ import annotations

from datetime import date, timedelta

from ds_agent.models import Document, MetricDefinition, TableColumn, TableSchema

REFERENCE_DATE = date(2026, 5, 3)


METRICS: dict[str, MetricDefinition] = {
    # Revenue metrics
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
    "aov": MetricDefinition(
        name="aov",
        business_name="Average Order Value",
        description="GMV divided by orders.",
        table="fact_order_daily",
        column="aov_usd",
        owner="revenue-analytics",
        grain="date x feature x segment",
    ),
    "revenue": MetricDefinition(
        name="revenue",
        business_name="Net Revenue",
        description="GMV minus refunds and chargebacks.",
        table="fact_revenue_daily",
        column="net_revenue_usd",
        owner="finance",
        grain="date x feature x region",
    ),
    # User metrics
    "dau": MetricDefinition(
        name="dau",
        business_name="Daily Active Users",
        description="Unique users with at least one session per day.",
        table="fact_user_daily",
        column="dau",
        owner="growth-analytics",
        grain="date x feature x platform",
    ),
    "mau": MetricDefinition(
        name="mau",
        business_name="Monthly Active Users",
        description="Unique users with at least one session in trailing 30 days.",
        table="fact_user_daily",
        column="mau",
        owner="growth-analytics",
        grain="date x feature x platform",
    ),
    "retention_rate": MetricDefinition(
        name="retention_rate",
        business_name="7-Day Retention Rate",
        description="Percent of users who return within 7 days of first session.",
        table="fact_retention_daily",
        column="retention_d7",
        owner="growth-analytics",
        grain="date x cohort x feature",
    ),
    # Funnel metrics
    "checkout_conversion": MetricDefinition(
        name="checkout_conversion",
        business_name="Checkout Conversion",
        description="Completed checkouts divided by checkout starts.",
        table="fact_funnel_daily",
        column="checkout_conversion",
        owner="growth-analytics",
        grain="date x feature x segment",
    ),
    "ctr": MetricDefinition(
        name="ctr",
        business_name="Click-Through Rate",
        description="Clicks divided by impressions for campaigns.",
        table="fact_campaign_daily",
        column="ctr",
        owner="marketing",
        grain="date x campaign x channel",
    ),
    "cvr": MetricDefinition(
        name="cvr",
        business_name="Conversion Rate",
        description="Purchases divided by clicks for campaigns.",
        table="fact_campaign_daily",
        column="cvr",
        owner="marketing",
        grain="date x campaign x channel",
    ),
    # Engagement metrics
    "session_duration": MetricDefinition(
        name="session_duration",
        business_name="Average Session Duration",
        description="Mean time spent per session in seconds.",
        table="fact_engagement_daily",
        column="avg_session_seconds",
        owner="product-analytics",
        grain="date x feature x platform",
    ),
    "items_per_order": MetricDefinition(
        name="items_per_order",
        business_name="Items Per Order",
        description="Average number of items in each order.",
        table="fact_order_daily",
        column="avg_items",
        owner="product-analytics",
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
            TableColumn("aov_usd", "float", "Average order value in USD"),
            TableColumn("avg_items", "float", "Average items per order"),
        ),
        allowed_joins=("dim_feature", "dim_segment"),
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
    "fact_revenue_daily": TableSchema(
        name="fact_revenue_daily",
        owner="data-platform",
        columns=(
            TableColumn("ds", "date", "Partition date"),
            TableColumn("feature", "string", "Product feature"),
            TableColumn("region", "string", "Geographic region"),
            TableColumn("net_revenue_usd", "float", "Net revenue after refunds"),
            TableColumn("refunds_usd", "float", "Refund amount"),
            TableColumn("chargebacks_usd", "float", "Chargeback amount"),
        ),
        allowed_joins=("dim_feature", "dim_region"),
    ),
    "fact_user_daily": TableSchema(
        name="fact_user_daily",
        owner="data-platform",
        columns=(
            TableColumn("ds", "date", "Partition date"),
            TableColumn("feature", "string", "Product feature"),
            TableColumn("platform", "string", "App platform (ios/android/web)"),
            TableColumn("dau", "integer", "Daily active users"),
            TableColumn("mau", "integer", "Monthly active users (trailing)"),
            TableColumn("new_users", "integer", "New user signups"),
        ),
        allowed_joins=("dim_feature", "dim_platform"),
    ),
    "fact_retention_daily": TableSchema(
        name="fact_retention_daily",
        owner="data-platform",
        columns=(
            TableColumn("ds", "date", "Partition date"),
            TableColumn("feature", "string", "Product feature"),
            TableColumn("cohort", "string", "User cohort"),
            TableColumn("retention_d1", "float", "Day 1 retention"),
            TableColumn("retention_d7", "float", "Day 7 retention"),
            TableColumn("retention_d30", "float", "Day 30 retention"),
        ),
        allowed_joins=("dim_feature", "dim_cohort"),
    ),
    "fact_campaign_daily": TableSchema(
        name="fact_campaign_daily",
        owner="data-platform",
        columns=(
            TableColumn("ds", "date", "Partition date"),
            TableColumn("campaign", "string", "Campaign name"),
            TableColumn("channel", "string", "Marketing channel"),
            TableColumn("impressions", "integer", "Ad impressions"),
            TableColumn("clicks", "integer", "Ad clicks"),
            TableColumn("purchases", "integer", "Purchases attributed"),
            TableColumn("spend_usd", "float", "Ad spend in USD"),
            TableColumn("revenue_usd", "float", "Revenue attributed"),
            TableColumn("ctr", "float", "Click-through rate"),
            TableColumn("cvr", "float", "Conversion rate"),
            TableColumn("roas", "float", "Return on ad spend"),
        ),
        allowed_joins=("dim_campaign", "dim_channel"),
    ),
    "fact_engagement_daily": TableSchema(
        name="fact_engagement_daily",
        owner="data-platform",
        columns=(
            TableColumn("ds", "date", "Partition date"),
            TableColumn("feature", "string", "Product feature"),
            TableColumn("platform", "string", "App platform"),
            TableColumn("sessions", "integer", "Total sessions"),
            TableColumn("avg_session_seconds", "float", "Mean session duration"),
            TableColumn("screens_per_session", "float", "Avg screens viewed"),
        ),
        allowed_joins=("dim_feature", "dim_platform"),
    ),
}


DOCUMENTS: tuple[Document, ...] = (
    # Bundle Discount documents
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
        doc_id="readout-bundle-launch-week",
        doc_type="analysis_note",
        title="Bundle Discount Launch-Week Readout",
        body=(
            "First-pass readout for exp-bundle-floor-17 uses Bundle Discount GMV "
            "as the primary KPI and checkout conversion as the supporting funnel "
            "metric. Launch week vs prior week shows returning-user GMV down 28% "
            "while new-user GMV stayed roughly flat. Returning-user checkout "
            "conversion also fell after launch."
        ),
        feature="bundle_discount",
        owner="growth-analytics",
        updated_at=date(2026, 4, 27),
        source_url="fake://analysis/bundle-launch-week-readout",
        entities=(
            "exp-bundle-floor-17",
            "bundle discount",
            "gmv",
            "checkout conversion",
            "returning users",
            "new users",
        ),
    ),
    # Loyalty Program documents
    Document(
        doc_id="prd-loyalty-tier-changes",
        doc_type="prd",
        title="Loyalty Program Tier Restructuring",
        body=(
            "Loyalty program moved from 3 tiers to 4 tiers on 2026-04-20. "
            "New Diamond tier added for users with 50+ orders. Silver tier "
            "benefits reduced slightly to balance tier distribution."
        ),
        feature="loyalty_program",
        owner="loyalty-team",
        updated_at=date(2026, 4, 19),
        source_url="fake://prd/loyalty/tier-changes",
        entities=("loyalty program", "tier", "retention"),
    ),
    Document(
        doc_id="metric-retention-d7",
        doc_type="metric_def",
        title="7-Day Retention Metric Definition",
        body=(
            "retention_d7 is computed from fact_retention_daily. Tracks users "
            "who return within 7 days of first session. Important for loyalty analysis."
        ),
        feature="loyalty_program",
        owner="growth-analytics",
        updated_at=date(2026, 4, 10),
        source_url="fake://metric-registry/retention-d7",
        entities=("retention", "dau", "loyalty"),
    ),
    Document(
        doc_id="dash-loyalty-health",
        doc_type="dashboard",
        title="Loyalty Program Health Dashboard",
        body=(
            "Weekly dashboard tracking tier distribution, retention by tier, "
            "and engagement metrics. Shows retention improved for Diamond tier "
            "but Silver tier retention dropped after restructuring."
        ),
        feature="loyalty_program",
        owner="loyalty-team",
        updated_at=date(2026, 4, 28),
        source_url="fake://dashboard/dash-loyalty-health",
        entities=("loyalty", "retention", "tier", "engagement"),
    ),
    Document(
        doc_id="excel-loyalty-tier-metrics",
        doc_type="excel_report",
        title="Loyalty Tier Performance Excel Report",
        body=(
            "Excel export showing tier-level metrics for April 2026. Columns: tier, "
            "user_count, avg_orders_per_user, avg_gmv_per_user, retention_d7, "
            "retention_d30. Silver tier shows 8% drop in retention_d7 week-over-week."
        ),
        feature="loyalty_program",
        owner="loyalty-team",
        updated_at=date(2026, 4, 29),
        source_url="fake://excel/loyalty-tier-metrics-apr2026.xlsx",
        entities=("loyalty", "tier", "retention", "excel"),
    ),
    # Referral Campaign documents
    Document(
        doc_id="prd-referral-spring-2026",
        doc_type="prd",
        title="Spring Referral Campaign 2026",
        body=(
            "Referral campaign ran from 2026-04-15 to 2026-04-29. Users could "
            "invite friends for $10 credit each. Campaign targeted dormant users "
            "to drive reactivation."
        ),
        feature="referral_campaign",
        owner="growth",
        updated_at=date(2026, 4, 14),
        source_url="fake://prd/referral/spring-2026",
        entities=("referral", "campaign", "reactivation"),
    ),
    Document(
        doc_id="metric-cvr",
        doc_type="metric_def",
        title="Conversion Rate (CVR) Definition",
        body=(
            "CVR is purchases divided by clicks from campaign tracking. "
            "Computed in fact_campaign_daily. Used to measure campaign effectiveness."
        ),
        feature="referral_campaign",
        owner="marketing",
        updated_at=date(2026, 4, 8),
        source_url="fake://metric-registry/cvr",
        entities=("cvr", "conversion", "campaign"),
    ),
    Document(
        doc_id="dash-referral-performance",
        doc_type="dashboard",
        title="Referral Campaign Performance Dashboard",
        body=(
            "Real-time dashboard showing referral link shares, signups, and "
            "first purchases. Campaign generated 15,000 new users with 12% CVR. "
            "Peak performance on 2026-04-22."
        ),
        feature="referral_campaign",
        owner="growth",
        updated_at=date(2026, 4, 30),
        source_url="fake://dashboard/dash-referral-performance",
        entities=("referral", "signup", "cvr"),
    ),
    # Flash Sale documents
    Document(
        doc_id="prd-flash-sale",
        doc_type="prd",
        title="Flash Sale Launch Notes",
        body="Flash Sale is a separate promotion and did not change during the late-April pricing window.",
        feature="flash_sale",
        owner="growth",
        updated_at=date(2026, 4, 21),
        source_url="fake://prd/flash-sale",
        entities=("flash sale", "promotion"),
    ),
    Document(
        doc_id="dash-flash-sale-apr",
        doc_type="dashboard",
        title="Flash Sale April Performance",
        body=(
            "Dashboard shows flash sale on 2026-04-25 generated $450K GMV in 6 hours. "
            "Mobile users drove 68% of purchases. Average items per order was 3.2."
        ),
        feature="flash_sale",
        owner="growth",
        updated_at=date(2026, 4, 26),
        source_url="fake://dashboard/dash-flash-sale-apr",
        entities=("flash sale", "gmv", "mobile"),
    ),
    # Regional Performance
    Document(
        doc_id="excel-regional-performance",
        doc_type="excel_report",
        title="Regional Performance Excel Report Q1 2026",
        body=(
            "Excel report with quarterly metrics by region. Regions: NA, EMEA, APAC, LATAM. "
            "Metrics: net_revenue, refunds, chargebacks. APAC shows highest growth at 23% YoY. "
            "LATAM has elevated refund rate at 8.2%."
        ),
        feature="regional",
        owner="finance",
        updated_at=date(2026, 4, 5),
        source_url="fake://excel/regional-q1-2026.xlsx",
        entities=("region", "revenue", "refunds", "excel"),
    ),
    Document(
        doc_id="metric-revenue",
        doc_type="metric_def",
        title="Net Revenue Metric Definition",
        body=(
            "Net revenue is GMV minus refunds and chargebacks. Computed from "
            "fact_revenue_daily.net_revenue_usd. Important for regional P&L analysis."
        ),
        feature="regional",
        owner="finance",
        updated_at=date(2026, 4, 1),
        source_url="fake://metric-registry/revenue",
        entities=("revenue", "refunds", "finance"),
    ),
    # Platform Engagement
    Document(
        doc_id="dash-platform-engagement",
        doc_type="dashboard",
        title="Platform Engagement Dashboard",
        body=(
            "Dashboard comparing iOS, Android, and Web engagement. iOS users have "
            "highest session duration at 420 seconds average. Android users have "
            "most sessions per user at 5.3 daily."
        ),
        feature="platform",
        owner="product-analytics",
        updated_at=date(2026, 4, 28),
        source_url="fake://dashboard/dash-platform-engagement",
        entities=("platform", "engagement", "session", "ios", "android"),
    ),
    Document(
        doc_id="metric-session-duration",
        doc_type="metric_def",
        title="Session Duration Metric Definition",
        body=(
            "Average session duration in seconds, computed from fact_engagement_daily. "
            "Platform-specific benchmarks: iOS 400s, Android 380s, Web 290s."
        ),
        feature="platform",
        owner="product-analytics",
        updated_at=date(2026, 4, 12),
        source_url="fake://metric-registry/session-duration",
        entities=("session", "engagement", "platform"),
    ),
)


def _date_range(start: date, days: int) -> list[date]:
    return [start + timedelta(days=offset) for offset in range(days)]


def synthetic_order_rows() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    segments = ("new_users", "returning_users")
    features = ("bundle_discount", "loyalty_program", "referral_campaign", "flash_sale")
    for day in _date_range(date(2026, 4, 6), 28):
        for feature in features:
            for segment in segments:
                base_gmv = 18500 if segment == "returning_users" else 9400
                base_orders = 410 if segment == "returning_users" else 230
                weekday_factor = 1.08 if day.weekday() in (0, 1, 2) else 0.96

                # Feature-specific adjustments
                if feature == "bundle_discount":
                    experiment_drop = 0.72 if segment == "returning_users" and day >= date(2026, 4, 23) else 1.0
                elif feature == "loyalty_program":
                    # Loyalty tier changes improved returning user metrics
                    experiment_drop = 1.15 if segment == "returning_users" and day >= date(2026, 4, 20) else 1.0
                elif feature == "referral_campaign":
                    # Referral campaign boosted new users
                    experiment_drop = 1.25 if segment == "new_users" and date(2026, 4, 15) <= day <= date(2026, 4, 29) else 1.0
                elif feature == "flash_sale":
                    # Flash sale spike on Apr 25
                    experiment_drop = 2.8 if day == date(2026, 4, 25) else 1.0
                else:
                    experiment_drop = 1.0

                gmv = base_gmv * weekday_factor * experiment_drop
                orders = int(base_orders * weekday_factor * experiment_drop)

                rows.append(
                    {
                        "ds": day.isoformat(),
                        "feature": feature,
                        "segment": segment,
                        "gmv_usd": round(gmv, 2),
                        "orders": orders,
                        "aov_usd": round(gmv / max(orders, 1), 2),
                        "avg_items": round(2.1 + (0.3 if feature == "flash_sale" else 0), 1),
                    }
                )
    return rows


def synthetic_funnel_rows() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    features = ("bundle_discount", "loyalty_program", "referral_campaign")
    for day in _date_range(date(2026, 4, 6), 28):
        for feature in features:
            for segment in ("new_users", "returning_users"):
                starts = 1000 if segment == "returning_users" else 610
                baseline = 0.424 if segment == "returning_users" else 0.376

                # Feature-specific conversion adjustments
                if feature == "bundle_discount":
                    conversion = baseline - (0.071 if segment == "returning_users" and day >= date(2026, 4, 23) else 0)
                elif feature == "loyalty_program":
                    conversion = baseline + (0.05 if segment == "returning_users" and day >= date(2026, 4, 20) else 0)
                elif feature == "referral_campaign":
                    conversion = baseline + (0.03 if segment == "new_users" and date(2026, 4, 15) <= day <= date(2026, 4, 29) else 0)
                else:
                    conversion = baseline

                rows.append(
                    {
                        "ds": day.isoformat(),
                        "feature": feature,
                        "segment": segment,
                        "checkout_starts": starts,
                        "checkout_completes": int(starts * conversion),
                        "checkout_conversion": round(conversion, 4),
                    }
                )
    return rows


def synthetic_revenue_rows() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    regions = ("NA", "EMEA", "APAC", "LATAM")
    for day in _date_range(date(2026, 4, 1), 30):
        for region in regions:
            base_revenue = {"NA": 85000, "EMEA": 62000, "APAC": 48000, "LATAM": 24000}[region]
            refund_rate = {"NA": 0.042, "EMEA": 0.051, "APAC": 0.038, "LATAM": 0.082}[region]
            weekday_factor = 1.05 if day.weekday() in (5, 6) else 0.95

            gross = base_revenue * weekday_factor
            refunds = gross * refund_rate
            chargebacks = gross * 0.008

            rows.append(
                {
                    "ds": day.isoformat(),
                    "feature": "all",
                    "region": region,
                    "net_revenue_usd": round(gross - refunds - chargebacks, 2),
                    "refunds_usd": round(refunds, 2),
                    "chargebacks_usd": round(chargebacks, 2),
                }
            )
    return rows


def synthetic_user_rows() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    platforms = ("ios", "android", "web")
    for day in _date_range(date(2026, 4, 1), 30):
        for platform in platforms:
            base_dau = {"ios": 42000, "android": 51000, "web": 28000}[platform]
            base_mau = base_dau * 4.2
            new_users = int(base_dau * 0.08)

            # Weekend bump
            weekday_factor = 1.12 if day.weekday() in (5, 6) else 0.96

            rows.append(
                {
                    "ds": day.isoformat(),
                    "feature": "all",
                    "platform": platform,
                    "dau": int(base_dau * weekday_factor),
                    "mau": int(base_mau * weekday_factor),
                    "new_users": int(new_users * weekday_factor),
                }
            )
    return rows


def synthetic_retention_rows() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    cohorts = ("bronze", "silver", "gold", "diamond")
    for day in _date_range(date(2026, 4, 1), 30):
        for cohort in cohorts:
            # Retention improves with tier
            d1 = {"bronze": 0.35, "silver": 0.42, "gold": 0.55, "diamond": 0.68}[cohort]
            d7 = d1 * 0.65
            d30 = d1 * 0.42

            # Silver tier drop after restructuring on Apr 20
            if cohort == "silver" and day >= date(2026, 4, 20):
                d7 *= 0.92  # 8% drop
                d30 *= 0.95

            # Diamond tier improvement
            if cohort == "diamond" and day >= date(2026, 4, 20):
                d7 *= 1.08
                d30 *= 1.05

            rows.append(
                {
                    "ds": day.isoformat(),
                    "feature": "loyalty_program",
                    "cohort": cohort,
                    "retention_d1": round(d1, 4),
                    "retention_d7": round(d7, 4),
                    "retention_d30": round(d30, 4),
                }
            )
    return rows


def synthetic_campaign_rows() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    campaigns = ("spring_referral_2026", "loyalty_reactivate", "flash_sale_apr")
    channels = ("email", "push", "social", "organic")

    for day in _date_range(date(2026, 4, 1), 30):
        for campaign in campaigns:
            for channel in channels:
                # Campaign date ranges
                if campaign == "spring_referral_2026" and not (date(2026, 4, 15) <= day <= date(2026, 4, 29)):
                    continue
                if campaign == "flash_sale_apr" and day != date(2026, 4, 25):
                    continue

                base_impressions = {"email": 50000, "push": 80000, "social": 120000, "organic": 30000}[channel]
                base_ctr = {"email": 0.042, "push": 0.028, "social": 0.018, "organic": 0.065}[channel]
                base_cvr = {"email": 0.15, "push": 0.08, "social": 0.05, "organic": 0.22}[channel]

                impressions = base_impressions
                clicks = int(impressions * base_ctr)
                purchases = int(clicks * base_cvr)
                spend = impressions * 0.002 if channel != "organic" else 0
                revenue = purchases * 45

                rows.append(
                    {
                        "ds": day.isoformat(),
                        "campaign": campaign,
                        "channel": channel,
                        "impressions": impressions,
                        "clicks": clicks,
                        "purchases": purchases,
                        "spend_usd": round(spend, 2),
                        "revenue_usd": round(revenue, 2),
                        "ctr": round(base_ctr, 4),
                        "cvr": round(base_cvr, 4),
                        "roas": round(revenue / max(spend, 1), 2),
                    }
                )
    return rows


def synthetic_engagement_rows() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    platforms = ("ios", "android", "web")

    for day in _date_range(date(2026, 4, 1), 30):
        for platform in platforms:
            base_sessions = {"ios": 55000, "android": 68000, "web": 32000}[platform]
            base_duration = {"ios": 420, "android": 380, "web": 290}[platform]
            base_screens = {"ios": 6.2, "android": 5.8, "web": 4.1}[platform]

            weekday_factor = 1.1 if day.weekday() in (5, 6) else 0.95

            rows.append(
                {
                    "ds": day.isoformat(),
                    "feature": "all",
                    "platform": platform,
                    "sessions": int(base_sessions * weekday_factor),
                    "avg_session_seconds": base_duration,
                    "screens_per_session": base_screens,
                }
            )
    return rows


WAREHOUSE_TABLES: dict[str, list[dict[str, object]]] = {
    "fact_order_daily": synthetic_order_rows(),
    "fact_funnel_daily": synthetic_funnel_rows(),
    "fact_revenue_daily": synthetic_revenue_rows(),
    "fact_user_daily": synthetic_user_rows(),
    "fact_retention_daily": synthetic_retention_rows(),
    "fact_campaign_daily": synthetic_campaign_rows(),
    "fact_engagement_daily": synthetic_engagement_rows(),
}


DASHBOARDS: dict[str, dict[str, object]] = {
    "dash-bundle-growth": {
        "dashboard_id": "dash-bundle-growth",
        "title": "Bundle Growth Weekly Monitor",
        "updated_at": "2026-04-27T09:00:00Z",
        "notes": (
            "GMV drop starts on 2026-04-23; returning_users line accounts for most "
            "variance. Launch-week read shows returning-user GMV down 28% versus "
            "the prior week while new_users remain near baseline."
        ),
        "source_url": "fake://dashboard/dash-bundle-growth",
    },
    "dash-loyalty-health": {
        "dashboard_id": "dash-loyalty-health",
        "title": "Loyalty Program Health Dashboard",
        "updated_at": "2026-04-28T10:00:00Z",
        "notes": "Diamond tier shows strong retention improvement. Silver tier retention dropped 8% after restructuring on Apr 20.",
        "source_url": "fake://dashboard/dash-loyalty-health",
    },
    "dash-referral-performance": {
        "dashboard_id": "dash-referral-performance",
        "title": "Referral Campaign Performance",
        "updated_at": "2026-04-30T08:00:00Z",
        "notes": "Spring referral campaign generated 15,000 new users with 12% CVR. Peak on Apr 22 with 2,400 signups.",
        "source_url": "fake://dashboard/dash-referral-performance",
    },
    "dash-flash-sale-apr": {
        "dashboard_id": "dash-flash-sale-apr",
        "title": "Flash Sale April Performance",
        "updated_at": "2026-04-26T09:00:00Z",
        "notes": "Flash sale on Apr 25 generated $450K GMV in 6 hours. Mobile drove 68% of purchases.",
        "source_url": "fake://dashboard/dash-flash-sale-apr",
    },
    "dash-platform-engagement": {
        "dashboard_id": "dash-platform-engagement",
        "title": "Platform Engagement Dashboard",
        "updated_at": "2026-04-28T11:00:00Z",
        "notes": "iOS leads in session duration (420s). Android has most sessions per user (5.3 daily). Web stable.",
        "source_url": "fake://dashboard/dash-platform-engagement",
    },
    "dash-regional-performance": {
        "dashboard_id": "dash-regional-performance",
        "title": "Regional Performance Dashboard",
        "updated_at": "2026-04-30T09:00:00Z",
        "notes": "APAC growth strongest at 23% YoY. LATAM refund rate elevated at 8.2%.",
        "source_url": "fake://dashboard/dash-regional-performance",
    },
}


EXPERIMENTS: dict[str, dict[str, object]] = {
    "exp-bundle-floor-17": {
        "experiment_id": "exp-bundle-floor-17",
        "feature": "bundle_discount",
        "started_at": "2026-04-23T10:00:00Z",
        "change": "Raised minimum order value for returning user discount eligibility.",
        "primary_metric": "gmv",
        "secondary_metrics": ["checkout_conversion", "orders"],
        "dashboard_id": "dash-bundle-growth",
        "recommended_time_window": {
            "current_start": "2026-04-23",
            "current_end": "2026-04-29",
            "comparison_start": "2026-04-16",
            "comparison_end": "2026-04-22",
            "label": "launch week vs prior week",
        },
        "affected_segments": ["returning_users", "new_users"],
        "expected_segment_impact": {
            "returning_users": "material_negative",
            "new_users": "roughly_flat",
        },
        "owner": "pricing-growth",
        "source_url": "fake://experiments/exp-bundle-floor-17",
    },
    "exp-loyalty-tier-4": {
        "experiment_id": "exp-loyalty-tier-4",
        "feature": "loyalty_program",
        "started_at": "2026-04-20T00:00:00Z",
        "change": "Added Diamond tier for users with 50+ orders. Adjusted Silver tier benefits.",
        "primary_metric": "retention_rate",
        "secondary_metrics": ["aov", "orders"],
        "dashboard_id": "dash-loyalty-health",
        "recommended_time_window": {
            "current_start": "2026-04-20",
            "current_end": "2026-04-26",
            "comparison_start": "2026-04-13",
            "comparison_end": "2026-04-19",
            "label": "launch week vs prior week",
        },
        "affected_segments": ["silver", "diamond"],
        "owner": "loyalty-team",
        "source_url": "fake://experiments/exp-loyalty-tier-4",
    },
    "exp-referral-spring-2026": {
        "experiment_id": "exp-referral-spring-2026",
        "feature": "referral_campaign",
        "started_at": "2026-04-15T00:00:00Z",
        "ended_at": "2026-04-29T23:59:59Z",
        "change": "$10 credit per successful referral. Targeted dormant users.",
        "primary_metric": "cvr",
        "secondary_metrics": ["orders"],
        "dashboard_id": "dash-referral-performance",
        "recommended_time_window": {
            "current_start": "2026-04-15",
            "current_end": "2026-04-29",
            "label": "campaign window",
        },
        "affected_segments": ["new_users"],
        "owner": "growth",
        "source_url": "fake://experiments/exp-referral-spring-2026",
    },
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
                "text": "Dashboard still points to returning-users as the primary variance driver; new-user GMV looks close to baseline.",
            },
            {
                "author": "growth-analytics",
                "sent_at": "2026-04-26T14:17:00Z",
                "text": "Launch-week read shows returning-user GMV down 28% versus the prior week while new users are roughly flat.",
            },
        ),
    },
    "loyalty-silver-feedback": {
        "thread_id": "loyalty-silver-feedback",
        "title": "Silver tier member feedback",
        "feature": "loyalty_program",
        "updated_at": "2026-04-22",
        "participants": ("loyalty-team", "support-ops", "product"),
        "summary": "Silver tier users noticed benefit reduction after restructuring.",
        "source_url": "fake://lark/thread/loyalty-silver-feedback",
        "messages": (
            {
                "author": "support-ops",
                "sent_at": "2026-04-22T10:15:00Z",
                "text": "Getting complaints from Silver tier members about reduced free shipping benefits.",
            },
            {
                "author": "loyalty-team",
                "sent_at": "2026-04-22T10:28:00Z",
                "text": "Expected some friction from the tier restructuring. Monitoring retention metrics.",
            },
            {
                "author": "product",
                "sent_at": "2026-04-22T11:45:00Z",
                "text": "Should we consider a grace period for existing Silver members?",
            },
        ),
    },
    "loyalty-diamond-success": {
        "thread_id": "loyalty-diamond-success",
        "title": "Diamond tier early results",
        "feature": "loyalty_program",
        "updated_at": "2026-04-28",
        "participants": ("loyalty-team", "growth-analytics"),
        "summary": "Diamond tier shows strong engagement and retention improvement.",
        "source_url": "fake://lark/thread/loyalty-diamond-success",
        "messages": (
            {
                "author": "growth-analytics",
                "sent_at": "2026-04-28T09:00:00Z",
                "text": "Diamond tier users showing 8% improvement in D7 retention since launch.",
            },
            {
                "author": "loyalty-team",
                "sent_at": "2026-04-28T09:15:00Z",
                "text": "Great early signal! AOV also up 12% for Diamond cohort.",
            },
        ),
    },
    "referral-campaign-check": {
        "thread_id": "referral-campaign-check",
        "title": "Referral campaign mid-flight check",
        "feature": "referral_campaign",
        "updated_at": "2026-04-22",
        "participants": ("growth", "marketing"),
        "summary": "Campaign performing above target, especially on email channel.",
        "source_url": "fake://lark/thread/referral-campaign-check",
        "messages": (
            {
                "author": "growth",
                "sent_at": "2026-04-22T16:00:00Z",
                "text": "Referral campaign hit 2,400 signups today - 20% above daily target. Email channel CVR at 15%.",
            },
            {
                "author": "marketing",
                "sent_at": "2026-04-22T16:12:00Z",
                "text": "Email creative is resonating. Should we extend the campaign another week?",
            },
        ),
    },
    "latam-refund-issue": {
        "thread_id": "latam-refund-issue",
        "title": "LATAM elevated refund rate",
        "feature": "regional",
        "updated_at": "2026-04-29",
        "participants": ("finance", "latam-ops", "payments"),
        "summary": "LATAM refund rate at 8.2%, significantly higher than other regions.",
        "source_url": "fake://lark/thread/latam-refund-issue",
        "messages": (
            {
                "author": "finance",
                "sent_at": "2026-04-29T11:00:00Z",
                "text": "LATAM refund rate hit 8.2% in April. This is 2x our global average.",
            },
            {
                "author": "latam-ops",
                "sent_at": "2026-04-29T11:18:00Z",
                "text": "Seeing issues with local payment provider integration. Customers getting double charged then requesting refunds.",
            },
            {
                "author": "payments",
                "sent_at": "2026-04-29T11:30:00Z",
                "text": "Investigating with the provider. May need to temporarily disable that payment method.",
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
    "ios-engagement-boost": {
        "thread_id": "ios-engagement-boost",
        "title": "iOS engagement uptick",
        "feature": "platform",
        "updated_at": "2026-04-27",
        "participants": ("product-analytics", "ios-dev"),
        "summary": "iOS session duration increased after app update.",
        "source_url": "fake://lark/thread/ios-engagement-boost",
        "messages": (
            {
                "author": "product-analytics",
                "sent_at": "2026-04-27T10:00:00Z",
                "text": "iOS session duration jumped to 420s average after the 3.2.1 app update.",
            },
            {
                "author": "ios-dev",
                "sent_at": "2026-04-27T10:20:00Z",
                "text": "We improved the product detail page loading time in that update. Likely keeping users engaged longer.",
            },
        ),
    },
}
