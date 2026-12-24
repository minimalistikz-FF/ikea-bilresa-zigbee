"""A fan with four speeds."""
from homeassistant.components.fan import FanEntity, FanEntityFeature


class FakeFan(FanEntity):
    _attr_should_poll = False
    _attr_supported_features = FanEntityFeature.SET_SPEED | FanEntityFeature.TURN_ON | FanEntityFeature.TURN_OFF
    _attr_speed_count = 4
    _attr_percentage = 50
    _enable_turn_on_off_backwards_compatibility = False

    def __init__(self, name):
        self._attr_name = name
        self._attr_unique_id = name

    async def async_set_percentage(self, percentage):
        self._attr_percentage = percentage
        self.async_write_ha_state()

    async def async_turn_on(self, percentage=None, preset_mode=None, **kwargs):
        await self.async_set_percentage(percentage or 50)

    async def async_turn_off(self, **kwargs):
        await self.async_set_percentage(0)


async def async_setup_platform(hass, config, add, discovery=None):
    add([FakeFan("Bedroom")])
