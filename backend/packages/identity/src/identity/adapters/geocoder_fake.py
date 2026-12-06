"""``GEOCODER_PROVIDER=fake``: deterministic Cairo values, no network (CI, tests, load tests)."""

from __future__ import annotations

from identity.domain.address import AddressLookup


class FakeGeocoder:
    """Implements ``identity.domain.address.ReverseGeocoder``."""

    name = "fake"

    async def reverse(self, lat: float, lng: float) -> AddressLookup:
        return AddressLookup(governorate="القاهرة", district="قصر النيل", street="ميدان التحرير")
