"""A speaker with a volume scale, and a television that only knows up and down."""
from homeassistant.components.media_player import MediaPlayerEntity, MediaPlayerEntityFeature as Feature, MediaPlayerState


class Speaker(MediaPlayerEntity):
    _attr_should_poll = False
    _attr_supported_features = Feature.VOLUME_SET | Feature.PLAY | Feature.PAUSE | Feature.NEXT_TRACK | Feature.PREVIOUS_TRACK

    def __init__(self, name):
        self._attr_name = name
        self._attr_unique_id = name
        self._attr_state = MediaPlayerState.PLAYING
        self._attr_volume_level = 0.4
        self.commands = []

    async def async_set_volume_level(self, volume):
        self.commands.append(volume)
        self._attr_volume_level = volume
        self.async_write_ha_state()

    async def async_media_play(self):
        self.put(MediaPlayerState.PLAYING)

    async def async_media_pause(self):
        self.put(MediaPlayerState.PAUSED)

    async def async_media_next_track(self):
        self.commands.append("next")

    async def async_media_previous_track(self):
        self.commands.append("previous")

    def put(self, state):
        self._attr_state = state
        self.async_write_ha_state()


class Television(Speaker):
    _attr_supported_features = Feature.VOLUME_STEP | Feature.PLAY | Feature.PAUSE
    volume_level = None

    async def async_volume_up(self):
        self.commands.append("up")

    async def async_volume_down(self):
        self.commands.append("down")


async def async_setup_platform(hass, config, add, discovery=None):
    home = hass.data["fake_home"]
    home["speaker"], home["television"] = players = [Speaker("Speaker"), Television("Television")]
    add(players)
