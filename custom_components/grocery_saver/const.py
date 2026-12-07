"""Constants for Grocery Saver."""

DOMAIN = "grocery_saver"

CONF_TODO_ENTITY = "todo_entity"
CONF_STORES = "stores"
CONF_CACHE_HOURS = "cache_hours"
CONF_UPDATE_MINUTES = "update_minutes"

DEFAULT_TODO_ENTITY = "todo.shopping_list"
DEFAULT_STORES = ["woolworths", "coles", "aldi"]
DEFAULT_CACHE_HOURS = 12
DEFAULT_UPDATE_MINUTES = 60

STORAGE_VERSION = 1
SERVICE_REFRESH = "refresh"
SERVICE_SEARCH = "search"
SERVICE_ADD_RESULT = "add_search_result"
