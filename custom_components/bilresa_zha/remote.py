"""Reads the messages of the remote. ZHA passes on the command but not the group, and the group is the only thing that tells the channels apart."""

from __future__ import annotations

from typing import Any

from .const import FIRST_GROUP, LEVEL, ON_OFF, SCENES

IKEA = 0x117C
FRESH = 5  # seconds since the last new message. Later the numbers are not compared: with new batteries they start again
BEHIND = 30  # a late message is at most this many numbers old


class Frame:
    """The header of a Zigbee cluster message, and what follows it."""

    def __init__(self, data: bytes) -> None:
        """Take it apart; ValueError if it is too short."""
        control = data[0] if data else 0
        size = 5 if control & 0x04 else 3
        if len(data) < size:
            raise ValueError("too short")
        self.specific = control & 0x03 == 1  # a command of the cluster, not one that every cluster has
        self.answer = bool(control & 0x08)  # from the server of the cluster to the client
        self.no_reply = bool(control & 0x10)
        self.maker = int.from_bytes(data[1:3], "little") if control & 0x04 else None
        self.sequence = data[size - 2]
        self.command = data[size - 1]
        self.body = data[size:]


class Order:
    """With a weak signal the remote has to repeat itself, and an old message can arrive after a newer one.

    The wheel sends the level it has reached, so the old one would look like a turn back and forth. But every message has a number, one higher each
    time, and there is one counter for the wheel, the clicks and the three channels.
    """

    def __init__(self) -> None:
        """One for each remote."""
        self.number: int | None = None
        self.moved = 0.0

    def late(self, number: int, now: float) -> bool:
        """Is this message older than the last one?"""
        if self.number is not None and now - self.moved < FRESH and 0 < (self.number - number) % 256 <= BEHIND:
            return True
        self.number, self.moved = number, now
        return False


def action(cluster: int, frame: Frame, group: int | None) -> dict[str, Any] | None:
    """What has been done with the remote, in the words of Zigbee2MQTT; None if this message says something else."""
    if not frame.specific or frame.answer:
        return None
    body = frame.body
    if cluster == ON_OFF and frame.maker is None and frame.command in (0, 1):
        said = {"action": "on" if frame.command else "off"}
    elif cluster == LEVEL and frame.maker is None and frame.command in (0, 4) and body:
        said = {"action": "brightness_move_to_level", "action_level": body[0]}
    elif cluster == SCENES and frame.maker == IKEA and frame.command == 7 and len(body) >= 2:
        # two clicks, or three. The remote does not say on which channel
        return {"action": "off_double" if int.from_bytes(body[:2], "little") == 257 else "on_double"}
    else:
        return None
    if group:
        said["action_group"] = group
    said["channel"] = group - FIRST_GROUP + 1 if group and 0 <= group - FIRST_GROUP <= 2 else 1
    return said
