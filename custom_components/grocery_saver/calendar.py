"""Meal plan calendar: what's planned for breakfast, lunch and dinner."""

from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import device_info
from .recipe_api import get_book
from .recipe_extras import _takeaway_entry, plan_events


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([MealPlanCalendar(hass, entry)])


def _event(e: dict) -> CalendarEvent:
    return CalendarEvent(start=e["start"], end=e["end"], summary=e["summary"], description=e["description"],
                         uid=f"{e['start'].date().isoformat()}-{e['meal']}")


class MealPlanCalendar(CalendarEntity):
    """calendar.grocery_saver_meal_plan"""

    _attr_has_entity_name = True
    _attr_name = "Meal plan"
    _attr_icon = "mdi:silverware-fork-knife"

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self._attr_unique_id = f"{entry.entry_id}_meal_plan"
        self._attr_device_info = device_info(entry.entry_id)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(get_book(self.hass).add_listener(self._changed))

    @callback
    def _changed(self) -> None:
        self.async_write_ha_state()

    @property
    def event(self) -> CalendarEvent | None:
        """The meal happening now, else the next one in the coming week."""
        now = dt_util.now()
        for e in plan_events(get_book(self.hass), now.date(), now.date() + timedelta(days=7)):
            if e["end"] > now:
                return _event(e)
        return None

    @property
    def extra_state_attributes(self) -> dict:
        book = get_book(self.hass)
        today = dt_util.now().date()
        tonight = (book.plan.get(today.isoformat()) or {}).get("Dinner") or {}
        r = book.recipes.get(tonight.get("recipe_id"))
        away = _takeaway_entry(book, tonight) if tonight.get("takeaway") else None
        return {
            "tonight": f"Takeaway: {away['name']}" if away else r["name"] if r else tonight.get("note"),
            "tonight_takeaway": bool(away),
            "tonight_order_url": away["url"] if away else None,
            "tonight_recipe_id": r["id"] if r else None,
            "tonight_image": r.get("image") if r else None,
            "week": [f"{e['start'].strftime('%a')} {e['meal']}: {e['name']}"
                     for e in plan_events(book, today, today + timedelta(days=6))],
        }

    async def async_get_events(self, hass: HomeAssistant, start_date: datetime, end_date: datetime) -> list[CalendarEvent]:
        tz = dt_util.get_default_time_zone()
        events = plan_events(get_book(hass), start_date.astimezone(tz).date(), end_date.astimezone(tz).date())
        return [_event(e) for e in events if e["end"] > start_date and e["start"] < end_date]
