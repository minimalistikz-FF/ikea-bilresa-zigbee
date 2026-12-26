"""More room for group messages in a Silicon Labs coordinator.

While you turn it, the wheel sends a group message about every 0.3 seconds. The coordinator remembers each of them for about ten seconds, and with the
default settings it accepts 9: the next ones are dropped, and the wheel seems frozen for 6 to 9 seconds. A bigger table can only be asked for right after
the coordinator restarts, before the network is up, so it has to happen while ZHA is connecting. Nothing is written to the coordinator for good.
"""

from __future__ import annotations

import functools
import logging

_LOGGER = logging.getLogger(__name__)

SIZES = (100, 60, 40, 30, 20)  # the first one the coordinator accepts; 6 bytes each. Default: 15, of which 9 can be used by incoming messages
TABLE = 0x2B  # EzspConfigId.CONFIG_BROADCAST_TABLE_SIZE
THRESHOLD = 0x35  # EzspConfigId.CONFIG_NEW_BROADCAST_ENTRY_THRESHOLD
MARK = "_bilresa_room"


async def _enlarge(ezsp) -> int:
    """Ask for the biggest table; how many incoming group messages it holds."""
    from bellows.types import EzspConfigId  # noqa: PLC0415

    table, threshold = EzspConfigId(TABLE), EzspConfigId(THRESHOLD)
    for size in SIZES:
        if int((await ezsp.setConfigurationValue(configId=table, value=size))[0]) == 0:
            break
    status, size = await ezsp.getConfigurationValue(configId=table)
    if int(status) != 0:
        raise ValueError(f"the coordinator does not say how big the table is ({status!r})")
    await ezsp.setConfigurationValue(configId=threshold, value=size)
    status, room = await ezsp.getConfigurationValue(configId=threshold)
    if int(status) != 0:
        raise ValueError(f"the coordinator does not say how much of the table can be used ({status!r})")
    return int(room)


def install() -> None:
    """From now on every connection to a Silicon Labs coordinator starts by asking for more room. Runs in a thread: importing bellows takes a while."""
    from bellows.ezsp import EZSP  # noqa: PLC0415

    original = EZSP.write_config
    if hasattr(original, MARK):
        return

    @functools.wraps(original)
    async def write_config(self, *args, **kwargs):
        # before the settings of ZHA: the last of them takes all the memory that is left
        room = 0
        try:
            room = await _enlarge(self)
            _LOGGER.info("Room for %s incoming group messages", room)
        except Exception as error:  # noqa: BLE001 - whatever happens, ZHA has to start
            _LOGGER.warning("No bigger table for group messages, the wheel may freeze after three seconds of turning: %r", error)
        setattr(self, MARK, room)
        return await original(self, *args, **kwargs)

    setattr(write_config, MARK, original)
    EZSP.write_config = write_config


def uninstall() -> None:
    """The next connection is a normal one."""
    from bellows.ezsp import EZSP  # noqa: PLC0415

    if (original := getattr(EZSP.write_config, MARK, None)) is not None:
        EZSP.write_config = original


def missed(app) -> bool:
    """Has this coordinator been started without us?"""
    ezsp = getattr(app, "_ezsp", None)
    return ezsp is not None and MARK not in vars(ezsp)
