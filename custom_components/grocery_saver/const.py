"""Constants for Grocery Saver."""

DOMAIN = "grocery_saver"

CONF_TODO_ENTITY = "todo_entity"
CONF_STORES = "stores"
CONF_CACHE_HOURS = "cache_hours"
CONF_UPDATE_MINUTES = "update_minutes"
CONF_NOTIFY = "notify_service"
CONF_IGA_STORE = "iga_store"

DEFAULT_TODO_ENTITY = "todo.shopping_list"
DEFAULT_STORES = ["woolworths", "coles", "aldi", "iga"]
# IGA prices differ per store. 21776 = IGA Condell Park (Simmat Ave), picked by Jayson.
DEFAULT_IGA_STORE = "21776"
DEFAULT_CACHE_HOURS = 12
DEFAULT_UPDATE_MINUTES = 60

# Woolworths' temporary browse-only site. Only ever opened by a person tapping a
# link: its terms don't allow automated access, so nothing here may fetch it.
WOOLWORTHS_BROWSE_SEARCH = "https://browse.woolworths.com.au/search?q="

STORAGE_VERSION = 1
SERVICE_REFRESH = "refresh"
SERVICE_SEARCH = "search"
SERVICE_ADD_RESULT = "add_search_result"


def device_info(entry_id: str):
    from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo

    return DeviceInfo(
        identifiers={(DOMAIN, entry_id)}, name="Grocery Saver",
        manufacturer="Grocery Saver", entry_type=DeviceEntryType.SERVICE,
    )
