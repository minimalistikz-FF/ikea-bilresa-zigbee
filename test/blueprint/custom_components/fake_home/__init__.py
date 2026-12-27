"""The scripts of the blueprint tests: they send the messages of the remote as the real one does and check what the house does."""
import asyncio
import json
import logging
import os
import pathlib
import time

from homeassistant.components import persistent_notification
import homeassistant.components.mqtt.trigger as mqtt_trigger
from homeassistant.components.mqtt.models import ReceiveMessage
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.exceptions import HomeAssistantError

GROUP = {1: 21658, 2: 21659, 3: 21660}
REMEMBERS = 10.5  # seconds: how long the coordinator keeps a group message in its table


HASS = []


def deliver(topic, payload):
    """A message from Zigbee2MQTT, or the event that says the same on ZHA."""
    if os.environ.get("ZHA") and not topic.endswith("bilresa_unlock"):
        said = {key: payload[key] for key in ("action", "action_group", "action_level") if key in payload}
        if "action_level" in said and said["action_level"] is None:
            said["action_level"] = 255  # only Zigbee2MQTT says null
        HASS[0].bus.async_fire("bilresa_zha_event", {"device_id": topic.removeprefix("zigbee2mqtt/"), **said})
        return
    for callback in list(mqtt_trigger.TEST_SUBSCRIBERS.get(topic, [])):
        callback(ReceiveMessage(topic, json.dumps(payload), 0, False, topic, time.time()))


class Remote:
    """Behaves like firmware 1.8.5: one level for all channels, steps of 14, at most a message every 0.28 s, every 1.02 s at the ends of the scale."""

    def __init__(self, name="Remote", level=127):
        self.topic = f"zigbee2mqtt/{name}"
        self.level = level
        self.on = False
        # the table of the coordinator, when a test wants it to get full
        self.room = None
        self.table = []
        self.lost = 0

    def send(self, **payload):
        if self.room and "action_group" in payload:
            now = time.monotonic()
            self.table = [moment for moment in self.table if now - moment < REMEMBERS]
            if len(self.table) >= self.room:
                self.lost += 1
                return
            self.table.append(now)
        deliver(self.topic, {"battery": 100, "linkquality": 160, **payload})

    def move(self, notches):
        self.level = max(1, min(255, self.level + 14 * notches))

    def wheel(self, channel=1, null=False):
        level = None if null and self.level == 255 else self.level
        self.send(action="brightness_move_to_level", action_group=GROUP[channel], action_level=level, action_transition_time=1)

    async def turn(self, notches, channel=1, each=1, pause=0.28, null=False):
        """`each` notches for every message."""
        left = abs(notches)
        while left:
            n = min(each, left)
            left -= n
            before = self.level
            self.move(n if notches > 0 else -n)
            self.wheel(channel, null)
            await asyncio.sleep(1.02 if self.level == before else pause)

    def click(self, channel=1):
        self.on = not self.on
        self.send(action="on" if self.on else "off", action_group=GROUP[channel])


class Complaints(logging.Handler):
    """What Home Assistant says when an automation, a script or a template goes wrong."""

    PARTS = ("components.automation", "components.input_text", "helpers.script", "helpers.template", "helpers.service")
    SOURCES = tuple(f"homeassistant.{part}" for part in PARTS)

    def __init__(self):
        super().__init__(logging.WARNING)
        self.heard = []

    def emit(self, record):
        if record.name.startswith(self.SOURCES):
            self.heard.append(record.getMessage())


class Test:
    def __init__(self, hass):
        self.hass = hass
        self.home = hass.data["fake_home"]
        self.remote = Remote()
        self.results = []

    def check(self, what, good, detail=None):
        self.results.append(bool(good))
        print(("ok    " if good else "FAIL  ") + what + ("" if good or detail is None else f"  {detail}"), flush=True)

    def state(self, entity):
        return self.hass.states.get(entity).state

    async def start(self, channel, remote=None):
        """The first message ever only tells the automation where the level is."""
        (remote or self.remote).wheel(channel)
        await asyncio.sleep(0.6)

    async def light_at(self, on, percent):
        light = self.home["light"]
        await asyncio.sleep(0.6)  # the late report of the last command
        light.put(on, percent)
        light.commands.clear()
        await asyncio.sleep(2.1)  # the next turn is a new gesture

    async def light(self):
        light, remote, light_at, check, sleep = self.home["light"], self.remote, self.light_at, self.check, asyncio.sleep

        await light_at(True, 50)
        await remote.turn(1)
        await sleep(0.2)
        check("first message ever: only remembers the level", not light.commands, light.commands)
        await remote.turn(1)
        await sleep(0.2)
        check("one notch right: one step up from where the light is", light.commands == [56], light.commands)
        await light_at(True, 50)
        await remote.turn(-5)
        check("five notches left, light that reports late: five even steps", light.commands == [44, 38, 32, 26, 20], light.commands)
        await light_at(True, 50)
        await remote.turn(6, each=3)
        check("fast turn, three notches in a message: none is lost", light.commands == [68, 86], light.commands)
        await light_at(True, 10)
        await remote.turn(-4)
        check("down to the minimum: one command, and never off", light.commands == [4, 3], light.commands)
        await light_at(True, 1)
        await remote.turn(-1)
        check("already below the minimum, wheel left: not brighter", not light.commands, light.commands)
        await light_at(True, 95)
        await remote.turn(3)
        check("up to the maximum: one command, not one for each message", light.commands == [100], light.commands)
        await light_at(False, 50)
        await remote.turn(-2)
        check("light off, wheel left: nothing", not light.commands, light.commands)
        await remote.turn(2)
        check("light off, wheel right: comes on from the bottom", light.commands == [6, 12], light.commands)
        # the light says half a second late that it is on, and how bright
        await light_at(False, 80)
        remote.click()
        await sleep(0.3)
        await remote.turn(2)
        await sleep(0.2)
        check("click on, then turn at once: starts from the brightness it came on with", light.commands == [80, 86, 92], light.commands)
        await light_at(True, 60)
        remote.click()
        await sleep(0.9)
        await remote.turn(1)
        await sleep(0.7)
        check("click off, then turn up: comes on from the bottom", light.commands == [0, 6], light.commands)
        check("no fades unless you ask for them", light.fades == {None}, light.fades)

    async def cover_at(self, position):
        cover = self.home["cover"]
        cover.put(position)
        cover.commands.clear()
        await asyncio.sleep(2.1)  # the next turn is a new gesture

    async def ends(self):
        light, remote, light_at, check, sleep = self.home["light"], self.remote, self.light_at, self.check, asyncio.sleep

        async def level_is(level, percent=30, null=False):
            """The remote is at this level, and the automation knows."""
            await sleep(1.4)
            remote.level = level
            for _ in range(2):  # the first one may be too far to be believed
                remote.wheel(null=null)
                await sleep(0.1)
            await light_at(True, percent)

        await self.start(1)
        await light_at(True, 30)
        await remote.turn(6, each=6)
        check("a hard flick, six notches in the first message: none is lost", light.commands == [66], light.commands)
        await level_is(255, null=True)
        await remote.turn(2, null=True)
        check("top of the remote's own scale, level sent as null: keeps going up", light.commands == [42, 72], light.commands)
        await level_is(1, 90)
        await remote.turn(-2)
        check("bottom of the remote's own scale: keeps going down", light.commands == [78, 48], light.commands)
        for level in (99, 183):
            await level_is(level)
            remote.level = 254
            await remote.turn(-1)
            check(f"new batteries, from level {level} to 240: no jump", not light.commands, light.commands)
            await remote.turn(-1)
            check("the notch after that works", light.commands == [24], light.commands)

    def counted(self):
        """The notches of each message since the last time, + to the right and - to the left, as the actions of "Own" have noted them."""
        notes = self.home["notes"]
        heard, notes[:] = [note.split() for note in notes], []
        return [int(notches) if way == "right" else -int(notches) for way, notches, _first in heard]

    async def freezes(self, room=9):
        """A coordinator as it comes has room for nine messages. It loses the next ones, and the first to pass brings all their notches."""
        remote = Remote("Own", 1)
        remote.room = room
        await self.start(1, remote)
        for notches in (17, -17, 12):
            await remote.turn(notches)
        await asyncio.sleep(0.3)
        heard = self.counted()
        self.check(f"room for {room}, messages lost in a long turn: no jump when they come back", remote.lost > 15 and max(map(abs, heard)) <= 3, (remote.lost, heard))
        self.check("and the notches after that work", len(heard) > 12, heard)

    async def fifteen(self):
        """EmberZNet 7.4.4 with the bigger table."""
        await self.freezes(15)

    async def roomy(self):
        """EmberZNet 8.2.2 with the bigger table: nothing is lost where the others freeze, and the blueprint has to notice."""
        remote, check, sleep = Remote("Own", 1), self.check, asyncio.sleep
        remote.room = 30
        await self.start(1, remote)
        await remote.turn(17)
        await sleep(1.5)
        await remote.turn(-10, each=10)
        heard = self.counted()
        check("a long turn, a pause and a flick back: all the notches count", heard == [1] * 17 + [-10], heard)
        await remote.turn(10, pause=0.85)
        await sleep(1.5)
        await remote.turn(-9, each=9)
        heard = self.counted()
        check("the same after a slow turn", heard == [1] * 10 + [-9], heard)
        await sleep(REMEMBERS)
        for notches in (10, -15, 15, -15):
            await remote.turn(notches)
        await sleep(0.3)
        heard = self.counted()
        check("this table gets full too: no jump when the messages come back", remote.lost > 3 and max(map(abs, heard)) <= 3, (remote.lost, heard))

    async def cover(self):
        cover, light, remote, cover_at = self.home["cover"], self.home["light"], self.remote, self.cover_at
        check, sleep = self.check, asyncio.sleep

        remote.level = 254  # more than sixteen notches down follow: from 127 the remote would hit the bottom of its scale
        await self.start(2)
        light.commands.clear()
        await cover_at(100)
        await remote.turn(-3, channel=2)
        await sleep(0.4)
        check("wheel on channel 2: one position, when the wheel stops", cover.commands == [88], cover.commands)
        check("and the light does not move", not light.commands, light.commands)
        await cover_at(100)
        await remote.turn(-10, channel=2, each=5)
        await sleep(1.2)
        await remote.turn(-2, channel=2)
        await sleep(0.5)
        check("more notches while it is still moving: added to the goal, not to where it is", cover.commands == [60, 52], cover.commands)
        cover.go(100)
        await sleep(2.5)
        await remote.turn(-1, channel=2)
        await sleep(0.5)
        check("something else has moved it meanwhile: the old goal no longer counts", 70 < cover.commands[-1] < 100, cover.commands)
        await self.light_at(True, 50)
        await cover_at(100)
        await remote.turn(-3, channel=2)
        await remote.turn(1)
        await sleep(0.4)
        check("another channel at once: nothing is lost", (cover.commands, light.commands) == ([88], [56]), (cover.commands, light.commands))
        await cover_at(50)
        remote.click(2)
        await sleep(1)
        moving = self.state("cover.blind")
        remote.click(2)
        await sleep(0.2)
        stopped = moving in ("opening", "closing") and cover.commands[-1] == "stop" and self.state("cover.blind") == "open"
        check("click: moves; click again: stops", stopped, (moving, cover.commands))
        remote.level = 127
        await self.start(1)
        await cover_at(96)
        await remote.turn(4, channel=2)
        await remote.turn(-3, channel=2)
        await sleep(0.4)
        check("past the end and back: the way back counts at once", cover.commands == [88], cover.commands)

    async def brushed(self):
        """Pressing the button, the finger brushes the wheel: one notch arrives 0.2 to 0.4 seconds after the click."""
        cover, light, remote, check, sleep = self.home["cover"], self.home["light"], self.remote, self.check, asyncio.sleep

        await self.start(2)
        await self.cover_at(100)
        remote.click(2)
        await sleep(0.27)
        await remote.turn(1, channel=2)
        await sleep(1.5)
        check("cover: click to close and a brushed notch: it keeps closing", cover.commands == [0], cover.commands)
        await self.cover_at(100)
        remote.click(2)
        await sleep(2.5)
        remote.click(2)
        await sleep(0.27)
        await remote.turn(1, channel=2)
        await sleep(1.5)
        check("cover: click to stop and a brushed notch: it stays where it is", cover.commands == [0, "stop"], cover.commands)
        await self.start(1)
        await self.light_at(True, 60)
        remote.click()
        await sleep(0.27)
        await remote.turn(1)
        await sleep(1.5)
        check("light: click off and a brushed notch: it stays off", light.commands == [0], light.commands)
        await remote.turn(1)
        await sleep(0.2)
        check("light: the next notch switches it on from the bottom", light.commands == [0, 6], light.commands)
        await self.light_at(True, 60)
        remote.send(action="on_double")
        await sleep(0.27)
        await remote.turn(1)
        await sleep(1)
        check("light: two clicks and a brushed notch: nothing", not light.commands, light.commands)
        await remote.turn(1)
        check("light: the next notch is a plain notch", light.commands == [66], light.commands)

    async def short(self):
        """Covers must never get very short moves, unless you ask for them."""
        cover, remote, cover_at, check, sleep = self.home["cover"], self.remote, self.cover_at, self.check, asyncio.sleep

        await self.start(2)
        await cover_at(72)
        cover.pace = 0  # still moving, and still at 72 when the wheel turns back
        await remote.turn(-3, channel=2)
        await sleep(0.4)
        await remote.turn(3, channel=2)
        await sleep(0.4)
        cover.pace = 0.5
        check("turned back to where it is while it moves: never a very short move", cover.commands == [60, 77], cover.commands)
        await cover_at(6)
        await remote.turn(-1, channel=2)
        await sleep(0.4)
        check("almost closed: goes all the way", cover.commands == [0], cover.commands)
        for position, goal in ((100, 90), (50, 45)):
            await cover_at(position)
            await remote.turn(-1, channel=2)
            await sleep(0.4)
            check(f"one notch from {position}: never a very short move", cover.commands == [goal], cover.commands)
        await cover_at(50)
        await remote.turn(-1, channel=2)
        await remote.turn(1, channel=2)
        await sleep(0.4)
        check("one notch and back: it does not move", not cover.commands, cover.commands)
        fine, ceiling = Remote("Fine"), self.home["ceiling"]
        await self.start(1, fine)
        for position, notches, goal in ((100, -1, 98), (50, 1, 51), (3, -1, 0), (97, 1, 100)):
            await cover_at(position)
            await fine.turn(notches)
            await sleep(0.4)
            check(f"the finest steps, one notch from {position}: {goal}", cover.commands == [goal], cover.commands)
        ceiling.put(True, 50)
        await fine.turn(2, channel=2)
        check("and a light that fades", ceiling.commands == [51, 52] and ceiling.fades == {0.3}, (ceiling.commands, ceiling.fades))

    async def odd(self):
        shutter, curtain, gate, television = (self.home[name] for name in ("shutter", "curtain", "gate", "television"))
        remote, quiet, check, sleep = Remote("Odd", 254), Remote("Quiet", 254), self.check, asyncio.sleep

        await self.start(1, remote)
        await self.start(1, quiet)
        await sleep(2.1)

        async def both(notches, each):
            await asyncio.gather(remote.turn(notches, each=each), quiet.turn(notches, each=each))

        await both(-10, 5)
        await sleep(2.3)
        halfway = curtain.current_cover_position
        await both(-2, 1)
        await sleep(0.5)
        check("cover that says nothing until it arrives: more notches are added to the goal", shutter.commands == [60, 52], shutter.commands)
        check("cover that never says it is moving: the same", curtain.commands == [60, 52] and 60 < halfway < 95, (halfway, curtain.commands))
        await sleep(5)
        shutter.commands.clear()
        curtain.put(80)  # moved by something else
        curtain.commands.clear()
        await sleep(2.1)
        await both(-2, 1)
        await sleep(0.4)
        check("once it has arrived: from where it is", shutter.commands == [44], shutter.commands)
        check("moved by something else: from where it is", curtain.commands == [72], curtain.commands)
        await sleep(2.1)
        shutter.commands.clear()
        await remote.turn(-4, each=4)
        await sleep(0.5)
        await remote.turn(4, each=4)
        await sleep(0.5)
        check("turned back before it has said anything: goes back", shutter.commands == [28, 44], shutter.commands)
        await remote.turn(-2, channel=2)
        await sleep(0.5)
        check("cover without positions, wheel left: closes", gate.commands == [0], gate.commands)
        await remote.turn(2, channel=2)
        await sleep(0.5)
        check("wheel right: opens", gate.commands == [0, 100], gate.commands)
        await remote.turn(2, channel=3)
        await remote.turn(-1, channel=3)
        check("television without a volume scale: volume up and volume down", television.commands == ["up", "up", "down"], television.commands)

    async def thermostat(self):
        thermostat, boiler, light = self.home["thermostat"], self.home["boiler"], self.home["light"]
        remote, check, sleep = Remote("Warm"), self.check, asyncio.sleep

        async def now_at(temperature):
            """Somebody sets it by hand."""
            await sleep(3.2)  # the late report of the last command
            thermostat.put(temperature)
            thermostat.commands.clear()

        await self.start(1, remote)
        await sleep(2.1)
        await remote.turn(3)
        early = list(thermostat.commands)
        await sleep(1)
        check("wheel on a thermostat: one temperature, when the wheel stops", (early, thermostat.commands) == ([], [21.5]), (early, thermostat.commands))
        await sleep(1.5)
        await remote.turn(1)
        await sleep(1)
        check("not confirmed yet: more notches are added to the goal", thermostat.commands == [21.5, 22], thermostat.commands)
        await now_at(18)
        await remote.turn(-1)
        await sleep(1)
        check("changed by somebody else: from where it is", thermostat.commands == [17.5], thermostat.commands)
        await now_at(29)
        await remote.turn(8, each=4)
        await sleep(1)
        check("never above its maximum", thermostat.commands == [30], thermostat.commands)
        await now_at(29)
        await remote.turn(8, each=4)
        await remote.turn(-1)
        await sleep(1)
        check("past the maximum and back: the way back counts at once", thermostat.commands == [29.5], thermostat.commands)
        await now_at(20)
        remote.click()
        await sleep(0.2)
        check("a click does not switch the heating off", not thermostat.commands, thermostat.commands)
        await now_at(None)
        await remote.turn(2)
        await sleep(1)
        check("thermostat without a temperature: nothing", not thermostat.commands, thermostat.commands)
        remote.level = 127
        await self.start(3, remote)
        await self.light_at(True, 50)
        await remote.turn(2, channel=2)
        await remote.turn(1, channel=3)
        await sleep(0.2)
        check("bigger steps of its own, and another channel at once", (boiler.commands, light.commands) == ([22], [56]), (boiler.commands, light.commands))

    async def others(self):
        light, cover, speaker, remote = self.home["light"], self.home["cover"], self.home["speaker"], self.remote
        check, sleep = self.check, asyncio.sleep

        # somebody has just updated the blueprint: the helper still has the notes of version 1.0.0
        old_notes = {"entity_id": "input_text.remote", "value": "127 1 50.0"}
        await self.hass.services.async_call("input_text", "set_value", old_notes, blocking=True)
        await self.light_at(True, 50)
        await remote.turn(1)
        check("notes of version 1.0.0: the first notch counts at once", light.commands == [56], light.commands)
        old_notes["value"] = f"{remote.level} 1 56.0 50.0 0 1 {time.time():.3f} 0 24,999,999,999,999,999,999,999"
        await self.hass.services.async_call("input_text", "set_value", old_notes, blocking=True)
        await self.light_at(True, 50)
        await remote.turn(1)
        check("notes of version 1.2.0: the same", light.commands == [56], light.commands)
        await self.start(3)
        await remote.turn(3, channel=3)
        check("wheel on channel 3: volume", speaker.commands == [0.42, 0.44, 0.46], speaker.commands)
        await remote.turn(8, channel=3, each=4)
        await remote.turn(8, channel=3, each=4)
        check("never above the maximum volume", speaker.commands[-1] == 0.7, speaker.commands)
        remote.click(3)
        await sleep(0.1)
        paused = self.state("media_player.speaker")
        remote.click(3)
        await sleep(0.1)
        check("click: pause and play", paused == "paused" and self.state("media_player.speaker") == "playing", paused)
        speaker.put("off")
        speaker.commands.clear()
        await remote.turn(-2, channel=3)
        check("player that is off: nothing", not speaker.commands, speaker.commands)
        remote.send(action="on_double")
        await sleep(0.1)
        double = self.state("input_number.clicks")
        remote.send(action="off_double")
        await sleep(0.1)
        check("two and three clicks run their own actions", double == "2.0" and self.state("input_number.clicks") == "3.0", double)
        light.commands.clear()
        cover.commands.clear()
        remote.send()
        remote.send(action="")
        remote.send(action="identify")
        await sleep(0.6)
        check("messages without an action: nothing", not light.commands and not cover.commands)
        # some more about the light
        await self.light_at(True, 60)
        remote.click()
        await sleep(0.04)
        remote.level = 1
        remote.wheel()
        await sleep(0.7)
        check("level drops to 1 by itself right after a click: ignored", light.commands == [0], light.commands)
        await self.light_at(True, 60)
        await remote.turn(1)
        check("and the next notch is a plain notch", light.commands == [66], light.commands)
        await self.light_at(True, 80)
        await remote.turn(-1)
        check("the light was changed by something else: starts from there", light.commands == [74], light.commands)
        remote.level = 141
        await self.start(1)
        await self.light_at(True, 30)
        remote.send(action="brightness_move_to_level", action_level=155)  # a locked remote, or some firmware
        await sleep(0.2)
        check("no group in the message: channel 1", light.commands == [36], light.commands)
        for pause in (0.03, 0):  # the real remote never goes under 0.28, but messages may arrive late and all together
            remote.level = 127
            await sleep(1.4)
            await self.start(1)
            await self.light_at(True, 30)
            for _ in range(8):
                remote.move(1)
                remote.wheel()
                if pause:
                    await sleep(pause)
            await sleep(0.3)
            check(f"eight messages {pause} s apart: the final brightness is right", light.commands and light.commands[-1] == 78, light.commands)
        # the package that unlocks the channels
        notes = {}
        persistent_notification.async_register_callback(self.hass, lambda _what, changed: notes.update(changed))
        await self.hass.services.async_call("script", "bilresa_unlock", blocking=True)
        published = self.home["published"]
        check("script: starts the unlock", published == [("zigbee2mqtt/bilresa_unlock/start", "20")], published)
        deliver("zigbee2mqtt/bilresa_unlock", {"state": "open", "message": "listening for 20 minutes.", "minutes": 20})
        await sleep(0.2)
        note = notes.get("bilresa_unlock", {})
        check("and the instructions become a notification", note.get("message") == "Listening for 20 minutes.", notes)

    async def own(self):
        light, speaker, notes = self.home["light"], self.home["speaker"], self.home["notes"]
        remote, check, sleep = Remote("Own"), self.check, asyncio.sleep

        def said():
            """What the actions have noted since the last time."""
            heard, notes[:] = list(notes), []
            return heard

        await self.start(1, remote)
        check("first message ever: no action", not said())
        await self.light_at(True, 50)
        await remote.turn(2)
        heard = said()
        check("wheel right: the actions run for each message, and know when the turn starts", heard == ["right 1 True", "right 1 False"], heard)
        check("and the device moves too", light.commands == [56, 62], light.commands)
        await remote.turn(-3, each=3)
        heard = said()
        check("wheel left: three notches in one message, and a new turn", heard == ["left 3 True"], heard)
        light.commands.clear()
        remote.click()
        await sleep(0.7)
        heard = said()
        check("click only for the actions: the device stays as it is", heard == ["click"] and not light.commands, (heard, light.commands))
        await remote.turn(3, channel=2)
        await sleep(1.2)
        heard = said()
        check("an action that lasts is never cut short by the next message", sorted(heard) == ["ends"] * 3 + ["starts"] * 3, heard)
        remote.click(2)
        await sleep(0.27)
        await remote.turn(1, channel=2)
        check("a notch brushed while pressing the button: no action", not said())
        await sleep(0.7)
        await remote.turn(-1, channel=2)
        check("nothing set: nothing happens", not said() and not light.commands)
        await remote.turn(1, channel=3)
        check("an action that fails does not stop the device", speaker.commands == [0.42], speaker.commands)
        check("and Home Assistant says so", any("this action fails" in line for line in self.complaints.heard), self.complaints.heard)
        self.complaints.heard.clear()
        remote.click(3)
        await sleep(0.1)
        heard = said()
        check("click for the actions and for the device", heard == ["click too"] and self.state("media_player.speaker") == "paused", heard)

    async def examples(self):
        light, speaker, check, sleep = self.home["light"], self.home["speaker"], self.check, asyncio.sleep
        remotes = [Remote(f"Example {number}") for number in range(1, 6)]
        fan, room, tracks, scenes, white = remotes
        ready = [self.hass.states.get(f"automation.example_{number}") for number in range(1, 7)]
        check("the guide has five examples, and they load", all(ready[:5]) and all(a.state == "on" for a in ready[:5]) and not ready[5], ready)
        for remote in remotes:
            remote.wheel()
        await self.light_at(True, 50)

        speed = lambda: self.hass.states.get("fan.bedroom").attributes["percentage"]  # noqa: E731
        speeds = []
        for notches in (1, -2):
            await fan.turn(notches, channel=2)
            speeds.append(speed())
        fan.click(2)
        await sleep(0.1)
        check("the speed of a fan, and a click to switch it off", (speeds, self.state("fan.bedroom")) == ([75, 25], "off"), speeds)

        ceiling = self.home["ceiling"]
        ceiling.put(True, 50)
        ceiling.commands.clear()
        await room.turn(1)
        check("the wheel dims one lamp", light.commands == [56] and not ceiling.commands, (light.commands, ceiling.commands))
        await sleep(0.6)
        room.click()
        await sleep(0.7)
        both = (self.state("light.desk"), self.state("light.ceiling"))
        check("and the click switches the whole room", both == ("off", "off"), both)

        await tracks.turn(4, channel=3)
        await sleep(1.5)
        await tracks.turn(3, channel=3)
        await tracks.turn(-3, channel=3)
        check("next and previous track, one for each turn", speaker.commands == ["next", "next", "previous"], speaker.commands)
        tracks.click(3)
        await sleep(0.1)
        check("and a click to pause", self.state("media_player.speaker") == "paused")

        await self.light_at(True, 50)
        await scenes.turn(3, channel=2)
        await scenes.turn(-3, channel=2)
        check("a scene on each side", light.commands == [100, 20], light.commands)
        await sleep(0.6)
        scenes.click(2)
        await sleep(0.7)
        check("and a click for all the lights off", (self.state("light.desk"), self.state("light.ceiling")) == ("off", "off"))

        await self.light_at(True, 50)
        await white.turn(3, channel=2)
        await white.turn(-2, channel=2, each=2)
        check("warmer and cooler white", light.commands == ["3100 K", "3200 K", "3300 K", "3100 K"], light.commands)
        await white.turn(-10, channel=2, each=5)
        check("and never beyond what the lamp can do", light.commands[-1] == "2200 K", light.commands)


async def async_setup(hass, config):
    HASS.append(hass)
    home = hass.data["fake_home"] = {"published": [], "notes": []}
    complaints = Complaints()
    logging.getLogger().addHandler(complaints)

    async def publish(call):
        home["published"].append((call.data["topic"], call.data["payload"]))

    async def note(call):
        home["notes"].append(call.data["text"])

    async def fail(_call):
        raise HomeAssistantError("this action fails")

    hass.services.async_register("mqtt", "publish", publish)
    hass.services.async_register("fake_home", "note", note)
    hass.services.async_register("fake_home", "fail", fail)

    async def begin(_event):
        await asyncio.sleep(1)
        test = Test(hass)
        test.complaints = complaints
        try:
            await asyncio.wait_for(getattr(test, os.environ["PART"])(), 100)
        except Exception as error:  # noqa: BLE001
            logging.getLogger(__name__).exception("test script")
            test.check("the script got to the end", False, repr(error))
        test.check("Home Assistant has nothing to complain about", not complaints.heard, complaints.heard)
        if all(test.results):
            pathlib.Path(hass.config.path("passed")).write_text("yes", encoding="utf-8")
        await hass.async_stop()

    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, begin)
    return True
