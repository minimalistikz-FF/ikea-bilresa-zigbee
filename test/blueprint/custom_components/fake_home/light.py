"""A light that reports its new brightness late, like many Zigbee bulbs."""
import asyncio

from homeassistant.components.light import ATTR_BRIGHTNESS, ColorMode, LightEntity, LightEntityFeature


class FakeLight(LightEntity):
    _attr_should_poll = False
    _attr_color_mode = ColorMode.BRIGHTNESS
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}
    _attr_supported_features = LightEntityFeature.TRANSITION

    def __init__(self, name):
        self._attr_name = name
        self._attr_unique_id = name
        self._attr_is_on = True
        self._attr_brightness = 128
        self.commands = []

    async def _later(self, on, brightness):
        await asyncio.sleep(0.5)
        self._attr_is_on, self._attr_brightness = on, brightness
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs):
        brightness = kwargs.get(ATTR_BRIGHTNESS, self._attr_brightness or 255)
        self.commands.append(round(brightness / 2.55))
        self.hass.async_create_background_task(self._later(True, brightness), "report")

    async def async_turn_off(self, **kwargs):
        self.commands.append(0)
        self.hass.async_create_background_task(self._later(False, self._attr_brightness), "report")

    def put(self, on, percent):
        self._attr_is_on, self._attr_brightness = on, round(percent * 2.55)
        self.async_write_ha_state()


async def async_setup_platform(hass, config, add, discovery=None):
    hass.data["fake_home"]["light"] = light = FakeLight("Desk")
    add([light])
