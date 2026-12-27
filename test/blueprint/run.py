"""Runs the blueprint and the package in a real, throwaway Home Assistant with a fake remote and a fake home. No network, no MQTT broker.

    docker run --rm --init --network none -v "$PWD:/w:ro" --entrypoint python3 ghcr.io/home-assistant/home-assistant:stable /w/test/blueprint/run.py

With --zha it tests the blueprint for ZHA instead, with the events of the integration (test/zha/run.py checks that ZHA really gives those).
The parts below run side by side, two for each processor, each in its own Home Assistant. To run only some of them, add their names.
The examples come from docs/home-assistant.md: what is tested is what people copy.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import pathlib
import re
import shutil
import socket
import subprocess
import sys
import tempfile

PARTS = ["light", "ends", "freezes", "fifteen", "roomy", "cover", "brushed", "short", "odd", "thermostat", "others", "own", "examples"]
# these use the blueprint as Home Assistant rewrites it when somebody imports it, the others the file as it is
IMPORTED = ["ends", "short", "odd", "thermostat", "own"]
LIMIT = 150  # seconds for each part
ZHA = "--zha" in sys.argv
HERE = pathlib.Path(__file__).parent
REPO = HERE.parent.parent
BLUEPRINT = REPO / "homeassistant/blueprints" / ("bilresa_three_channels_zha.yaml" if ZHA else "bilresa_three_channels.yaml")

CONFIGURATION = """
homeassistant: {name: Test, unit_system: metric, time_zone: UTC, latitude: 0, longitude: 0, elevation: 0, packages: !include_dir_named packages}
logger: {default: warning}
fake_home:
light:
  - platform: fake_home
  - {platform: group, name: Living room, entities: [light.desk, light.ceiling]}
cover: [{platform: fake_home}]
media_player: [{platform: fake_home}]
climate: [{platform: fake_home}]
fan: [{platform: fake_home}]
scene:
  - {name: Work, entities: {light.desk: {state: "on", brightness: 255}}}
  - {name: Evening, entities: {light.desk: {state: "on", brightness: 51}}}
input_text: {remote: {name: Remote}, odd: {name: Odd}, quiet: {name: Quiet}, fine: {name: Fine}, warm: {name: Warm}, own: {name: Own}}
input_number:
  clicks: {name: Clicks, min: 0, max: 9, step: 1, initial: 0}
  desk_white: {name: Desk white, min: 2200, max: 6500, step: 100, initial: 3000}
automation:
  - id: remote
    alias: Remote
    use_blueprint:
      path: bilresa/bilresa_three_channels.yaml
      input:
        topic: zigbee2mqtt/Remote
        memory: input_text.remote
        channel_1: light.desk
        channel_2: cover.blind
        channel_3: media_player.speaker
        double: [{action: input_number.set_value, target: {entity_id: input_number.clicks}, data: {value: 2}}]
        triple: [{action: input_number.set_value, target: {entity_id: input_number.clicks}, data: {value: 3}}]
        volume_maximum: 70
  # devices that can do less, or say less
  - id: odd
    alias: Odd
    use_blueprint:
      path: bilresa/bilresa_three_channels.yaml
      input: {topic: zigbee2mqtt/Odd, memory: input_text.odd, channel_1: cover.shutter, channel_2: cover.gate, channel_3: media_player.television}
  - id: quiet
    alias: Quiet
    use_blueprint:
      path: bilresa/bilresa_three_channels.yaml
      input: {topic: zigbee2mqtt/Quiet, memory: input_text.quiet, channel_1: cover.curtain}
  - id: warm
    alias: Warm
    use_blueprint:
      path: bilresa/bilresa_three_channels.yaml
      input: {topic: zigbee2mqtt/Warm, memory: input_text.warm, channel_1: climate.living_room, channel_2: climate.boiler, channel_3: light.desk}
  # the finest steps, and a fade
  - id: fine
    alias: Fine
    use_blueprint:
      path: bilresa/bilresa_three_channels.yaml
      input:
        topic: zigbee2mqtt/Fine
        memory: input_text.fine
        channel_1: cover.blind
        channel_2: light.ceiling
        cover_step: 1
        cover_shortest: 1
        light_step: 1
        light_fade: 0.3
  # a device with actions, actions alone, a device with an action that fails
  - id: own
    alias: Own
    use_blueprint:
      path: bilresa/bilresa_three_channels.yaml
      input:
        topic: zigbee2mqtt/Own
        memory: input_text.own
        channel_1: light.desk
        right_1: [{action: fake_home.note, data: {text: "right {{ notches }} {{ first }}"}}]
        left_1: [{action: fake_home.note, data: {text: "left {{ notches }} {{ first }}"}}]
        click_1: [{action: fake_home.note, data: {text: click}}]
        click_device_1: false
        right_2: [{action: fake_home.note, data: {text: starts}}, {delay: 1}, {action: fake_home.note, data: {text: ends}}]
        channel_3: media_player.speaker
        right_3: [{action: fake_home.fail}]
        click_3: [{action: fake_home.note, data: {text: click too}}]
"""


def for_zha(configuration):
    """The same automations with the blueprint for ZHA: they ask for a device, not for a topic."""
    if not ZHA:
        return configuration
    return configuration.replace("bilresa_three_channels.yaml", BLUEPRINT.name).replace('"topic": "zigbee2mqtt/', '"remote": "').replace("topic: zigbee2mqtt/", "remote: ")


def examples():
    """The examples of the guide as a package: one automation and one text helper for each, on the topics "Example 1", "Example 2"..."""
    import yaml

    guide = (REPO / "docs/home-assistant.md").read_text(encoding="utf-8")
    blocks = [yaml.safe_load(block) for block in re.findall(r"^```yaml\n(.*?)^```", guide, re.S | re.M)]
    found = [block for block in blocks if all(re.fullmatch(r"(channel|right|left|click|click_device)_[123]", key) for key in block)]
    package = {"automation": [], "input_text": {}}
    for number, inputs in enumerate(found, 1):
        package["input_text"][f"example_{number}"] = {"name": f"Example {number}"}
        inputs = {"topic": f"zigbee2mqtt/Example {number}", "memory": f"input_text.example_{number}", **inputs}
        use = {"path": "bilresa/bilresa_three_channels.yaml", "input": inputs}
        package["automation"].append({"id": f"example_{number}", "alias": f"Example {number}", "use_blueprint": use})
    return json.dumps(package)


def house(part):
    """One Home Assistant, one part of the tests."""
    import homeassistant.components.mqtt.trigger as mqtt_trigger
    from homeassistant.__main__ import main
    from homeassistant.util import yaml as yaml_util

    subscribers = {}

    def subscribe(hass, topic, callback, **kwargs):
        subscribers.setdefault(topic, []).append(callback)
        return lambda: subscribers[topic].remove(callback)

    mqtt_trigger.async_subscribe_internal = subscribe
    mqtt_trigger.TEST_SUBSCRIBERS = subscribers

    # The parts share one network. A Home Assistant that finds port 8123 taken starts in recovery mode, without the tests: any free port will do.
    bind = socket.socket.bind
    socket.socket.bind = lambda s, to: bind(s, (to[0], 0, *to[2:]) if isinstance(to, tuple) and to[1] == 8123 else to)

    os.environ["PART"] = part
    os.environ["ZHA"] = "1" if ZHA else ""
    config = pathlib.Path(tempfile.mkdtemp())
    (config / "configuration.yaml").write_text(for_zha(CONFIGURATION), encoding="utf-8")
    shutil.copytree(HERE / "custom_components", config / "custom_components")
    shutil.copytree(REPO / "homeassistant/packages", config / "packages")
    (config / "packages/examples.yaml").write_text(for_zha(examples()), encoding="utf-8")
    blueprint = BLUEPRINT.read_text(encoding="utf-8")
    if part in IMPORTED:
        blueprint = yaml_util.dump(yaml_util.parse_yaml(blueprint))
    (config / "blueprints/automation/bilresa").mkdir(parents=True)
    (config / "blueprints/automation/bilresa" / BLUEPRINT.name).write_text(blueprint, encoding="utf-8")
    sys.argv = ["hass", "-c", str(config)]
    main()
    return (config / "passed").exists()


def run(part):
    """One part in a process of its own: did it pass, and what it printed."""
    try:
        done = subprocess.run([sys.executable, __file__, "--one", part, *(["--zha"] if ZHA else [])], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=LIMIT)
        return done.returncode == 0, done.stdout.decode(errors="replace").splitlines()
    except subprocess.TimeoutExpired as late:
        return False, [*(late.stdout or b"").decode(errors="replace").splitlines(), f"stopped after {LIMIT} seconds"]


arguments = [argument for argument in sys.argv[1:] if argument != "--zha"]
if len(arguments) == 2 and arguments[0] == "--one":
    sys.exit(0 if house(arguments[1]) else 1)

parts = arguments or PARTS
failed = 0
with ThreadPoolExecutor(min(len(parts), 2 * (os.cpu_count() or 1))) as pool:
    for part, (passed, lines) in zip(parts, pool.map(run, parts)):
        print(f"--- {part}", *[line for line in lines if line.startswith(("ok ", "FAIL "))], sep="\n", flush=True)
        if not passed:
            failed += 1
            print(f"--- {part}: Home Assistant log", *lines[-60:], sep="\n", flush=True)
print(f"\n{len(parts)} parts, {failed} failed")
sys.exit(1 if failed else 0)
