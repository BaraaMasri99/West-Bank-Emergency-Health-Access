"""Versioned conversation context shared by the adapter (SCRUM-26) and the page (SCRUM-28)."""
from __future__ import annotations

from copy import deepcopy
from typing import Any

CONTEXT_VERSION = "1.0"
_PLACE_FIELDS = ("place_id", "community_name_en", "community_name_ar", "governorate",
                 "longitude", "latitude")


def new_context() -> dict[str, Any]:
    """An empty context, for a new chat or an explicit reset."""
    return {
        "schema_version": CONTEXT_VERSION,
        "study_area": "west_bank_health_baseline",
        "active_place": None,
        "facility_id": None,
        "facility_class": None,
        "scenario_id": None,
        "closure_id": None,
        "source_ids": [],
        "reference_period": None,
        "measurement": {"method": "modelled_road_network_time", "threshold_min": None,
                        "unit": "minutes"},
        "pending": None,
    }


def context_with_place(context: dict[str, Any], place: dict[str, Any]) -> dict[str, Any]:
    """Set the active place, for example from a map click. Clears the previous destination."""
    updated = deepcopy(context)
    active = {key: place.get(key) for key in _PLACE_FIELDS}
    if updated["active_place"] != active:
        updated["facility_id"] = None
    updated["active_place"] = active
    updated["pending"] = None
    return updated
