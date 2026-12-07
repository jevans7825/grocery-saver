"""Watch list: a to-do list of regular items Grocery Saver prices every night."""

from __future__ import annotations

from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity, TodoListEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, device_info
from .coordinator import GrocerySaverCoordinator


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([WatchList(entry.runtime_data, entry)])


class WatchList(TodoListEntity):
    _attr_has_entity_name = True
    _attr_name = "Watch list"
    _attr_icon = "mdi:eye-outline"
    _attr_supported_features = (
        TodoListEntityFeature.CREATE_TODO_ITEM
        | TodoListEntityFeature.DELETE_TODO_ITEM
        | TodoListEntityFeature.UPDATE_TODO_ITEM
    )

    def __init__(self, coordinator: GrocerySaverCoordinator, entry: ConfigEntry) -> None:
        self.coordinator = coordinator
        self._attr_unique_id = f"{entry.entry_id}_watch_list"
        self._attr_device_info = device_info(entry.entry_id)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.coordinator.add_watch_listener(self.async_write_ha_state))

    @property
    def todo_items(self) -> list[TodoItem]:
        rows = {r["item"].lower(): r for r in self.coordinator.watch_result.get("rows", [])}
        names = {"woolworths": "Woolworths", "coles": "Coles", "aldi": "Aldi"}
        items = []
        for w in self.coordinator.watch:
            best = (rows.get(w["summary"].lower()) or {}).get("best")
            desc = f"{names.get(best['store'], best['store'])} ${best['price']:.2f}" if best else None
            items.append(TodoItem(summary=w["summary"], uid=w["uid"], status=TodoItemStatus.NEEDS_ACTION, description=desc))
        return items

    async def async_create_todo_item(self, item: TodoItem) -> None:
        self.coordinator.watch_add(item.summary or "")

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        self.coordinator.watch_remove(uids)

    async def async_update_todo_item(self, item: TodoItem) -> None:
        if item.status == TodoItemStatus.COMPLETED:
            # Ticking an item on a watch list means "stop watching".
            self.coordinator.watch_remove([item.uid])
        elif item.summary:
            self.coordinator.watch_rename(item.uid, item.summary)
