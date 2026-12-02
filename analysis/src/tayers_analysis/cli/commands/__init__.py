"""Tüm CLI komutları. Yeni komut = ilgili modüle bir ``Command`` ve buraya bir satır."""

from tayers_analysis.cli.command import Command
from tayers_analysis.cli.commands.access import ACCESS_COMMANDS
from tayers_analysis.cli.commands.archive import ARCHIVE_COMMANDS
from tayers_analysis.cli.commands.automation import AUTOMATION_COMMANDS
from tayers_analysis.cli.commands.fire import FIRE_COMMANDS
from tayers_analysis.cli.commands.settlements import SETTLEMENT_COMMANDS
from tayers_analysis.cli.commands.setup import SETUP_COMMANDS
from tayers_analysis.cli.commands.sources import SOURCE_COMMANDS

COMMANDS: tuple[Command, ...] = (
    *SETUP_COMMANDS,
    *ARCHIVE_COMMANDS,
    *SOURCE_COMMANDS,
    *SETTLEMENT_COMMANDS,
    *ACCESS_COMMANDS,
    *FIRE_COMMANDS,
    *AUTOMATION_COMMANDS,
)
