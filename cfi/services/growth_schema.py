"""Rafiq Growth Intelligence: the versioned event schema (v1).

Every field has a closed set of allowed values (or a strict pattern) and a privacy classification. There is no
free-text field, no user, visitor, tenant or device identifier, and no location. `event_id` exists only to drop
duplicates and is kept for the short receipt window, never with the aggregates.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

EVENT_VERSION = 1

EVENTS: dict[str, tuple[str, ...]] = {
    "acquisition": ("landing_opened", "product_viewed", "install_clicked", "install_confirmed",
                    "activation_completed"),
    "usage": ("skill_invoked", "feedback_analysis_started", "feedback_analysis_completed",
              "feedback_analysis_failed", "problem_identified", "quick_win_presented", "quick_win_selected"),
    "research": ("research_offered", "research_accepted", "research_started", "research_source_verified",
                 "research_completed", "research_failed", "research_solution_selected"),
    "improvement": ("action_created", "action_approved", "action_completed", "measurement_started",
                    "outcome_verified"),
    "quality": ("result_feedback_positive", "result_feedback_negative", "result_feedback_skipped",
                "workflow_abandoned", "integration_failed"),
}
EVENT_CATEGORY = {name: category for category, names in EVENTS.items() for name in names}

# Events a browser on a Rafiq-owned page may send. Everything else must come from a server-side integration
# that observed it (Rafiq API, MCP server, installer), so a page cannot claim an install or a verified outcome.
CLIENT_EVENTS = frozenset({
    "landing_opened", "product_viewed", "install_clicked", "quick_win_selected", "research_accepted",
    "result_feedback_positive", "result_feedback_negative", "result_feedback_skipped", "workflow_abandoned",
})

SOURCE_PLATFORMS = ("website", "chatgpt", "claude", "codex", "antigravity", "mcp", "workspace", "installer",
                    "other")
CHANNELS = ("direct", "instagram", "tiktok", "facebook", "linkedin", "github", "whatsapp", "partner", "search",
            "other")
PRODUCTS = ("feedback-intelligence", "finance", "rd", "business-improvement", "hub")
SKILLS = ("none", "rafiq-manager", "cfi-business-analyst", "rafiq-business-developer", "rafiq-rd",
          "product-rd", "financial-advisor", "rafiq-business-xray")
STATUSES = ("ok", "failed", "abandoned", "skipped")
PROBLEM_CATEGORIES = ("none", "service_speed", "product_quality", "staff", "price_value", "cleanliness",
                      "availability", "digital_experience", "delivery", "other")
INDUSTRIES = ("none", "cafe", "restaurant", "retail", "services", "health_beauty", "education", "hospitality",
              "other")
RESEARCH_CATEGORIES = ("none", "operations", "customer_experience", "pricing", "product_development",
                       "workforce", "marketing", "finance", "other")
EXPERIMENT_STATUSES = ("none", "planned", "running", "completed", "verified", "stopped")
LANGUAGES = ("ar", "en", "other")

# Privacy classification per field (documented in docs/privacy/GROWTH_DATA_INVENTORY.md).
PRIVACY = {
    "event_name": "aggregate_dimension", "event_version": "technical", "occurred_at": "coarsened_to_utc_day",
    "source_platform": "aggregate_dimension", "distribution_channel": "aggregate_dimension",
    "campaign_id": "aggregate_dimension", "product_id": "aggregate_dimension", "skill_id": "aggregate_dimension",
    "event_category": "derived", "event_status": "aggregate_dimension", "problem_category": "aggregate_dimension",
    "industry_category": "aggregate_dimension", "research_category": "aggregate_dimension",
    "experiment_status": "aggregate_dimension", "language": "aggregate_dimension",
    "identity_version": "technical", "package_version": "technical",
    "event_id": "short_lived_operational_identifier",
}

_SEMVER = r"^\d{1,3}\.\d{1,3}\.\d{1,3}$"
_CAMPAIGN = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
MAX_AGE = timedelta(days=2)
MAX_SKEW = timedelta(minutes=10)


def _literal(values: tuple[str, ...]):
    return Literal[values]  # type: ignore[valid-type]


class GrowthEvent(BaseModel):
    """One observed event. Unknown fields are rejected."""
    model_config = ConfigDict(extra="forbid", frozen=True)

    event_name: _literal(tuple(EVENT_CATEGORY))  # type: ignore[valid-type]
    event_version: Literal[1] = 1
    occurred_at: datetime
    event_id: str = Field(pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
    source_platform: _literal(SOURCE_PLATFORMS)  # type: ignore[valid-type]
    distribution_channel: _literal(CHANNELS) = "direct"  # type: ignore[valid-type]
    campaign_id: str = "none"
    product_id: _literal(PRODUCTS)  # type: ignore[valid-type]
    skill_id: _literal(SKILLS) = "none"  # type: ignore[valid-type]
    event_status: _literal(STATUSES) = "ok"  # type: ignore[valid-type]
    problem_category: _literal(PROBLEM_CATEGORIES) = "none"  # type: ignore[valid-type]
    industry_category: _literal(INDUSTRIES) = "none"  # type: ignore[valid-type]
    research_category: _literal(RESEARCH_CATEGORIES) = "none"  # type: ignore[valid-type]
    experiment_status: _literal(EXPERIMENT_STATUSES) = "none"  # type: ignore[valid-type]
    language: _literal(LANGUAGES) = "ar"  # type: ignore[valid-type]
    identity_version: str = Field(default="0.0.0", pattern=_SEMVER)
    package_version: str = Field(default="0.0.0", pattern=_SEMVER)

    @field_validator("campaign_id")
    @classmethod
    def _campaign(cls, value: str) -> str:
        if not _CAMPAIGN.match(value):
            raise ValueError("campaign_id must be a lowercase slug of at most 40 characters")
        return value

    @field_validator("occurred_at")
    @classmethod
    def _recent(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("occurred_at must include a timezone")
        now = datetime.now(timezone.utc)
        if value > now + MAX_SKEW or value < now - MAX_AGE:
            raise ValueError("occurred_at is outside the accepted window")
        return value

    @property
    def event_category(self) -> str:
        return EVENT_CATEGORY[self.event_name]


CHANNEL_FROM_UTM_SOURCE = {
    "instagram": "instagram", "ig": "instagram", "tiktok": "tiktok", "facebook": "facebook", "fb": "facebook",
    "linkedin": "linkedin", "github": "github", "whatsapp": "whatsapp", "wa": "whatsapp", "partner": "partner",
    "google": "search", "bing": "search",
}


def attribution_from_utm(utm_source: str | None, utm_campaign: str | None) -> tuple[str, str]:
    """Map standard UTM values to an allowed channel and a campaign slug. Unknown sources become 'other'."""
    source = (utm_source or "").strip().lower()
    channel = "direct" if not source else CHANNEL_FROM_UTM_SOURCE.get(source, "other")
    slug = re.sub(r"[^a-z0-9-]+", "-", (utm_campaign or "").strip().lower()).strip("-")[:40]
    return channel, (slug if slug and _CAMPAIGN.match(slug) else "none")
