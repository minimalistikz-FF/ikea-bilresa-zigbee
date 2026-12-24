"""Lights that report their new state late, like many Zigbee bulbs."""
import asyncio

from homeassistant.components.light import ATTR_BRIGHTNESS, ATTR_COLOR_TEMP_KELVIN, ATTR_TRANSITION, ColorMode, LightEntity, LightEntityFeature


class FakeLight(LightEntity):
    _attr_should_poll = False
    _attr_color_mode = ColorMode.COLOR_TEMP
    _attr_supported_color_modes = {ColorMode.COLOR_TEMP}
    _attr_supported_features = LightEntityFeature.TRANSITION
    _attr_min_color_temp_kelvin = 2200
    _attr_max_color_temp_kelvin = 6500
    _attr_color_temp_kelvin = 3000

    def __init__(self, name):
        self._attr_name = name
        self._attr_unique_id = name
        self._attr_is_on = True
        self._attr_brightness = 128
        self.commands = []
        self.fades = set()

    async def _later(self, on, brightness):
        await asyncio.sleep(0.5)
        self._attr_is_on, self._attr_brightness = on, brightness
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs):
        brightness = kwargs.get(ATTR_BRIGHTNESS, self._attr_brightness or 255)
        self.fades.add(kwargs.get(ATTR_TRANSITION))
        self.commands.append(f"{kwargs[ATTR_COLOR_TEMP_KELVIN]} K" if ATTR_COLOR_TEMP_KELVIN in kwargs else round(brightness / 2.55))
        self.hass.async_create_background_task(self._later(True, brightness), "report")

    async def async_turn_off(self, **kwargs):
        self.commands.append(0)
        self.hass.async_create_background_task(self._later(False, self._attr_brightness), "report")

    def put(self, on, percent):
        self._attr_is_on, self._attr_brightness = on, round(percent * 2.55)
        self.async_write_ha_state()


async def async_setup_platform(hass, config, add, discovery=None):
    home = hass.data["fake_home"]
    home["light"], home["ceiling"] = lights = [FakeLight("Desk"), FakeLight("Ceiling")]
    add(lights)
