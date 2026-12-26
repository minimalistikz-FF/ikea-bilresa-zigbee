"""Adding the integration: nothing to fill in, ZHA has to be there."""

from homeassistant.config_entries import ConfigFlow

from .const import DOMAIN, ZHA


class BilresaConfigFlow(ConfigFlow, domain=DOMAIN):
    """One confirmation and that is all."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """The only step."""
        if not self.hass.config_entries.async_entries(ZHA):
            return self.async_abort(reason="no_zha")
        if user_input is None:
            return self.async_show_form(step_id="user")
        return self.async_create_entry(title="IKEA BILRESA for ZHA", data={})
