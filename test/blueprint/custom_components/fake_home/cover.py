"""A cover that takes 10 seconds from end to end, with a real stop."""
import asyncio

from homeassistant.components.cover import CoverEntity, CoverEntityFeature


class FakeCover(CoverEntity):
    _attr_should_poll = False
    _attr_supported_features = CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE | CoverEntityFeature.STOP | CoverEntityFeature.SET_POSITION

    def __init__(self, name):
        self._attr_name = name
        self._attr_unique_id = name
        self.position = 100.0
        self.goal = 100.0
        self.commands = []
        self.task = None

    current_cover_position = property(lambda self: round(self.position))
    is_closed = property(lambda self: self.position < 0.5)
    is_opening = property(lambda self: self.goal > self.position + 0.01)
    is_closing = property(lambda self: self.goal < self.position - 0.01)

    async def _run(self):
        while abs(self.goal - self.position) > 0.01:
            await asyncio.sleep(0.05)
            self.position = min(self.goal, self.position + 0.5) if self.goal > self.position else max(self.goal, self.position - 0.5)
            self.async_write_ha_state()

    def go(self, goal):
        self.commands.append(goal)
        self.goal = float(goal)
        self.async_write_ha_state()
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
        self.async_write_ha_state()

    def put(self, position):
        self.position = self.goal = float(position)
        self.async_write_ha_state()


async def async_setup_platform(hass, config, add, discovery=None):
    hass.data["fake_home"]["cover"] = cover = FakeCover("Blind")
    add([cover])
