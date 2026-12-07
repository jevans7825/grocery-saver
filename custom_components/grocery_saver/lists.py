"""Extra shopping lists: one for each person, plus named lists like "Movie night".

The main list stays Home Assistant's own shopping list (so voice and the
companion app keep working). Every extra list here is also a to-do entity,
so it shows on the To-do lists page and works with Assist.
"""

from __future__ import annotations

import re
import uuid
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN

MAIN = "main"
MAIN_NAME = "Main list"


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "list"


def personal_name(person_name: str) -> str:
    first = (person_name or "").strip().split(" ")[0] or "My"
    return f"{first}'s list" if first != "My" else "My list"


class ListBook:
    """Stores the extra lists and their items."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self.hass = hass
        self._store = Store[dict[str, Any]](hass, 1, f"{DOMAIN}.{entry_id}.lists")
        # [{"id", "name", "owner" (HA user id or ""), "items": [{"uid", "summary", "status", "description"}]}]
        self.lists: list[dict[str, Any]] = []
        self.skip_owners: list[str] = []  # people whose own list was deleted (don't recreate it)
        self._listeners: list[Any] = []
        self.on_new_list: Any = None  # set by the todo platform

    async def async_load(self) -> None:
        saved = await self._store.async_load() or {}
        self.lists = saved.get("lists", [])
        self.skip_owners = saved.get("skip_owners", [])

    def _save(self) -> None:
        self._store.async_delay_save(lambda: {"lists": self.lists, "skip_owners": self.skip_owners}, 5)

    def add_listener(self, cb) -> Any:
        self._listeners.append(cb)
        return lambda: self._listeners.remove(cb)

    def changed(self, list_id: str | None = None) -> None:
        self._save()
        for cb in list(self._listeners):
            cb(list_id)

    # ---- lists ----
    def get(self, list_id: str) -> dict[str, Any] | None:
        return next((x for x in self.lists if x["id"] == list_id), None)

    def owned_by(self, user_id: str | None) -> dict[str, Any] | None:
        if not user_id:
            return None
        return next((x for x in self.lists if x.get("owner") == user_id), None)

    def find(self, key: str) -> dict[str, Any] | None:
        """Find a list by id, name or slug (case doesn't matter)."""
        k = (key or "").strip().lower()
        for x in self.lists:
            if k in (x["id"], x["name"].lower(), slug(x["name"])):
                return x
        return None

    def create(self, name: str, owner: str = "") -> dict[str, Any]:
        name = " ".join((name or "").split())[:40]
        if not name:
            raise ValueError("Give the list a name")
        if name.lower() in (MAIN, MAIN_NAME.lower(), "mine", "my list") and not owner:
            raise ValueError(f"{name} is already taken")
        if self.find(name):
            raise ValueError(f"There's already a list called {name}")
        new = {"id": uuid.uuid4().hex[:10], "name": name, "owner": owner, "items": []}
        if owner in self.skip_owners:
            self.skip_owners.remove(owner)
        self.lists.append(new)
        if self.on_new_list:
            self.on_new_list(new)
        self.changed(new["id"])
        return new

    def delete(self, list_id: str) -> dict[str, Any]:
        x = self.get(list_id)
        if x is None:
            raise ValueError("No such list")
        if x.get("owner") and x["owner"] not in self.skip_owners:
            self.skip_owners.append(x["owner"])
        self.lists.remove(x)
        self.changed(list_id)
        return x

    def rename(self, list_id: str, name: str) -> None:
        x = self.get(list_id)
        name = " ".join((name or "").split())[:40]
        if x is None or not name:
            raise ValueError("No such list")
        other = self.find(name)
        if other and other is not x:
            raise ValueError(f"There's already a list called {name}")
        x["name"] = name
        self.changed(list_id)

    # ---- items (same shape as todo.get_items) ----
    def items(self, list_id: str) -> list[dict[str, Any]]:
        x = self.get(list_id)
        return [dict(i) for i in x["items"]] if x else []

    def add_item(self, list_id: str, summary: str, description: str | None = None) -> str:
        x = self.get(list_id)
        if x is None:
            raise ValueError("No such list")
        uid = uuid.uuid4().hex[:12]
        x["items"].append({"uid": uid, "summary": summary, "status": "needs_action", "description": description})
        self.changed(list_id)
        return uid

    def _item(self, list_id: str, uid: str) -> dict[str, Any]:
        x = self.get(list_id)
        for i in (x or {}).get("items", []):
            if i["uid"] == uid or i["summary"].lower() == str(uid).lower():
                return i
        raise ValueError(f"{uid} isn't on that list")

    def update_item(self, list_id: str, uid: str, summary: str | None = None, status: str | None = None,
                    description: str | None = None) -> None:
        i = self._item(list_id, uid)
        if summary:
            i["summary"] = summary
        if status in ("needs_action", "completed"):
            i["status"] = status
        if description is not None:
            i["description"] = description or None
        self.changed(list_id)

    def remove_items(self, list_id: str, uids: list[str]) -> None:
        x = self.get(list_id)
        if x is None:
            return
        drop = {self._item(list_id, u)["uid"] for u in uids}
        x["items"] = [i for i in x["items"] if i["uid"] not in drop]
        self.changed(list_id)

    def move_item(self, list_id: str, uid: str, previous_uid: str | None) -> None:
        x = self.get(list_id)
        it = self._item(list_id, uid)
        x["items"].remove(it)
        pos = 0
        if previous_uid:
            pos = next((n + 1 for n, i in enumerate(x["items"]) if i["uid"] == previous_uid), len(x["items"]))
        x["items"].insert(pos, it)
        self.changed(list_id)

    def remove_completed(self, list_id: str) -> None:
        x = self.get(list_id)
        if x:
            x["items"] = [i for i in x["items"] if i["status"] != "completed"]
            self.changed(list_id)

    def all_summaries(self) -> set[str]:
        return {i["summary"].lower() for x in self.lists for i in x["items"]}
