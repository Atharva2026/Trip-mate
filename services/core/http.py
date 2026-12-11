"""Shared HTTP settings for outbound calls to open data services."""

import os

# Nominatim, Overpass and OSRM ask clients to identify themselves. Keep this
# generic: it must never carry a user's personal details.
USER_AGENT = os.getenv("TRIPMATE_USER_AGENT", "TripMateRehearsal/0.1 (open-source trip simulator)")
