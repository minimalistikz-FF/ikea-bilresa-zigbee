"""Constants of the IKEA BILRESA integration."""

DOMAIN = "bilresa_zha"
ZHA = "zha"

# what the remote says, in the same words Zigbee2MQTT uses; and how the unlock is going
EVENT = "bilresa_zha_event"
EVENT_UNLOCK = "bilresa_zha_unlock"

FIRST_GROUP = 21658
GROUPS = (21658, 21659, 21660)  # channels 1, 2 and 3: the same for every BILRESA

# clusters
IDENTIFY = 0x0003
GROUPS_CLUSTER = 0x0004
SCENES = 0x0005
ON_OFF = 0x0006
LEVEL = 0x0008


def is_wheel(model: str | None) -> bool:
    """Is this the model of a BILRESA with the scroll wheel?"""
    return bool(model) and (model.upper() == "09BA" or "E2490" in model.upper())
