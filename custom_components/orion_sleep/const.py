"""Constants for the Orion Sleep integration."""

# Entry-data key strings are defined once in migration.py (which must stay
# import-free for the tests) and re-exported here.
from .migration import (  # noqa: F401  (re-exported)
    API_KEY_PREFIX,
    AUTH_METHOD_API_KEY,
    CONF_API_KEY,
    CONF_AUTH_METHOD,
    CONF_AUTH_VALUE,
    CONF_PARTNER_API_KEY,
    CONF_PARTNER_AUTH_METHOD,
    CONF_PARTNER_AUTH_VALUE,
    CONF_PARTNER_KEY_REQUIRED,
)
from .parsing import DEFAULT_RELATIVE_TEMP_TABLE  # noqa: F401  (re-exported)

DOMAIN = "orion_sleep"

# Orion's official API (https://docs.orionsleep.com). Every request path
# starts with /v1; tests/test_spec_paths.py checks them against openapi.json.
API_BASE_URL = "https://api.orionsleep.com"
REQUEST_TIMEOUT_SECONDS = 30

# Where a user makes an API key. Home Assistant's hassfest refuses web addresses
# in translations, so the texts have the placeholder {api_keys_url} instead.
API_KEYS_URL = "https://docs.orionsleep.com/api-keys"

# Auth: personal API keys (they start with API_KEY_PREFIX, "os_"), sent as a
# bearer token. CONF_AUTH_METHOD is always "api_key" from 2.0.0 on;
# CONF_AUTH_VALUE keeps the 1.x account email/phone as a label.

# Options flow keys
# Slow cadence: devices, schedules, sleep configuration, insights and
# Orion Intelligence changes.
CONF_SCAN_INTERVAL = "scan_interval"
DEFAULT_SCAN_INTERVAL = 600  # 10 minutes
MIN_SCAN_INTERVAL = 60
MAX_SCAN_INTERVAL = 3600
# Fast cadence: the live state of each device (GET /v1/devices/{device_id}).
# The rate-limit page asks not to poll live state in a tight loop.
CONF_LIVE_SCAN_INTERVAL = "live_scan_interval"
DEFAULT_LIVE_SCAN_INTERVAL = 30
MIN_LIVE_SCAN_INTERVAL = 10
MAX_LIVE_SCAN_INTERVAL = 300

# Zone-to-side mapping (options flow)
CONF_ZONE_LEFT = "zone_left"
DEFAULT_ZONE_LEFT = "zone_a"  # zone_a is left by default; swap via options if needed

# Partner account: its own API key in entry.data (CONF_PARTNER_API_KEY); the
# flag in entry.options so that adding/removing a partner triggers the
# options-change reload path. CONF_PARTNER_KEY_REQUIRED is set by the v1 -> v2
# migration for a partner that signed in with a code: the official API needs
# the partner's own key, so the user is asked for one.
CONF_PARTNER_CONFIGURED = "partner_configured"  # bool in options; triggers reload

# Repairs issues (translation keys; the issue id adds the entry id).
ISSUE_PARTNER_KEY_REQUIRED = "partner_api_key_required"
ISSUE_PARTNER_KEY_INVALID = "partner_api_key_invalid"

# Polling details
SCHEDULE_DAYS = 1  # tonight only; GET /v1/schedules always includes week[]
INSIGHTS_SESSION_DAYS = 2  # "last night" and "tonight" counted back from tomorrow
INTELLIGENCE_CHANGES_LIMIT = 20  # one page per slow poll (REQ-026)

# The app shows temperature as a relative offset (-10 to +10). The official
# device list has no per-device scale, so DEFAULT_RELATIVE_TEMP_TABLE
# (defined in parsing.py and imported above: one source of truth) is always
# used.
