"""Shared constants for CampaignLift."""

ID_COLUMN = None

TREATMENT_COLUMN = "segment"
OUTCOME_COLUMNS = ["visit", "conversion", "spend"]

PRE_TREATMENT_FEATURES = [
    "recency",
    "history_segment",
    "history",
    "mens",
    "womens",
    "zip_code",
    "newbie",
    "channel",
]

REQUIRED_COLUMNS = PRE_TREATMENT_FEATURES + [
    TREATMENT_COLUMN,
    "visit",
    "conversion",
    "spend",
]

EXPECTED_ROWS = 64000

