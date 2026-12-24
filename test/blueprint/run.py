"""Runs the blueprint and the package in a real, throwaway Home Assistant with a fake remote, light, cover and media player. No network, no MQTT broker.

    docker run --rm --init --network none -v "$PWD:/w:ro" --entrypoint python3 ghcr.io/home-assistant/home-assistant:stable /w/test/blueprint/run.py

The parts (light, ends, cover, others) run at the same time, each in its own Home Assistant. To run only some of them, add their names.
"""
from concurrent.futures import ThreadPoolExecutor
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile

PARTS = ["light", "ends", "cover", "others"]
LIMIT = 150  # seconds for each part
HERE = pathlib.Path(__file__).parent
REPO = HERE.parent.parent

CONFIGURATION = """
homeassistant: {name: Test, unit_system: metric, time_zone: UTC, latitude: 0, longitude: 0, elevation: 0, packages: !include_dir_named packages}
logger: {default: warning}
fake_home:
light: [{platform: fake_home}]
cover: [{platform: fake_home}]
media_player: [{platform: fake_home}]
input_text: {remote: {name: Remote, initial: ""}}
input_number: {clicks: {name: Clicks, min: 0, max: 9, step: 1, initial: 0}}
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
"""


def house(part):
    """One Home Assistant, one part of the tests."""
    import homeassistant.components.mqtt.trigger as mqtt_trigger
    from homeassistant.__main__ import main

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
    config = pathlib.Path(tempfile.mkdtemp())
    (config / "configuration.yaml").write_text(CONFIGURATION, encoding="utf-8")
    shutil.copytree(HERE / "custom_components", config / "custom_components")
    shutil.copytree(REPO / "homeassistant/packages", config / "packages")
    (config / "blueprints/automation/bilresa").mkdir(parents=True)
    shutil.copy(REPO / "homeassistant/blueprints/bilresa_three_channels.yaml", config / "blueprints/automation/bilresa/")
    sys.argv = ["hass", "-c", str(config)]
    main()
    return (config / "passed").exists()


def run(part):
    """One part in a process of its own: did it pass, and what it printed."""
    try:
        done = subprocess.run([sys.executable, __file__, "--one", part], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=LIMIT)
        return done.returncode == 0, done.stdout.decode(errors="replace").splitlines()
    except subprocess.TimeoutExpired as late:
        return False, [*(late.stdout or b"").decode(errors="replace").splitlines(), f"stopped after {LIMIT} seconds"]


if len(sys.argv) == 3 and sys.argv[1] == "--one":
    sys.exit(0 if house(sys.argv[2]) else 1)

parts = sys.argv[1:] or PARTS
failed = 0
with ThreadPoolExecutor(len(parts)) as pool:
    for part, (passed, lines) in zip(parts, pool.map(run, parts)):
        print(f"--- {part}", *[line for line in lines if line.startswith(("ok ", "FAIL "))], sep="\n", flush=True)
        if not passed:
            failed += 1
            print(f"--- {part}: Home Assistant log", *lines[-60:], sep="\n", flush=True)
print(f"\n{len(parts)} parts, {failed} failed")
sys.exit(1 if failed else 0)
