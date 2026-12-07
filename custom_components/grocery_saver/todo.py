"""Watch list: a to-do list of regular items Grocery Saver prices every night."""

from __future__ import annotations

from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity, TodoListEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, device_info
from .lists import slug
from .coordinator import GrocerySaverCoordinator


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: GrocerySaverCoordinator = entry.runtime_data
    book = coordinator.book

    @callback
    def _new_list(x: dict) -> None:
        async_add_entities([GroceryList(coordinator, entry, x["id"])])

    book.on_new_list = _new_list
    # Name the to-do entities after the list (todo.movie_night), not "Grocery Saver ...".
    reg = er.async_get(hass)
    for x in book.lists:
        old = reg.async_get_entity_id("todo", DOMAIN, f"{entry.entry_id}_list_{x['id']}")
        new = f"todo.{slug(x['name'])}"
        if old and old.startswith("todo.grocery_saver_") and old != new and reg.async_get(new) is None \
                and hass.states.get(new) is None:
            reg.async_update_entity(old, new_entity_id=new, device_id=None)
    async_add_entities([WatchList(coordinator, entry), *(GroceryList(coordinator, entry, x["id"]) for x in book.lists)])

    @callback
    def _started(_event=None) -> None:
        hass.async_create_task(coordinator.async_add_personal_lists())

    if hass.is_running:
        _started()
    else:
        entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, _started))


class GroceryList(TodoListEntity):
    """An extra shopping list (someone's own, or a named one like Movie night)."""

    _attr_has_entity_name = False
    _attr_supported_features = (
        TodoListEntityFeature.CREATE_TODO_ITEM
        | TodoListEntityFeature.DELETE_TODO_ITEM
        | TodoListEntityFeature.UPDATE_TODO_ITEM
        | TodoListEntityFeature.MOVE_TODO_ITEM
        | TodoListEntityFeature.SET_DESCRIPTION_ON_ITEM
    )

    def __init__(self, coordinator: GrocerySaverCoordinator, entry: ConfigEntry, list_id: str) -> None:
        self.coordinator = coordinator
        self.book = coordinator.book
        self.list_id = list_id
        self._attr_unique_id = f"{entry.entry_id}_list_{list_id}"
        # No device, so the list is just called "Movie night" on the To-do page and for Assist.
        x = self.book.get(list_id) or {}
        self._attr_name = x.get("name", "List")
        self._attr_icon = "mdi:account-heart-outline" if x.get("owner") else "mdi:format-list-checks"

    async def async_added_to_hass(self) -> None:
        @callback
        def _changed(list_id: str | None) -> None:
            if list_id != self.list_id:
                return
            x = self.book.get(self.list_id)
            if x is None:
                self.hass.async_create_task(self._async_gone())
                return
            self._attr_name = x["name"]
            self.async_write_ha_state()

        self.async_on_remove(self.book.add_listener(_changed))

    async def _async_gone(self) -> None:
        reg = er.async_get(self.hass)
        if self.registry_entry:
            reg.async_remove(self.entity_id)
        else:
            await self.async_remove()

    @property
    def todo_items(self) -> list[TodoItem]:
        return [
            TodoItem(summary=i["summary"], uid=i["uid"], description=i.get("description"),
                     status=TodoItemStatus.COMPLETED if i["status"] == "completed" else TodoItemStatus.NEEDS_ACTION)
            for i in self.book.items(self.list_id)
        ]

    async def async_create_todo_item(self, item: TodoItem) -> None:
        self.book.add_item(self.list_id, item.summary or "", item.description)

    async def async_update_todo_item(self, item: TodoItem) -> None:
        self.book.update_item(self.list_id, item.uid, item.summary,
                              getattr(item.status, "value", item.status) if item.status else None, item.description)

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        self.book.remove_items(self.list_id, uids)

    async def async_move_todo_item(self, uid: str, previous_uid: str | None = None) -> None:
        self.book.move_item(self.list_id, uid, previous_uid)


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
