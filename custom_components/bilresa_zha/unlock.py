"""Turns on channels 2 and 3 of the remote. No bulb: the Zigbee coordinator itself plays the bulb. It does what extension/bilresa-unlock.js does in Zigbee2MQTT.

In Zigbee mode the remote only offers a channel after it has been bound to it once, up close, through Touchlink. Here the coordinator answers the Touchlink
scan. It says "I am a dimmable light, already on your network, at address 0", and then accepts groups 21658, 21659 and 21660 (channels 1, 2 and 3), exactly
as a bulb would. Nothing is bound to anything afterwards: the remote just believes it once found three lights.

- It only answers BILRESA remotes that are already paired to this ZHA, and the remote must be online: click first. Once it has chosen the light, the remote
  rejoins the network and sends the group from there. If it was offline that message is lost and the channel does not stick ("offline").
- Channel 1 is answered at once. For channels 2 and 3 it waits, or it would bind the previous channel again: it stays silent while the remote is far away,
  and for 5.5 seconds if the remote is already close. A remote scans every 2 seconds.
- If the remote gets the answer but does not choose the light, the light introduces itself differently at the next scan (PERSONAS).
- Needs a Silicon Labs coordinator with EmberZNet 8.2.2. With 7.4.4 the messages the remote sends directly to the coordinator never reach the computer
  (https://github.com/Koenkk/zigbee-herdsman/issues/1968). It changes two radio filters while it runs, and puts them back.
- It ignores factory resets and network changes, and never logs the network key, not even encrypted.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging
import random
import re
import time
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN, EVENT_UNLOCK, FIRST_GROUP, GROUPS_CLUSTER, IDENTIFY, is_wheel
from .remote import Frame

_LOGGER = logging.getLogger(__name__)

TOUCHLINK = 0x1000
TOUCHLINK_PROFILE = 0xC05E
# How to listen: the coordinator's Touchlink module on, pass-through of direct messages, and one radio filter.
# Never add 2 (target) to the policy. The coordinator would then answer by itself and, since that module still counts as "factory new", it could let itself be
# moved to another network.
POLICY = 8  # EzspPolicyId.ZLL_POLICY
PASSTHROUGH = 1  # EzspValueId.VALUE_MAC_PASSTHROUGH_FLAGS
FILTER = 9  # EzspValueId.VALUE_MAC_FILTER_LIST
# EmberZNet 8.2.2 holds a single filter. So we listen for scans, which are sent to everyone, and right after answering, for a few seconds, for the messages
# sent to us.
TO_ALL = 0x000A
TO_US = 0x002A
NOTHING = 0x0001
DIRECT_WINDOW = 5  # seconds spent on the messages sent to us after each answer, then back to the scans
REJOIN = 12  # seconds the remote has to rejoin the network and send the group after choosing us (measured: 2 to 3)
REQUESTS = {
    0: "scan", 2: "device information", 6: "identify", 7: "factory reset", 16: "network start", 18: "join (router)", 20: "join (end device)",
    22: "network update",
}  # fmt: skip
CARRY_KEYS = (16, 18, 20)
CLOSE = -60  # dBm: weaker than this, the remote is far away
CHOOSING = 5.5  # seconds to choose the channel while staying close, from the first scan of a round
ROUND = 12  # no scans for longer than this: the next one starts a new round
# How the light introduces itself: as a Zigbee 3.0 light, the Light Link way the remote itself uses when it scans, and finally with a free address instead of
# the coordinator's 0. Each is: Touchlink information, profile, device, with a free address.
PERSONAS = ((0x80, 0x0104, 0x0101, False), (0x00, 0xC05E, 0x0100, False), (0x00, 0xC05E, 0x0100, True))
ORDINAL = {1: "first", 2: "second", 3: "third"}
LINK_CHANNELS = (11, 15, 20, 25)


def u16(number: int) -> bytes:
    """Two bytes, the way Zigbee sends them."""
    return int(number).to_bytes(2, "little")


def read_radio(frame: bytes) -> tuple[bytes, bytes] | None:
    """The sender and the content of a Touchlink message, from what the radio has heard; None if it is something else."""
    if len(frame) < 5:
        return None
    control = int.from_bytes(frame[:2], "little") & ~0x20
    if control == 0xCC01:  # to one address
        start = 13
    elif control == 0xC801:  # to everyone
        start = 7
    else:
        return None
    # network of the sender, sender, the two bytes of an empty network header, delivery, cluster, profile
    sender, rest = frame[start + 2 : start + 10], frame[start + 10 :]
    if len(rest) < 7 or rest[:2] != b"\x0b\x00" or rest[2] & ~0x2C != 0x03 or rest[2] & 0x0C not in (0x00, 0x08):
        return None
    if rest[3:7] != u16(TOUCHLINK) + u16(TOUCHLINK_PROFILE):
        return None
    return sender, rest[7:]


class Everything(bytes):
    """A field that takes all that is left of a message from the coordinator."""

    @classmethod
    def deserialize(cls, data: bytes) -> tuple[Everything, bytes]:
        """The way bellows reads its fields."""
        return cls(data), b""


class Unlock:
    """The coordinator playing a bulb."""

    def __init__(self, hass: HomeAssistant, app, name: Callable[[Any], str]) -> None:
        """`app` is the radio of ZHA, `name` gives the name of a remote."""
        self.hass = hass
        self.app = app
        self.name = name
        self.is_open = False
        self.timers: dict[str, asyncio.TimerHandle] = {}
        self.tasks: set[asyncio.Task] = set()
        self.radio = asyncio.Lock()  # one change to the radio at a time, in order

    # --- For people

    def say(self, state: str, **detail: Any) -> None:
        """What has happened, and what to do now."""
        message = self.explain(state, detail)
        _LOGGER.log(logging.WARNING if state in ("error", "warning") else logging.INFO, "BILRESA unlock: %s", message)
        self.hass.bus.async_fire(EVENT_UNLOCK, {"state": state, "message": message, **detail})
        shown = f"{self.warning}\n\n{message}" if self.warning and state != "warning" else message
        if state == "warning":
            self.warning = message
        persistent_notification.async_create(self.hass, shown[0].upper() + shown[1:], "BILRESA unlock", f"{DOMAIN}_unlock")

    def explain(self, state: str, x: dict[str, Any]) -> str:
        """The words."""
        if state == "open":
            return (
                f"listening for {x['minutes']} minutes. Click the wheel once: this message has to change. Only then hold the remote against the Zigbee"
                " coordinator and press the small button in the battery compartment 4 times quickly (never just once: that leaves Zigbee)."
            )
        if state == "online":
            return (
                f"{x['name']} is online. Now hold it against the Zigbee coordinator and press the small button in the battery compartment 4 times quickly"
                " (never just once: that leaves Zigbee). The first LED blinks."
            )
        if state == "found":
            if x["far"]:
                return f"{x['name']} is too far away ({x['rssi']} dBm). Hold it against the Zigbee coordinator."
            return f"{x['name']} found ({x['rssi']} dBm). Hold it still until the LED stops blinking."
        if state == "channel":
            if x["channel"] == 3:
                return f"{x['name']}: channel 3 unlocked. All done: the button on the front now switches channel."
            return (
                f"{x['name']}: channel {x['channel']} unlocked. For channel {x['channel'] + 1}, press the small button 4 times again, then the front button"
                f" {'once' if x['channel'] == 1 else 'twice'} within 5 seconds, so that the {ORDINAL[x['channel'] + 1]} LED blinks. Hold it against the"
                " coordinator until it stops."
            )
        if state == "offline":
            return (
                f"{x['name']} chose the light but did not come back to the network, so the channel will not stick. Take the batteries out for 10 seconds, put"
                " them back, click the wheel until this message changes and press the small button 4 times again."
            )
        if state == "closed":
            if x["channels"]:
                return f"finished. Unlocked: {', '.join(map(str, x['channels']))}."
            if x["seen"]:
                return (
                    "finished, no channel unlocked. The remote was heard but did not complete the binding: check that a click arrives, then try again holding"
                    " it against the coordinator."
                )
            return "finished. No remote was heard: press the small button 4 times while holding the remote against the coordinator."
        return x["text"]

    # --- The coordinator

    @property
    def ezsp(self):
        """The driver of the Silicon Labs coordinator."""
        return self.app._ezsp  # noqa: SLF001 - there is no public way

    async def filter(self, value: int) -> int:
        """Which messages from outside the network we want to hear."""
        from bellows.types import EzspValueId  # noqa: PLC0415

        return int((await self.ezsp.setValue(valueId=EzspValueId(FILTER), value=u16(value)))[0])

    async def listen(self, on: bool) -> list[int]:
        """Listening on or off; the error codes, none if all went well."""
        from bellows.types import EzspDecisionId, EzspPolicyId, EzspValueId  # noqa: PLC0415

        async with self.radio:
            codes = [
                await self.filter(TO_ALL if on else NOTHING),
                int((await self.ezsp.setPolicy(policyId=EzspPolicyId(POLICY), decisionId=EzspDecisionId(1 if on else 0)))[0]),
                int((await self.ezsp.setValue(valueId=EzspValueId(PASSTHROUGH), value=bytes([0xD9 if on else 0])))[0]),
            ]
        return [code for code in codes if code]

    def hook(self) -> None:
        """Hear what ZHA throws away."""
        self.last_raw: tuple[bytes, float] = (b"", 0)
        self.callback = self.ezsp.add_callback(self.on_frame)
        # Did the remote acknowledge the answer? In 8.2.2 the status is at the beginning, and the library looks for it at the end: we read it ourselves.
        self.commands = self.ezsp._protocol.COMMANDS_BY_ID  # noqa: SLF001 - of this connection only
        self.delivery_format = self.commands[0x98]
        self.commands[0x98] = (*self.delivery_format[:2], {"raw": Everything})

    def unhook(self) -> None:
        """As before."""
        self.commands[0x98] = self.delivery_format
        ezsp = self.app._ezsp  # noqa: SLF001
        if ezsp is not None and self.callback in ezsp._callbacks:  # noqa: SLF001
            ezsp.remove_callback(self.callback)

    async def open(self, minutes: int) -> None:
        """Start listening, or go on for longer."""
        if not self.is_open:
            if getattr(self.app, "_ezsp", None) is None:
                raise HomeAssistantError("This only works with a Silicon Labs coordinator")
            self.is_open = True
            self.warning = ""
            self.answers: dict[bytes, bytes] = {}  # response id of each scan
            self.groups: list[int] = []
            self.channels: list[int] = []
            self.online: set[Any] = set()
            self.seen: dict[str, int] = {}
            self.round: dict[str, Any] | None = None
            self.to_us = False
            self.persona = 0
            self.chosen = False  # the remote chose the current persona
            self.delivered = False
            self.rssi = -128
            self.hook()
            try:
                _, _, self.network = await self.ezsp.getNetworkParameters()
                errors: list[Any] = await self.listen(True)
            except Exception as error:  # noqa: BLE001 - whatever it is, it is told
                errors = [repr(error)]
            if not self.is_open:  # closed in the meantime
                await self.quiet()
                return
            if errors:
                self.is_open = False
                self.unhook()
                await self.quiet()
                text = f"the coordinator refused to listen for remotes ({', '.join(map(str, errors))}): it needs EmberZNet 8.2.2"
                self.say("error", text=text)
                raise HomeAssistantError(text[0].upper() + text[1:])
            self.warn()
        self.later("end", minutes * 60, lambda: self.run(self.close()))
        self.say("open", minutes=minutes, radio_channel=int(self.network.radioChannel))

    def warn(self) -> None:
        """What we already know may not work here."""
        texts = []
        version = re.match(r"(\d+)\.(\d+)\.(\d+)", self.app.state.node_info.version or "")
        if version and tuple(map(int, version.groups()))[:2] < (8, 2):
            texts.append(f"EmberZNet {version[0]} is known not to work: the remote will be found but never bound. Update the coordinator to 8.2.2.")
        if (channel := int(self.network.radioChannel)) not in LINK_CHANNELS:
            texts.append(f"your network is on radio channel {channel}: a ZHA user could only bind the remote on 11, 15, 20 or 25.")
        if texts:
            self.say("warning", text=" ".join(texts))

    async def quiet(self) -> list[Any]:
        """Listening off."""
        try:
            async with asyncio.timeout(10):
                return await self.listen(False)
        except Exception as error:  # noqa: BLE001 - the coordinator may be gone
            return [repr(error)]

    async def close(self) -> None:
        """Everything back as it was."""
        if not self.is_open:
            return
        self.abandon()
        if errors := await self.quiet():
            self.say("error", text=f"the coordinator is still listening for remotes ({', '.join(map(str, errors))}): reload ZHA")
        self.say("closed", channels=sorted(self.channels), seen=self.seen)

    def abandon(self) -> None:
        """Stop without a word to the coordinator: it has gone, and it starts again from its normal settings."""
        if self.is_open:
            self.is_open = False
            self.unhook()
        for timer in self.timers.values():
            timer.cancel()
        self.timers.clear()

    # --- Time

    def later(self, name: str, seconds: float, what: Callable[[], None]) -> None:
        """Once, in a while; again from the start if it was already waiting."""
        self.forget(name)
        self.timers[name] = self.hass.loop.call_later(seconds, what)

    def forget(self, name: str) -> None:
        """Not any more."""
        if (timer := self.timers.pop(name, None)) is not None:
            timer.cancel()

    def run(self, what) -> None:
        """In the background."""
        task = self.hass.async_create_background_task(what, "BILRESA unlock")
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    @staticmethod
    def now() -> float:
        """Seconds."""
        return time.monotonic()

    # --- From the radio

    def on_frame(self, frame: str, args: list[Any]) -> None:
        """Something the coordinator says."""
        if frame == "rawTransmitCompleteHandler":
            # 0 = received, 64 = no acknowledgement after four attempts
            raw = bytes(args[0])
            code = int.from_bytes(raw[:4], "little") if len(raw) >= 4 else raw[0] if raw else 0
            self.delivered = code == 0
            _LOGGER.debug("Delivery: %s", code or "received")
        elif frame in ("macFilterMatchMessageHandler", "macPassthroughMessageHandler"):
            message, signal = bytes(args[-1]), args[-2]
            now = self.now()
            if message == self.last_raw[0] and now - self.last_raw[1] < 1:
                return  # the same frame through both ways
            self.last_raw = (message, now)
            self.rssi = int(getattr(signal, "last_hop_rssi", signal))
            if (read := read_radio(message)) is not None:
                self.touchlink(*read)

    def device(self, address: bytes):
        """The remote, if it is one of ours."""
        for device in self.app.devices.values():
            if device.ieee.serialize() == address:
                return device if is_wheel(getattr(device, "model", None)) else None
        return None

    def touchlink(self, sender: bytes, data: bytes) -> None:
        """A Touchlink message: from outside the network, whoever sent it."""
        try:
            frame = Frame(data)
        except ValueError:
            return
        if not frame.specific or frame.answer:  # somebody else's answer
            return
        device, command, body = self.device(sender), frame.command, frame.body
        request = REQUESTS.get(command, f"command {command}")
        self.seen[request] = self.seen.get(request, 0) + 1
        _LOGGER.debug(
            "Touchlink from %s: %s, %s dBm, %s", self.name(device) if device else "another device", request, self.rssi,
            "(not logged)" if command in CARRY_KEYS else body.hex(),
        )  # fmt: skip
        if device is None or len(body) < 4:
            return
        if self.to_us:
            self.expect_direct()  # it is still talking to us: keep listening
        if command == 6:
            # It chose us. Now it rejoins the network and sends the group of the channel; if it does not, it was offline.
            self.chosen = True
            self.round = None  # the next scan is for the next channel
            self.later("offline", REJOIN, lambda: self.say("offline", name=self.name(device)))
        transaction = body[:4]  # id of this scan, to be repeated in the answers
        info, profile, kind, free = PERSONAS[self.persona]
        light = bytes([1]) + u16(profile) + u16(kind) + bytes([2])  # endpoint 1, dimmable light, version 2
        head = bytes([0x19, frame.sequence])
        if command == 0:
            if self.too_early():
                return
            if transaction not in self.answers:
                self.answers[transaction] = random.randint(1, 0xFFFFFFFF).to_bytes(4, "little")
                self.say("found", name=self.name(device), rssi=self.rssi, far=self.rssi < CLOSE)
            network = self.network
            self.delivered = False
            self.run(
                self.answer(
                    sender,
                    head + b"\x01" + transaction
                    # signal correction (20, the maximum); router, always listening; already on a network; standard Touchlink key (index 4)
                    + bytes([0x14, 0x05, info, 0x10, 0x00]) + self.answers[transaction] + network.extendedPanId.serialize()
                    # network address: 0, the coordinator; one device, no group requested; the light, with no groups of its own
                    + bytes([network.nwkUpdateId, network.radioChannel]) + u16(network.panId) + u16(self.free_address() if free else 0)
                    + bytes([1, 0]) + light + b"\x00",
                    then=self.expect_direct,
                )
            )  # fmt: skip
        elif command == 2:
            ours = self.app.state.node_info.ieee.serialize()
            self.run(self.answer(sender, head + b"\x03" + transaction + bytes([1, 0, 1]) + ours + light + b"\x00\x00"))
        elif command == 18:
            self.run(self.answer(sender, head + b"\x13" + transaction + b"\x00"))  # "joined": we are already on the same network, nothing changes

    async def answer(self, to: bytes, content: bytes, then: Callable[[], None] | None = None) -> None:
        """Straight to the remote, outside the network."""
        # to one address, with acknowledgement; the coordinator writes the sequence number; network 0xffff; then as in read_radio
        ours = self.app.state.node_info.ieee.serialize()
        frame = b"\x21\xcc\x00\xff\xff" + to + u16(self.network.panId) + ours + b"\x0b\x00\x03" + u16(TOUCHLINK) + u16(TOUCHLINK_PROFILE) + content
        try:
            async with self.radio:
                (status,) = await self.ezsp.sendRawMessageExtended(message=frame, priority=1, useCca=True)
            if int(status) != 0:
                _LOGGER.warning("BILRESA unlock: the coordinator did not send the answer (%r)", status)
        except Exception as error:  # noqa: BLE001 - the remote asks again in 2 seconds
            _LOGGER.warning("BILRESA unlock: the coordinator did not send the answer (%r)", error)
        if then is not None:
            then()

    async def tune(self, to_us: bool) -> None:
        """Move the only filter. In order, and never after the end."""
        async with self.radio:
            if not self.is_open:
                return
            try:
                if status := await self.filter(TO_US if to_us else TO_ALL):
                    self.say("error", text=f"the coordinator refused the radio filter (code {status})")
            except Exception as error:  # noqa: BLE001
                self.say("error", text=f"the coordinator refused the radio filter ({error!r})")

    def expect_direct(self) -> None:
        """Once answered, the remote talks directly to us. Then we go back to the scans; if the answer got through but the remote did not choose us, the light
        changes persona for the next one."""
        if not self.is_open:
            return
        if not self.to_us:
            self.to_us = True
            self.run(self.tune(True))

        def back() -> None:
            self.to_us = False
            self.run(self.tune(False))
            if not self.chosen and (self.delivered or self.rssi >= CLOSE):
                self.persona = (self.persona + 1) % len(PERSONAS)
                _LOGGER.debug("Next time as persona %s", self.persona + 1)

        self.later("back", DIRECT_WINDOW, back)

    def too_early(self) -> bool:
        """A round = the scans that follow 4 presses. Channel 1 is always answered. For the others there is no answer from far away, where one can choose the
        channel calmly, and an answer as soon as the remote gets close. If it was close from the start, the first scans are skipped; if that round then ended
        without an answer, the remote gave up too early and the next round is answered at once."""
        now, close, before = self.now(), self.rssi >= CLOSE, self.round
        if before is None or now - before["last"] > ROUND:
            gave_up = before is not None and before["close"] and not before["answered"] and now - before["last"] < 120
            self.round = {"start": now, "at_once": not self.channels or gave_up, "far": False, "close": False, "answered": False}
        this = self.round
        this["last"] = now
        if self.channels and not close:
            this["far"] = True
            return True
        this["close"] = True
        if not this["at_once"] and not this["far"] and now - this["start"] < CHOOSING:
            return True
        this["answered"] = True
        return False

    def free_address(self) -> int:
        """An address nobody uses on our network."""
        used = {int(device.nwk) for device in self.app.devices.values()}
        return next(address for address in range(0x2B1B, 0xFFF0) if address not in used)

    # --- From the network

    def heard(self, device) -> None:
        """A click or a turn: the remote is online."""
        if self.is_open and device.ieee not in self.online:
            self.online.add(device.ieee)
            if not self.channels:
                self.say("online", name=self.name(device))

    def asked(self, device, packet, frame: Frame) -> bool:
        """The remote talks to the light. A bulb answers, ZHA would not always; True if we have."""
        if not self.is_open or not frame.specific or frame.answer or frame.maker is not None or packet.cluster_id not in (IDENTIFY, GROUPS_CLUSTER):
            return False
        command, body, reply = frame.command, frame.body, None
        if packet.cluster_id == GROUPS_CLUSTER:
            group = int.from_bytes(body[:2], "little") if len(body) >= 2 else 0
            if command in (0, 5):
                if group not in self.groups:
                    self.groups.append(group)
                if command == 0:
                    reply = b"\x00\x00" + u16(group)
                if 1 <= (channel := group - FIRST_GROUP + 1) <= 3:
                    self.forget("offline")
                    if channel not in self.channels:
                        self.channels.append(channel)
                    self.online.discard(device.ieee)
                    self.say("channel", name=self.name(device), channel=channel)
            elif command == 1:
                reply = b"\x01" + (b"\x00" if group in self.groups else b"\x8b") + u16(group) + b"\x00"
            elif command == 2:
                wanted = [int.from_bytes(body[i : i + 2], "little") for i in range(1, len(body) - 1, 2)]
                found = [g for g in self.groups if not wanted or g in wanted]
                reply = bytes([2, 16, len(found)]) + b"".join(map(u16, found))
            elif command == 3:
                reply = b"\x03" + (b"\x00" if group in self.groups else b"\x8b") + u16(group)
                self.groups = [g for g in self.groups if g != group]
            elif command == 4:
                self.groups = []
        if reply is not None:
            self.run(self.send(packet, bytes([0x19, frame.sequence]) + reply))
        elif not frame.no_reply:
            self.run(self.send(packet, bytes([0x18, frame.sequence, 0x0B, command, 0])))  # "done"
        return True

    async def send(self, asked, content: bytes) -> None:
        """Answer inside the network."""
        from zigpy import types as t  # noqa: PLC0415

        packet = t.ZigbeePacket(
            src=t.AddrModeAddress(addr_mode=t.AddrMode.NWK, address=self.app.state.node_info.nwk), src_ep=asked.dst_ep, dst=asked.src, dst_ep=asked.src_ep,
            tsn=self.app.get_sequence(), profile_id=asked.profile_id, cluster_id=asked.cluster_id, data=t.SerializableBytes(content),
            tx_options=t.TransmitOptions.ACK, radius=30,
        )  # fmt: skip
        try:
            await self.app.send_packet(packet)
        except Exception as error:  # noqa: BLE001
            _LOGGER.warning("BILRESA unlock: the remote did not get an answer (%r)", error)
