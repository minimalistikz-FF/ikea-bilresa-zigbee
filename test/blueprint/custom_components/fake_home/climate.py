"""A thermostat that confirms the new temperature late, like many that run on batteries."""
import asyncio

from homeassistant.components.climate import ClimateEntity, ClimateEntityFeature, HVACMode
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature


class Thermostat(ClimateEntity):
    _attr_should_poll = False
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE | ClimateEntityFeature.TURN_ON | ClimateEntityFeature.TURN_OFF
    _attr_hvac_modes = [HVACMode.OFF, HVACMode.HEAT]
    _attr_hvac_mode = HVACMode.HEAT
    _attr_min_temp = 5
    _attr_max_temp = 30
    _attr_target_temperature = 20.0
    _enable_turn_on_off_backwards_compatibility = False

    def __init__(self, name, step):
        self._attr_name = name
        self._attr_unique_id = name
        self._attr_target_temperature_step = step
        self.commands = []

    async def async_set_temperature(self, **kwargs):
        self.commands.append(kwargs[ATTR_TEMPERATURE])
        self.hass.async_create_background_task(self._later(kwargs[ATTR_TEMPERATURE]), "report")

    async def _later(self, temperature):
        await asyncio.sleep(3)
        self.put(temperature)

    def put(self, temperature):
        self._attr_target_temperature = temperature
        self.async_write_ha_state()

    async def async_turn_on(self):
        self.commands.append("on")

    async def async_turn_off(self):
        self.commands.append("off")


async def async_setup_platform(hass, config, add, discovery=None):
    home = hass.data["fake_home"]
    home["thermostat"], home["boiler"] = thermostats = [Thermostat("Living room", 0.5), Thermostat("Boiler", 1)]
    add(thermostats)
