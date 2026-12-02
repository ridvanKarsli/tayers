"""Otomatik güncellemenin dış dünyayla sözleşmeleri (D-083)."""

from __future__ import annotations

from collections.abc import Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Protocol

from tayers_analysis.automation.domain.disk import DiskUsage
from tayers_analysis.automation.domain.schedule import JobRecords
from tayers_analysis.fire.application.ports import FireImportSummary, FireReport


class JobHistory(Protocol):
    """``job_runs`` tablosunun okunması."""

    def records(self, job_name: str) -> JobRecords:
        """İşin son başarılı ve son biten çalışması."""
        ...

    def abandon_running(self, job_name: str) -> int:
        """Süreç durduğu için ``running`` kalmış kayıtları hatalı kapatır; kapatılan sayısı."""
        ...


class JobLock(Protocol):
    """Aynı işin iki yerde aynı anda çalışmasını önleyen kilit."""

    def hold(self, job_name: str) -> AbstractContextManager[bool]:
        """Kilidi almayı dener; ``True``: alındı (blok bitince bırakılır)."""
        ...


class DiskMonitor(Protocol):
    """Disklerin boş yeri (D-093)."""

    def usage(self) -> Sequence[DiskUsage]:
        """İzlenen her diskin ölçümü."""
        ...


class OutcomeKind(StrEnum):
    """Bir çalışmanın sonucu."""

    UPDATED = "güncellendi"
    UNCHANGED = "değişiklik yok"
    HELD = "bekletildi"


@dataclass(frozen=True, slots=True)
class Outcome:
    """Bir işin sonucu: tür, yapılan iş sayısı ve kullanıcıya gösterilecek satırlar."""

    kind: OutcomeKind
    items: int
    lines: tuple[str, ...] = ()


class Pipeline(Protocol):
    """Zamanlanabilir bir iş: girdiyi yeniler, gereken sonuçları yeniden hesaplar."""

    def run(self, *, approve: bool) -> Outcome:
        """Çalışır. ``approve``: kalite kapısı bu kez atlanır (insan onayı)."""
        ...


# -- Yangın güncellemesinin kullandığı kullanım senaryoları --------------------------------


class FireHistoryImport(Protocol):
    """Yangın tablosunu arşivle eşitler."""

    def execute(self, *, force: bool = False, gated: bool = False) -> FireImportSummary:
        """Değişiklik varsa yükler."""
        ...

    def data_end(self) -> date | None:
        """Sayılan verinin kaynağındaki son gün."""
        ...

    def coverage_gaps(self) -> list[str]:
        """Standart arşiv ile hızlı ürün arasında kalan günler (açıklama satırları)."""
        ...


class FireComputation(Protocol):
    """Bir ilin yangın riskini hesaplar."""

    def is_current(self, province: str) -> bool:
        """İlin sonucu güncel girdilerle aynı mı."""
        ...

    def execute(self, province: str, *, gated: bool = False) -> FireReport:
        """İli hesaplar ve yayımlar (kapı açıksa kapıdan geçerek)."""
        ...


class ProvinceCatalog(Protocol):
    """Hesaplanmış iller."""

    def computed_provinces(self) -> Sequence[str]:
        """Çekirdek motor sonucu olan iller."""
        ...


# -- Yol ve sınır güncellemelerinin kullandığı kullanım senaryoları -------------------------


class ProvinceStage(Protocol):
    """İl başına bir hesap aşaması (eşleştirme, çekirdek motor)."""

    def is_current(self, province: str) -> bool:
        """İlin sonucu güncel girdilerle aynı mı."""
        ...

    def execute(self, province: str, *, gated: bool = False) -> object:
        """İli hesaplar ve yayımlar (kapı açıksa kapıdan geçerek)."""
        ...
