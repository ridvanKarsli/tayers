"""Kurulum komutları: ayar dosyası ve veritabanı şeması kontrolleri."""

from collections.abc import Mapping

from tayers_analysis.cli.command import Command, CommandContext, ExitCode
from tayers_analysis.shared.domain.schema import SchemaCompatibility

_SCHEMA_ADVICE: Mapping[SchemaCompatibility, str] = {
    SchemaCompatibility.COMPATIBLE: "Şema uyumlu.",
    SchemaCompatibility.DATABASE_BEHIND: (
        "Veritabanı şeması geride. Backend'i yeniden başlatın; Flyway eksik migration'ları uygular."
    ),
    SchemaCompatibility.DATABASE_AHEAD: (
        "Veritabanı şeması analiz motorundan yeni. Analiz motorunu ve "
        "config.yaml içindeki expected_schema_version değerini güncelleyin."
    ),
}


def report_schema(context: CommandContext) -> ExitCode:
    """Şema uyumunu yazdırır. Veritabanına yazan her komut önce bunu çağırır (Bölüm 6.1/5)."""
    result = context.services.verify_schema().execute()
    context.out.write(
        f"Beklenen şema sürümü: {result.expected} | Veritabanı: {result.actual}\n"
        f"{_SCHEMA_ADVICE[result.compatibility]}\n"
    )
    return ExitCode.OK if result.is_compatible else ExitCode.SCHEMA_INCOMPATIBLE


def _validate_config(context: CommandContext) -> ExitCode:
    config = context.services.config()
    context.out.write(
        f"Ayar dosyası geçerli: {context.services.settings.config_path} "
        f"(config_version={config.config_version})\n"
    )
    return ExitCode.OK


SETUP_COMMANDS: tuple[Command, ...] = (
    Command("validate-config", "config.yaml dosyasını doğrular.", _validate_config),
    Command(
        "check-schema", "Veritabanı şemasının analiz motoruyla uyumunu doğrular.", report_schema
    ),
)
