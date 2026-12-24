"""A media player with a volume."""
from homeassistant.components.media_player import MediaPlayerEntity, MediaPlayerEntityFeature, MediaPlayerState


class FakePlayer(MediaPlayerEntity):
    _attr_should_poll = False
    _attr_supported_features = MediaPlayerEntityFeature.VOLUME_SET | MediaPlayerEntityFeature.PLAY | MediaPlayerEntityFeature.PAUSE

    def __init__(self, name):
        self._attr_name = name
        self._attr_unique_id = name
        self._attr_state = MediaPlayerState.PLAYING
        self._attr_volume_level = 0.4

    async def async_set_volume_level(self, volume):
        self._attr_volume_level = volume
        self.async_write_ha_state()

    async def async_media_play(self):
        self._attr_state = MediaPlayerState.PLAYING
        self.async_write_ha_state()

    async def async_media_pause(self):
        self._attr_state = MediaPlayerState.PAUSED
        self.async_write_ha_state()


async def async_setup_platform(hass, config, add, discovery=None):
    hass.data["fake_home"]["player"] = player = FakePlayer("Speaker")
    add([player])
