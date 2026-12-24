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

GROUP = {1: 21658, 2: 21659, 3: 21660}


def deliver(topic, payload):
    """A message from Zigbee2MQTT."""
    for callback in list(mqtt_trigger.TEST_SUBSCRIBERS.get(topic, [])):
        callback(ReceiveMessage(topic, json.dumps(payload), 0, False, topic, time.time()))


class Remote:
    """Behaves like firmware 1.8.5: one level for all channels, steps of 14, at most a message every 0.28 s, every 1.02 s at the ends of the scale."""

    def __init__(self):
        self.level = 127
        self.on = False

    def send(self, **payload):
        deliver("zigbee2mqtt/Remote", {"battery": 100, "linkquality": 160, **payload})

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
            self.level = max(1, min(255, self.level + (14 * n if notches > 0 else -14 * n)))
            self.wheel(channel, null)
            await asyncio.sleep(1.02 if self.level == before else pause)

    def click(self, channel=1):
        self.on = not self.on
        self.send(action="on" if self.on else "off", action_group=GROUP[channel])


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

    async def start(self, channel, level=127):
        """The first message ever only tells the automation where the level is."""
        self.remote.level = level
        self.remote.wheel(channel)
        await asyncio.sleep(0.6)

    async def light(self):
        light, remote, check, sleep = self.home["light"], self.remote, self.check, asyncio.sleep

        async def light_at(on, percent):
            await sleep(0.6)  # the late report of the last command
            light.put(on, percent)
            light.commands.clear()
            await sleep(2.1)  # the next turn is a new gesture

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
        check("down to the minimum: never switches the light off", light.commands[-1] == 3 and 0 not in light.commands, light.commands)
        await light_at(False, 50)
        await remote.turn(-2)
        check("light off, wheel left: nothing", not light.commands, light.commands)
        await remote.turn(2)
        check("light off, wheel right: comes on from the bottom", light.commands == [6, 12], light.commands)
        await light_at(True, 40)
        remote.click()
        await sleep(0.7)
        check("click: off", light.commands == [0] and self.state("light.desk") == "off", light.commands)
        remote.click()
        await sleep(0.7)
        check("click: on again", self.state("light.desk") == "on")
        # right after a click the real remote sometimes drops to level 1
        await light_at(True, 60)
        remote.click()
        await sleep(0.04)
        remote.level = 1
        remote.wheel()
        await sleep(0.7)
        check("level drops to 1 right after a click: ignored", light.commands == [0], light.commands)
        await light_at(True, 60)
        await remote.turn(1)
        check("and the next notch is a plain notch", light.commands == [66], light.commands)

    async def ends(self):
        light, remote, check, sleep = self.home["light"], self.remote, self.check, asyncio.sleep

        async def level_is(level, null=False):
            """The remote is at this level, and the automation knows."""
            remote.level = level
            for _ in range(2):  # the first one may be too far to be believed
                remote.wheel(null=null)
                await sleep(0.1)
            await sleep(0.6)
            light.put(True, 30)
            light.commands.clear()
            await sleep(2.1)

        await level_is(255, null=True)
        await remote.turn(2, null=True)
        check("top of the remote's own scale, level sent as null: keeps going up", light.commands == [48, 66], light.commands)
        await level_is(99)
        remote.level = 254
        await remote.turn(-1)
        check("new batteries, the level restarts from 254: no jump", not light.commands, light.commands)
        await remote.turn(-1)
        check("the notch after that works", light.commands == [24], light.commands)
        await sleep(2.1)
        light.put(True, 80)
        light.commands.clear()
        await remote.turn(-1)
        check("the light was changed by something else: starts from there", light.commands == [74], light.commands)
        # with a locked remote, or some firmware, there is no group
        await level_is(127)
        remote.level = 141
        remote.send(action="brightness_move_to_level", action_level=141)
        await sleep(0.3)
        check("no group in the message: channel 1", light.commands == [36], light.commands)
        # messages 30 ms apart, faster than the real remote: the restarts of the automation must not lose notches
        await level_is(127)
        await remote.turn(8, pause=0.03)
        await sleep(0.3)
        check("a burst of messages: the final brightness is right", light.commands and light.commands[-1] == 78, light.commands)

    async def cover(self):
        cover, light, remote, check, sleep = self.home["cover"], self.home["light"], self.remote, self.check, asyncio.sleep

        async def cover_at(position):
            cover.put(position)
            cover.commands.clear()
            await sleep(2.1)

        await self.start(2, 254)  # sixteen notches down follow: from 127 the remote would hit the bottom of its scale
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
        await cover_at(50)
        remote.click(2)
        await sleep(1)
        moving = self.state("cover.blind")
        remote.click(2)
        await sleep(0.2)
        stopped = moving in ("opening", "closing") and cover.commands[-1] == "stop" and self.state("cover.blind") == "open"
        check("click: moves; click again: stops", stopped, (moving, cover.commands))
        await cover_at(6)
        await remote.turn(-1, channel=2)
        await sleep(0.4)
        check("almost closed: goes all the way", cover.commands == [0], cover.commands)

    async def others(self):
        light, cover, remote, check, sleep = self.home["light"], self.home["cover"], self.remote, self.check, asyncio.sleep
        volume = lambda: self.hass.states.get("media_player.speaker").attributes["volume_level"]  # noqa: E731

        await self.start(3)
        await remote.turn(3, channel=3)
        await sleep(0.1)
        check("wheel on channel 3: volume", volume() == 0.46, volume())
        await remote.turn(8, channel=3, each=4)
        await remote.turn(8, channel=3, each=4)
        await sleep(0.1)
        check("never above the maximum volume", 0.6 < volume() <= 0.7, volume())
        remote.click(3)
        await sleep(0.1)
        paused = self.state("media_player.speaker")
        remote.click(3)
        await sleep(0.1)
        check("click: pause and play", paused == "paused" and self.state("media_player.speaker") == "playing", paused)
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


async def async_setup(hass, config):
    hass.data["fake_home"] = {"published": []}

    async def publish(call):
        hass.data["fake_home"]["published"].append((call.data["topic"], call.data["payload"]))

    hass.services.async_register("mqtt", "publish", publish)

    async def begin(_event):
        await asyncio.sleep(1)
        test = Test(hass)
        try:
            await asyncio.wait_for(getattr(test, os.environ["PART"])(), 100)
        except Exception as error:  # noqa: BLE001
            logging.getLogger(__name__).exception("test script")
            test.check("the script got to the end", False, repr(error))
        if test.results and all(test.results):
            pathlib.Path(hass.config.path("passed")).write_text("yes", encoding="utf-8")
        await hass.async_stop()

    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, begin)
    return True
