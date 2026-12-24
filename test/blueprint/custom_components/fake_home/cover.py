"""Covers that take 10 seconds from end to end, with a real stop."""
import asyncio

from homeassistant.components.cover import CoverEntity, CoverEntityFeature

OPEN_CLOSE = CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE | CoverEntityFeature.STOP


class FakeCover(CoverEntity):
    """Says where it is all the time, and that it is moving."""

    _attr_should_poll = False
    _attr_supported_features = OPEN_CLOSE | CoverEntityFeature.SET_POSITION

    def __init__(self, name):
        self._attr_name = name
        self._attr_unique_id = name
        self.position = 100.0
        self.goal = 100.0
        self.pace = 0.5
        self.commands = []
        self.task = None

    current_cover_position = property(lambda self: round(self.position))
    is_closed = property(lambda self: self.position < 0.5)
    is_opening = property(lambda self: self.goal > self.position + 0.01)
    is_closing = property(lambda self: self.goal < self.position - 0.01)

    async def _run(self):
        while abs(self.goal - self.position) > 0.01:
            await asyncio.sleep(0.05)
            self.position = min(self.goal, self.position + self.pace) if self.goal > self.position else max(self.goal, self.position - self.pace)
            self.moved()

    def moved(self):
        self.async_write_ha_state()

    def go(self, goal):
        self.commands.append(goal)
        self.goal = float(goal)
        self.moved()
        if not self.task or self.task.done():
            self.task = self.hass.async_create_background_task(self._run(), "cover")

    async def async_open_cover(self, **kwargs):
        self.go(100)

    async def async_close_cover(self, **kwargs):
        self.go(0)

    async def async_set_cover_position(self, **kwargs):
        self.go(kwargs["position"])

    async def async_stop_cover(self, **kwargs):
        self.commands.append("stop")
        self.goal = self.position
        self.moved()

    def put(self, position):
        self.position = self.goal = float(position)
        self.moved()


class Curtain(FakeCover):
    """Says where it is, and never that it is moving, like many Zigbee covers."""

    is_opening = is_closing = property(lambda self: False)


class SilentCover(FakeCover):
    """Says nothing until it has arrived, like covers behind some gateways."""

    reported = 100
    current_cover_position = property(lambda self: self.reported)
    is_closed = property(lambda self: self.reported == 0)
    is_opening = is_closing = property(lambda self: False)

    def moved(self):
        if abs(self.goal - self.position) <= 0.01:
            self.reported = round(self.position)
            self.async_write_ha_state()


class Gate(FakeCover):
    """Opens and closes, and has no positions."""

    _attr_supported_features = OPEN_CLOSE
    current_cover_position = None


async def async_setup_platform(hass, config, add, discovery=None):
    covers = {"cover": FakeCover("Blind"), "curtain": Curtain("Curtain"), "shutter": SilentCover("Shutter"), "gate": Gate("Gate")}
    hass.data["fake_home"].update(covers)
    add(covers.values())
