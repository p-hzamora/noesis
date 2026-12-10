"""The noesis banner, shown only at the top of the root `--help` on an interactive terminal."""

import os
import sys
from typing import ClassVar, Final

from typer._click.core import Context
from typer._click.formatting import HelpFormatter
from typer.core import TyperGroup

BANNER: Final[str] = """\
⠀⠀⠀⠀⠀⠀⢀⣴⠯⠆⠉⠁⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⣠⠧⠇⠀⠀⠀⠀⢀⠀⣠⣄⣀⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⢸⣷⠛⠀⠀⠀⣀⡦⡿⠉⠉⠁⠉⠈⠁⠺⠗⢄⡤⡀⠀⠀⠀
⠀⠀⠀⢴⡚⠀⠀⠀⢐⠟⠁⠀⢠⣀⣤⣄⣀⠀⠀⠀⠘⠷⣳⣆⡀⠀  ╔╗╔╔═╗╔═╗╔═╗╦╔═╗
⠀⠀⠀⠈⣿⠃⠀⠀⠘⣫⣤⣔⣫⠉⡈⠀⠁⠻⢦⠀⠀⠀⠘⠟⠓⠀  ║║║║ ║║╣ ╚═╗║╚═╗
⣧⡄⠀⠀⠈⢻⣴⡄⠀⠀⡼⣩⠭⠏⢿⡆⠀⠀⠘⢹⡄⠀⠀⠀⠀⠀  ╝╚╝╚═╝╚═╝╚═╝╩╚═╝
⢀⣇⣀⠀⠀⠀⠀⠈⠻⠋⠋⠁⠀⢀⣬⠃⠀⠀⠀⢸⠤⠀⠀⠀⠀⠀
⠀⠉⠛⡝⢦⡀⢀⣀⠀⠀⡤⣠⡬⠺⠉⠀⠀⠀⣐⡋⠀⠀⠀⠀⠀⠀  memory for coding agents
⠀⠀⠀⠀⠈⠉⠁⠋⠉⠉⠁⠀⠀⠀⠀⣀⡀⡷⠢⠇⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢠⠴⠴⠟⠉⠀⠀⠀⠀⠀⠀⠀⠀⠀
"""

NO_BANNER_ENV: Final[str] = "NOESIS_NO_BANNER"


def banner_wanted() -> bool:
    """Return True when stdout is a terminal and the user has not opted out.

    Scripts, pipes, `--json` consumers and agents never see the banner: stdout is not a
    terminal for them, so the output contract of every command stays unchanged.
    """
    return sys.stdout.isatty() and not os.environ.get(NO_BANNER_ENV)


class BannerGroup(TyperGroup):
    """Root command group: banner before the help page, commands in a declared order.

    Typer lists plain commands before sub-apps, which scrambles help panels. `command_order`
    names the commands top to bottom; panels appear in the order of their first command.
    """

    command_order: ClassVar[tuple[str, ...]] = ()

    def list_commands(self, ctx: Context) -> list[str]:
        names = super().list_commands(ctx)
        rank = {name: index for index, name in enumerate(self.command_order)}
        return sorted(names, key=lambda name: rank.get(name, len(rank)))

    def format_help(self, ctx: Context, formatter: HelpFormatter) -> None:
        if banner_wanted():
            sys.stdout.write(BANNER)
        super().format_help(ctx, formatter)
