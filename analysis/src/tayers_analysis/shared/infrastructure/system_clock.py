"""``Clock`` portunun gerçek saat uygulaması (UTC)."""

from datetime import UTC, datetime


class SystemClock:
    """Sistem saati, her zaman UTC."""

    def now(self) -> datetime:
        """Saat dilimli (UTC) şimdiki zaman."""
        return datetime.now(UTC)
