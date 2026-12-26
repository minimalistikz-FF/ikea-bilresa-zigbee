"""Makes the blueprint for ZHA from the one for Zigbee2MQTT, so that every fix goes into both. With --check it only says whether it is up to date.

    python test/make_zha_blueprint.py
"""
import pathlib
import sys

FOLDER = pathlib.Path(__file__).parent.parent / "homeassistant/blueprints"
SOURCE = FOLDER / "bilresa_three_channels.yaml"
TARGET = FOLDER / "bilresa_three_channels_zha.yaml"
CHANGES = [
    ("# IKEA BILRESA scroll wheel (E2490) in Zigbee mode, on Zigbee2MQTT: each of the three channels does what you want.\n",
     "# IKEA BILRESA scroll wheel (E2490) in Zigbee mode, on ZHA: each of the three channels does what you want.\n"
     "# Made by test/make_zha_blueprint.py from bilresa_three_channels.yaml: change that one.\n"),
    ("name: IKEA BILRESA scroll wheel (E2490), three channels\n", "name: IKEA BILRESA scroll wheel (E2490), three channels, ZHA\n"),
    ("in Zigbee mode on Zigbee2MQTT. Each", "in Zigbee mode on ZHA, with the integration IKEA BILRESA for ZHA. Each"),
    ("[how to do it without a bulb](https://github.com/minimalistikz-FF/ikea-bilresa-zigbee).",
     "[how to do it without a bulb](https://github.com/minimalistikz-FF/ikea-bilresa-zigbee/blob/main/docs/zha.md)."),
    ("blueprints/bilresa_three_channels.yaml\n  homeassistant", "blueprints/bilresa_three_channels_zha.yaml\n  homeassistant"),
    ("min_version: 2024.10.0", "min_version: 2026.12.0"),
    ("""    topic:
      name: MQTT topic of the remote
      description: "The base topic and the name of the remote in Zigbee2MQTT, for example zigbee2mqtt/Living Room Remote"
      selector:
        text:
""", """    remote:
      name: Remote
      selector:
        device:
          filter:
            - integration: zha
              model: 09BA
"""),
    ("""  - trigger: mqtt
    topic: !input topic
""", """  - trigger: event
    event_type: bilresa_zha_event
    event_data:
      device_id: !input remote
"""),
]  # fmt: skip


def make() -> str:
    text = SOURCE.read_text(encoding="utf-8")
    for old, new in CHANGES:
        if text.count(old) != 1:
            raise SystemExit(f"{SOURCE.name} has changed, this is there {text.count(old)} times and not once:\n{old}")
        text = text.replace(old, new)
    text = text.replace("trigger.payload_json", "trigger.event.data")
    if "mqtt" in text.lower():
        raise SystemExit("something about MQTT is left")
    return text


if "--check" in sys.argv:
    fresh = TARGET.exists() and TARGET.read_text(encoding="utf-8") == make()
    print("ok    the blueprint for ZHA is up to date" if fresh else "FAIL  run test/make_zha_blueprint.py")
    sys.exit(0 if fresh else 1)
TARGET.write_text(make(), encoding="utf-8", newline="\n")
