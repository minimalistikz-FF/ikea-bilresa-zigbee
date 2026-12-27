"""Runs the integration for ZHA in a real, throwaway Home Assistant, with the real ZHA, on a fake coordinator with fake remotes (stick.py). No network.

    docker run --rm --init --network none -v "$PWD:/w:ro" --entrypoint python3 ghcr.io/home-assistant/home-assistant:stable /w/test/zha/run.py

The parts run side by side, each in its own Home Assistant. To run only some of them, add their names.
"""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import faulthandler
import logging
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
import traceback

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))
PARTS = ["messages", "spin", "late", "unlock", "choose", "personas", "offline", "strangers", "refused", "old", "reload"]
OPTIONS = {"late": {"ours": False}, "old": {"version": (7, 4, 4), "channel": 21, "most": 15}}
LIMIT = 170  # seconds for each part

CONFIGURATION = """
homeassistant: {name: Test, unit_system: metric, time_zone: UTC, latitude: 0, longitude: 0, elevation: 0}
logger: {default: warning, logs: {custom_components.bilresa_zha: debug, homeassistant.components.zha: warning}}
"""


class Test:
    def __init__(self, hass, stick):
        self.hass, self.stick = hass, stick
        self.results = []
        self.events, self.unlocks, self.zha_events = [], [], []
        from homeassistant.core import callback

        for name, heard in (("bilresa_zha_event", self.events), ("bilresa_zha_unlock", self.unlocks), ("zha_event", self.zha_events)):
            hass.bus.async_listen(name, callback(lambda event, heard=heard: heard.append(dict(event.data))))

    def check(self, what, good, detail=None):
        self.results.append(bool(good))
        print(("ok    " if good else "FAIL  ") + what + ("" if good or detail is None else f"  {detail}"), flush=True)

    def call(self, function, *x, **k):
        """Something the remote does, in its own thread."""
        self.stick.loop.call_soon_threadsafe(lambda: function(*x, **k))

    def said(self):
        heard, self.events[:] = list(self.events), []
        return [{key: value for key, value in event.items() if not key.startswith("device")} for event in heard]

    def states(self, name):
        return [event for event in self.unlocks if event["state"] == name]

    async def pair(self, number=1, model="09BA"):
        from house import pair

        found = await pair(self.hass, self.stick, number, model)
        await asyncio.sleep(1)  # ZHA is still asking about the battery
        return found

    async def open(self, minutes=20):
        await self.hass.services.async_call("bilresa_zha", "unlock", {"minutes": minutes}, blocking=True)

    @property
    def ours(self):
        return self.hass.config_entries.async_entries("bilresa_zha")[0].runtime_data

    def at_rest(self):
        """Is the radio as it was before the unlock?"""
        return (self.stick.filter, self.stick.policy, self.stick.passthrough) == (1, 0, 0)

    # --- the parts

    async def messages(self):
        from stick import GROUP

        remote, device = await self.pair()
        remote.sequence = 240  # so that during the test the numbers start again after 255
        check, call = self.check, self.call
        check("Home Assistant starts: there is room for the messages, with one start only", self.stick.starts == 2 and self.stick.settings[0x35] == 30, (self.stick.starts, self.stick.settings))
        check("the groups of the three channels are listened to", {21658, 21659, 21660} <= set(self.stick.groups.values()), self.stick.groups)
        for channel in (1, 2, 3):
            call(remote.click, True, GROUP[channel])
            await asyncio.sleep(0.2)
            heard = self.said()
            check(f"channel {channel}: the very first click arrives", heard == [{"action": "on", "action_group": GROUP[channel], "channel": channel}], heard)
            call(remote.wheel, 141, GROUP[channel])
            await asyncio.sleep(0.2)
            heard = self.said()
            check(f"channel {channel}: the wheel", heard == [{"action": "brightness_move_to_level", "action_level": 141, "action_group": GROUP[channel], "channel": channel}], heard)
        call(remote.click, False, GROUP[1])
        await asyncio.sleep(0.2)
        check("the other click", [event["action"] for event in self.said()] == ["off"])
        call(remote.clicks, 2)
        await asyncio.sleep(0.2)
        call(remote.clicks, 3)
        await asyncio.sleep(0.2)
        heard = self.said()
        check("two and three clicks, without a channel", heard == [{"action": "on_double"}, {"action": "off_double"}], heard)
        call(remote.click, True, GROUP[2])
        await asyncio.sleep(0.2)
        check("the device is the one in Home Assistant", self.events[0]["device_id"] == device and self.events[0]["device_ieee"] == remote.address, self.events)
        check("ZHA still gets everything", {event["command"] for event in self.zha_events} >= {"on", "off"}, self.zha_events)
        self.said()
        levels = lambda: [event.get("action_level", event["action"]) for event in self.said()]  # noqa: E731
        for level, late in ((45, 0), (None, 0), (101, 0), (157, 0), (227, 0), (255, 0), (17, 4), (255, 0), (255, 0)):
            if level is None:
                call(remote.held)
            else:
                call(remote.wheel, level, GROUP[1], late=late)
        await asyncio.sleep(0.3)
        heard = levels()
        check("weak signal, an old level arrives after a newer one: left out", heard == [45, 101, 157, 227, 255, 255, 255], heard)
        call(remote.held)
        call(remote.held)
        call(remote.click, True, GROUP[2])
        call(remote.wheel, 88, GROUP[1], late=1)
        call(remote.click, False, GROUP[2], late=2)
        await asyncio.sleep(0.3)
        heard = levels()
        check("older than a click: left out too, but an old click passes", heard == ["on", "off"], heard)
        await asyncio.sleep(5.1)
        call(setattr, remote, "sequence", (remote.sequence - 10) % 256)
        call(remote.wheel, 200, GROUP[1])
        await asyncio.sleep(0.3)
        heard = levels()
        check("new batteries, the numbers start again: it passes", heard == [200], heard)
        other, _ = await self.pair(2, "PLUG")
        call(other.click, True, GROUP[1])
        await asyncio.sleep(0.2)
        check("another device in the same group: nothing", not self.events, self.events)
        call(remote.command, 6, 1, b"", GROUP[1], 0x09)
        call(remote.command, 8, 4, b"", GROUP[1])
        call(self.stick.network, remote, 6, b"\x01", GROUP[1])
        await asyncio.sleep(0.3)
        check("answers, empty and broken messages: nothing", not self.events, self.events)
        entry = self.hass.config_entries.async_entries("bilresa_zha")[0]
        app = self.ours.app
        await self.hass.config_entries.async_unload(entry.entry_id)
        self.zha_events.clear()
        call(remote.click, True, GROUP[1])
        await asyncio.sleep(0.2)
        check("integration removed: ZHA as it was", not self.events and "packet_received" not in vars(app) and "on" in [event["command"] for event in self.zha_events], (self.events, "packet_received" in vars(app), self.zha_events))

    async def spin(self):
        from stick import GROUP

        remote, _ = await self.pair()
        self.said()
        for i in range(28):
            self.call(remote.wheel, 1 + i * 9, GROUP[1])
            await asyncio.sleep(0.28)
        await asyncio.sleep(0.5)
        check = self.check
        heard = self.said()
        check("eight seconds of turning without a stop: nothing is lost", len(heard) == 28 and not self.stick.dropped, (len(heard), self.stick.dropped))
        # counter-check: the fake coordinator with its normal settings does freeze
        await asyncio.sleep(11)
        self.stick.settings[0x35] = 9
        for i in range(12):
            self.call(remote.wheel, 1 + i, GROUP[1])
            await asyncio.sleep(0.1)
        check("counter-check: with the normal table it would freeze after nine", len(self.said()) == 9 and self.stick.dropped == 3, self.stick.dropped)

    async def late(self):
        """The integration is added while ZHA is running."""
        from house import loaded
        from stick import GROUP

        await loaded(self.hass)
        starts = self.stick.starts
        self.check("without the integration: normal table", self.stick.settings[0x35] == 9, self.stick.settings)
        remote, _ = await self.pair()
        flow = await self.hass.config_entries.flow.async_init("bilresa_zha", context={"source": "user"})
        self.check("adding it asks for a confirmation", flow["type"] == "form", flow)
        flow = await self.hass.config_entries.flow.async_configure(flow["flow_id"], {})
        self.check("and that is all", flow["type"] == "create_entry", flow)
        for _ in range(200):
            if self.stick.settings[0x35] == 30 and 21660 in self.stick.groups.values():
                break
            await asyncio.sleep(0.1)
        await loaded(self.hass)
        self.check("ZHA restarts by itself and makes room", self.stick.settings[0x35] == 30 and self.stick.starts == starts + 1, (starts, self.stick.starts, self.stick.settings))
        await asyncio.sleep(3)
        self.call(remote.click, True, GROUP[3])
        await asyncio.sleep(0.3)
        heard = self.said()
        self.check("and the remote works", heard == [{"action": "on", "action_group": 21660, "channel": 3}], heard)
        self.check("it restarts only once", self.stick.starts == starts + 1, self.stick.starts)
        flow = await self.hass.config_entries.flow.async_init("bilresa_zha", context={"source": "user"})
        self.check("one is enough", flow["type"] == "abort", flow)

    async def unlock(self):
        """The whole thing, with the times of the real remote."""
        from stick import GROUP, NETWORK, OURS

        remote, _ = await self.pair()
        check, stick = self.check, self.stick
        stick.outside(remote.frame(b"\x11\x07\x00\x01\0\0\0\x02\x12", False))
        check("asleep: the radio is not touched", not stick.history and self.at_rest(), stick.history)
        await self.open()
        check("open: filter on the scans, Touchlink module on, pass-through open", (stick.filter, stick.policy, stick.passthrough) == (0x0A, 1, 0xD9), stick.history)
        check("and says what to do", "4 times" in self.unlocks[-1]["message"] and "never just once" in self.unlocks[-1]["message"], self.unlocks)
        self.call(remote.click, True, GROUP[1])
        await asyncio.sleep(0.2)
        check("a click: it says the remote is online", self.states("online"), self.unlocks)
        channel = await stick.do(remote.small_button())
        check("channel 1", channel == 1 and [e["channel"] for e in self.states("channel")] == [1], (channel, self.unlocks))
        first = stick.sent[0]
        x = first[30:]
        head = b"\x21\xcc\x00\xff\xff" + remote.ieee + b"\x42\x42" + OURS + b"\x0b\x00\x03\x00\x10\x5e\xc0"
        check("the answer goes straight to the remote, with acknowledgement", first[:30] == head, first.hex())
        # byte by byte what the extension for Zigbee2MQTT sends, which has unlocked a real remote
        body = b"\x19\x07\x01" + remote.scan_id.to_bytes(4, "little") + b"\x14\x05\x80\x10\x00" + x[12:16] + NETWORK + b"\x03\x19\x42\x42\x00\x00\x01\x00\x01\x04\x01\x01\x01\x02\x00"
        check("a dimmable light, already on this network, at address 0", x == body, (x.hex(), body.hex()))
        check("device information: one light, our address", stick.sent[1][30:] == b"\x19\x08\x03" + remote.scan_id.to_bytes(4, "little") + b"\x01\x00\x01" + OURS + bytes.fromhex("0104010101020000"), stick.sent[1][30:].hex())
        order = [what for what, value in stick.history if what == "answer" or value == 0x2A]
        check("first the answer, then the filter moves to the messages sent to us", order[:2] == ["answer", "filter"], order)
        for front in (1, 2):
            channel = await stick.do(remote.small_button(front))
            check(f"channel {front + 1}: time to press the front button", channel == front + 1, (channel, self.unlocks[-3:]))
        check("no alarm", not self.states("offline") and not self.states("error") and not self.states("warning"), self.unlocks)
        check("all three, and the next step each time", [e["channel"] for e in self.states("channel")] == [1, 2, 3] and "All done" in self.states("channel")[2]["message"], self.unlocks)
        remote.heard.clear()
        self.call(remote.command, 4, 2, b"\x00")
        self.call(remote.command, 4, 1, b"\x9a\x54")
        self.call(remote.command, 4, 3, b"\x9a\x54")
        await asyncio.sleep(0.5)
        heard = [item for item in remote.heard if item[0] == 4]
        # "leave every group" comes before each new one, so the light only has the last
        check("a real light also says which groups it has", heard == [(4, 2, b"\x10\x01\x9c\x54"), (4, 1, b"\x8b\x9a\x54\x00"), (4, 3, b"\x8b\x9a\x54")], heard)
        await self.hass.services.async_call("bilresa_zha", "stop", blocking=True)
        check("closed: the radio is as before", self.at_rest() and self.unlocks[-1]["channels"] == [1, 2, 3], (stick.history[-3:], self.unlocks[-1]))
        check("never the target bit", {value for what, value in stick.history if what == "policy"} == {0, 1})
        for channel in (1, 2, 3):
            self.call(remote.click, True, GROUP[channel])
        await asyncio.sleep(0.3)
        check("and the channels work", [event["channel"] for event in self.said()][-3:] == [1, 2, 3])

    async def choose(self):
        """Channels 2 and 3: time to choose. The clock is ours: it moves forward by what the real remote does."""
        remote, _ = await self.pair()
        await self.open()
        from custom_components.bilresa_zha import unlock as module

        u, ahead = self.ours.unlocking, 0
        real = module.time.monotonic
        u.now = lambda: real() + ahead
        module.DIRECT_WINDOW = 0.3

        async def scan(after, rssi=-39):
            nonlocal ahead
            ahead += after
            before = len(self.stick.sent)
            remote.scan_id += 1
            remote.rssi = rssi
            self.call(remote.scan)
            await asyncio.sleep(0.9)
            return len(self.stick.sent) - before

        def bound():
            u.chosen, u.round = True, None

        check = self.check
        u.channels = [1, 2]
        check("4 presses while close: the first scan is not answered", await scan(20) == 0)
        check("front button after 2 seconds: still nothing", await scan(2) == 0)
        check("after 6 seconds it answers", await scan(4) == 1)
        check("if the remote insists, it keeps answering", await scan(2) == 1)
        bound()
        check("bound, 4 presses right after: time to choose again", (await scan(4), await scan(6)) == (0, 1))
        bound()
        check("it gave up after one scan: next time it answers at once", (await scan(5), await scan(30)) == (0, 1))
        check("after two and a half minutes it starts over", await scan(150) == 0)
        bound()
        check("from far away: silent all the time", (await scan(20, -80), await scan(6, -78), await scan(6, -70)) == (0, 0, 0))
        check("it gets close: answers at once", await scan(6, -35) == 1)
        bound()
        check("a whole round from far away, then close: time to choose again", (await scan(20, -80), await scan(30, -30), await scan(6, -30)) == (0, 0, 1))
        check("no scan lost because of the filter", self.stick.deaf == 0, self.stick.deaf)

    async def personas(self):
        """The remote gets the answer and then goes silent: the light introduces itself differently next time."""
        remote, _ = await self.pair()
        from custom_components.bilresa_zha import unlock as module

        module.DIRECT_WINDOW = 0.8
        await self.open()
        u, check = self.ours.unlocking, self.check

        async def scan(rssi=-39, both=False):
            remote.scan_id += 1
            remote.rssi = rssi
            self.call(remote.scan, both=both)
            await asyncio.sleep(1.6)
            x = self.stick.sent[-1][30:]
            return x[9], int.from_bytes(x[28:30], "little"), int.from_bytes(x[33:35], "little"), int.from_bytes(x[35:37], "little")

        seen = [await scan() for _ in range(4)]
        check("Zigbee 3.0, then Light Link, then a free address, then again", seen == [(128, 0, 0x0104, 0x0101), (0, 0, 0xC05E, 0x0100), (0, 0x2B1B, 0xC05E, 0x0100), (128, 0, 0x0104, 0x0101)], seen)
        far = [await scan(-95) for _ in range(3)]
        check("far away and not acknowledged: always the same", len(set(far)) == 1 and not u.delivered, far)
        check("and it says so", self.states("found")[-1]["far"] and "too far" in self.states("found")[-1]["message"], self.unlocks[-1])
        before = len(self.stick.sent)
        await scan(both=True)
        check("the same scan by both ways: one answer", len(self.stick.sent) == before + 1)
        remote.scan_id += 1
        self.call(remote.scan)
        await asyncio.sleep(0.3)
        self.call(remote.direct, 6, b"\x0a\x00")
        await asyncio.sleep(1.6)
        now = u.persona
        await scan()
        u.channels = []
        check("once the remote has chosen, it does not change any more", u.chosen and u.persona == now, (u.chosen, now, u.persona))

    async def offline(self):
        remote, _ = await self.pair()
        from custom_components.bilresa_zha import unlock as module

        module.REJOIN = 3
        await self.open()
        remote.online = False
        await self.stick.do(remote.small_button())
        await asyncio.sleep(4)
        self.check("it chose the light and never came back: says so, once", len(self.states("offline")) == 1 and "batteries" in self.states("offline")[0]["message"], self.unlocks)
        remote.online = True
        channel = await self.stick.do(remote.small_button())
        await asyncio.sleep(4)
        self.check("batteries out and in: it works, with no late alarm", channel == 1 and len(self.states("offline")) == 1, (channel, self.unlocks))
        remote.online = False
        await self.stick.do(remote.small_button(1))
        await self.hass.services.async_call("bilresa_zha", "stop", blocking=True)
        await asyncio.sleep(4)
        self.check("closed right after the choice: no late alarm", len(self.states("offline")) == 1 and self.unlocks[-1]["state"] == "closed" and self.at_rest(), self.unlocks[-2:])

    async def strangers(self):
        from stick import Remote

        remote, _ = await self.pair()
        plug, _ = await self.pair(2, "PLUG")
        await self.open()
        check, stick = self.check, self.stick
        self.call(Remote(stick, 9).scan)
        self.call(plug.scan)
        self.call(lambda: stick.outside(remote.frame(b"\x11\x07\x00\x01\0\0\0\x02\x12", False, profile=0x0104)))
        self.call(lambda: stick.outside(remote.frame(b"\x19\x07\x01\x01\0\0\0", False)))
        self.call(lambda: stick.outside(remote.frame(b"", False)))
        await asyncio.sleep(0.5)
        check("other remotes, other devices, odd messages: no answer", not stick.sent and stick.filter == 0x0A, stick.sent)
        self.call(remote.scan)
        await asyncio.sleep(0.3)
        key = bytes.fromhex("a1b2c3d4e5f60718293a4b5c6d7e8f90")
        with self.log() as lines:
            self.call(remote.direct, 7)
            self.call(remote.direct, 16, bytes(9) + key + bytes(20))
            await asyncio.sleep(0.3)
        check("factory reset and new network: ignored", len(stick.sent) == 1 and self.ours.unlocking.seen.get("factory reset") == 1 and self.ours.unlocking.seen.get("network start") == 1, self.ours.unlocking.seen)
        check("and the key is never logged", lines and not any("a1b2c3" in line for line in lines), lines)
        self.call(remote.direct, 18, bytes(40))
        await asyncio.sleep(0.3)
        check("join as a router: done, nothing changes", stick.sent[-1][30:] == b"\x19\x08\x13" + remote.scan_id.to_bytes(4, "little") + b"\x00", stick.sent[-1].hex())
        self.call(plug.command, 4, 0, b"\x9b\x54\x00")
        await asyncio.sleep(0.3)
        check("another device asks for a group: not our business", not self.states("channel"), self.unlocks)

    async def refused(self):
        from homeassistant.exceptions import HomeAssistantError, ServiceValidationError  # noqa: F401

        await self.pair()
        for what in ("filter", "policy"):
            self.stick.refuse = {what}
            try:
                await self.open()
                said = None
            except HomeAssistantError as error:
                said = str(error)
            self.stick.refuse = set()
            self.check(f"{what} refused: says so and stays off", said and "8.2.2" in said and self.at_rest() and not self.ours.unlocking.is_open and self.states("error"), (said, self.stick.history))
            self.unlocks.clear()
        await self.open()
        self.check("then it works", self.states("open") and self.stick.filter == 0x0A)
        count = len(self.stick.history)
        await self.open(5)
        self.check("started again: only the time changes", len(self.stick.history) == count and self.states("open")[-1]["minutes"] == 5)
        self.stick.refuse = {"policy"}
        await self.hass.services.async_call("bilresa_zha", "stop", blocking=True)
        self.check("if it cannot be put back it says so", "still listening" in self.states("error")[-1]["message"], self.unlocks)

    async def old(self):
        """EmberZNet 7.4.4, on a radio channel that is not one of Touchlink."""
        from stick import GROUP

        remote, _ = await self.pair()
        self.check("the table does not grow, but all of it can be used", (self.stick.settings[0x2B], self.stick.settings[0x35]) == (15, 15), self.stick.settings)
        self.call(remote.click, True, GROUP[2])
        await asyncio.sleep(0.2)
        self.check("the remote works anyway", [event["channel"] for event in self.said()] == [2])
        await self.open()
        said = self.states("warning")
        self.check("it warns about the firmware and about the radio channel", len(said) == 1 and "7.4.4" in said[0]["message"] and "channel 21" in said[0]["message"], self.unlocks)

    async def reload(self):
        from house import loaded
        from stick import GROUP

        remote, _ = await self.pair()
        await self.open()
        old = self.ours.app
        entry = self.hass.config_entries.async_entries("zha")[0]
        await self.hass.config_entries.async_reload(entry.entry_id)
        await loaded(self.hass)
        await asyncio.sleep(0.5)
        self.check("ZHA restarts in the middle of an unlock: a new radio, at rest", self.ours.app is not None and self.ours.app is not old and self.at_rest() and self.ours.unlocking is None, self.stick.history)
        self.check("with room for the messages", self.stick.settings[0x35] == 30, self.stick.settings)
        self.said()
        self.call(remote.click, True, GROUP[2])
        await asyncio.sleep(0.3)
        heard = self.said()
        self.check("the first click after the restart arrives, once", heard == [{"action": "on", "action_group": 21659, "channel": 2}], heard)
        await self.open()
        channel = await self.stick.do(remote.small_button())
        self.check("and the unlock works", channel == 1, self.unlocks)

    def log(self):
        """What the integration writes meanwhile."""
        from contextlib import contextmanager

        class Lines(logging.Handler):
            def __init__(self):
                super().__init__(logging.DEBUG)
                self.lines = []

            def emit(self, record):
                self.lines.append(record.getMessage())

        @contextmanager
        def during():
            handler, logger = Lines(), logging.getLogger("custom_components.bilresa_zha")
            logger.addHandler(handler)
            try:
                yield handler.lines
            finally:
                logger.removeHandler(handler)

        return during()


class Complaints(logging.Handler):
    """Errors of ours, or caused by us."""

    def __init__(self):
        super().__init__(logging.ERROR)
        self.heard = []

    def emit(self, record):
        trace = traceback.format_exception(*record.exc_info) if record.exc_info else [""]
        where = [line for line in trace if line.startswith("  File")][-1:]  # a broken message makes ZHA complain, with or without us
        if "bilresa" in record.name or "bilresa_zha" in "".join(where) or record.name.startswith("asyncio"):
            self.heard.append(f"{record.getMessage()} {''.join(trace)[-600:]}")


def one(part):
    faulthandler.dump_traceback_later(LIMIT - 15)  # if it hangs, where
    from homeassistant import bootstrap
    from homeassistant.__main__ import main
    from house import loaded, prepare

    bind = socket.socket.bind  # the parts share one network: any free port will do for the web page
    socket.socket.bind = lambda s, to: bind(s, (to[0], 0, *to[2:]) if isinstance(to, tuple) and to[1] == 8123 else to)
    config = pathlib.Path(tempfile.mkdtemp())
    (config / "configuration.yaml").write_text(CONFIGURATION, encoding="utf-8")
    stick = prepare(config, **OPTIONS.get(part, {}))
    setup = bootstrap.async_setup_hass

    async def with_test(*x, **k):
        hass = await setup(*x, **k)
        complaints = Complaints()
        logging.getLogger().addHandler(complaints)

        async def go():
            test = Test(hass, stick)
            try:
                await loaded(hass)
                if part != "late":
                    await loaded(hass, "bilresa_zha")
                await asyncio.wait_for(getattr(test, part)(), 140)
            except Exception as error:  # noqa: BLE001
                logging.getLogger(__name__).exception("test script")
                test.check("the script got to the end", False, repr(error))
            test.check("nothing to complain about", not complaints.heard, complaints.heard)
            begin = time.monotonic()
            await hass.async_stop()
            took = time.monotonic() - begin
            test.check("Home Assistant stops at once, and leaves the radio at rest", took < 20 and (test.at_rest() or stick.refuse), (took, stick.filter, stick.policy, stick.passthrough))
            if all(test.results):
                (config / "passed").write_text("yes")

        asyncio.get_running_loop().create_task(go())
        return hass

    bootstrap.async_setup_hass = with_test
    sys.argv = ["hass", "-c", str(config)]
    main()
    return (config / "passed").exists()


def run(part):
    try:
        done = subprocess.run([sys.executable, __file__, "--one", part], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=LIMIT)
        return done.returncode == 0, done.stdout.decode(errors="replace").splitlines()
    except subprocess.TimeoutExpired as late:
        return False, [*(late.stdout or b"").decode(errors="replace").splitlines(), f"stopped after {LIMIT} seconds"]


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--one":
        sys.stdout.flush()
        os._exit(0 if one(sys.argv[2]) else 1)
    parts = sys.argv[1:] or PARTS
    failed = 0
    with ThreadPoolExecutor(min(len(parts), 2 * (os.cpu_count() or 1))) as pool:
        for part, (passed, lines) in zip(parts, pool.map(run, parts)):
            print(f"--- {part}", *[line for line in lines if line.startswith(("ok ", "FAIL "))], sep="\n", flush=True)
            if not passed:
                failed += 1
                print(f"--- {part}: Home Assistant log", *lines[-60:], sep="\n", flush=True)
    print(f"\n{len(parts)} parts, {failed} failed")
    sys.exit(1 if failed else 0)
