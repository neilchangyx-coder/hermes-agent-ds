from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DomainConfig:
    """Business-domain configuration for the synthetic DS agent.

    This stays deliberately small for the prototype. In production this would
    be loaded from Hermes config or a domain package, not hard-coded fixtures.
    """

    domain_id: str
    display_name: str
    default_feature: str
    default_metric: str
    default_dashboard_id: str
    default_experiment_id: str
    primary_segments: tuple[str, ...]
    source_systems: tuple[str, ...]
    glossary: dict[str, str]

    def to_dict(self) -> dict[str, object]:
        return {
            "domain_id": self.domain_id,
            "display_name": self.display_name,
            "default_feature": self.default_feature,
            "default_metric": self.default_metric,
            "default_dashboard_id": self.default_dashboard_id,
            "default_experiment_id": self.default_experiment_id,
            "primary_segments": list(self.primary_segments),
            "source_systems": list(self.source_systems),
            "glossary": self.glossary,
        }


DEFAULT_DOMAIN = DomainConfig(
    domain_id="pricing_growth",
    display_name="Pricing Growth Analytics",
    default_feature="bundle_discount",
    default_metric="gmv",
    default_dashboard_id="dash-bundle-growth",
    default_experiment_id="exp-bundle-floor-17",
    primary_segments=("new_users", "returning_users"),
    source_systems=("metric_registry", "data_catalog", "warehouse", "dashboards", "lark"),
    glossary={
        "bundle_discount": "Dynamic discounting feature for combined cart purchases.",
        "gmv": "Gross merchandise value after discounts and before refunds.",
        "returning_users": "Users with a prior paid order before the analysis window.",
        "checkout_conversion": "Completed checkouts divided by checkout starts.",
    },
)

