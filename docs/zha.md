# On ZHA

> [!IMPORTANT]
> **One user has unlocked all three channels on a real ZHA**, with a SONOFF ZBDongle-E on EmberZNet 9.1.1. It is the only report so far. We do not have a ZHA network at home: this is a direct port of the Zigbee2MQTT version, which we used on a real remote, and our own tests run the real Home Assistant and the real ZHA with a simulated coordinator and a simulated remote.
>
> Can you try it too? **[Tell us how it went](https://github.com/minimalistikz-FF/ikea-bilresa-zigbee/issues/new?template=compatibility.yml), also if it failed.**

ZHA already receives the wheel, but not everything you need. The integration *IKEA BILRESA for ZHA* adds what is missing:

- **The channel.** ZHA drops the group of each message, and the group is what tells the three channels apart. The integration sends an event with the channel in it.
- **The unlock of channels 2 and 3, without a bulb.** Your coordinator plays the bulb, as in Zigbee2MQTT.
- **A wheel that does not freeze** after three seconds of turning, with [more room in the coordinator](wheel-freezes.md). With EmberZNet 8.2.2 that is about 8 seconds without a break.
- **No first turn lost** after a restart: it listens to the three groups from the start.
- **No jumps back and forth when the signal is weak**: a level that arrives after a newer one [is left out](wheel-freezes.md#or-is-it-the-signal).

It does not write to the ZHA database.

## What you need

- An IKEA BILRESA with the scroll wheel (E2490), **paired with ZHA**: [here is how](#pair-the-remote).
- **Home Assistant 2026.12** or later.
- To unlock the channels, a **Silicon Labs coordinator with EmberZNet 8.2.2**, which we measured on Zigbee2MQTT, **or 9.1.1**, which worked for one user on ZHA: [firmware and models](compatibility.md#the-firmware-of-the-coordinator). ZHA shows the version in the page of the coordinator, under *Firmware*. With another coordinator the integration can only tell apart channels that are already unlocked.

Make a backup of Home Assistant first.

One ZHA user [reports](https://github.com/zigpy/zha-device-handlers/issues/4647) that the remote could only be bound to a real light when the network was on radio channel 11, 15, 20 or 25. We have not checked it. On another channel the integration warns you, and you can try anyway: do not change the channel of your network just for this.

## Pair the remote

Already in ZHA? Skip this part: the reset makes you [unlock the channels](#unlock) again.

The small button is in the battery compartment. Stay near the coordinator and away from other Zigbee devices.

1. In ZHA choose **Add device** first, and leave that page open: it has to be searching before the remote is.
2. **Hold the small button for about 10 seconds.** The LEDs blink red. Let go when they pulse amber: the remote is reset, and in Matter mode.
3. **Press it 4 times quickly.** The first LED blinks amber. This alone does not pair the remote.
4. **Press it 8 times quickly.** The LEDs go off, and that is the moment the remote starts to look for a network. There is no other sign.
5. Wait until ZHA shows the remote. If it does not, start again from the reset.

Never press the small button just once: the remote goes back to Matter. [More about the two modes](matter-to-zigbee.md), and [what to do if it does not pair](troubleshooting.md#the-remote-does-not-pair).

## Install

1. In HACS open the menu at the top right, *Custom repositories*, and add `https://github.com/minimalistikz-FF/ikea-bilresa-zigbee` as an *Integration*. Then download *IKEA BILRESA for ZHA*. Without HACS, copy [the folder `bilresa_zha`](../custom_components/bilresa_zha) to `custom_components` in your configuration folder.
2. Restart Home Assistant.
3. In *Settings → Devices & services → Add integration* choose **IKEA BILRESA for ZHA**. ZHA restarts once, and your Zigbee devices are unavailable for a few seconds.

## Unlock

The small button is in the battery compartment. The instructions appear in a notification of Home Assistant, and change as you go on: keep it open.

> [!WARNING]
> Keep the remote away from every other mains-powered Zigbee device while you do this: relays, plugs, distribution boards with modules inside. One of them can answer in place of the coordinator. It happened to us: a relay ended up on channel 1 and switched at every click. If something that is not yours to switch reacts to the remote, [take it out](troubleshooting.md#another-device-switches-with-the-remote) before you use the remote again.

1. In *Developer tools → Actions* run **IKEA BILRESA for ZHA: Unlock the channels**. It listens for 20 minutes.
2. **Click the wheel once.** The notification has to say that the remote is online. If it does not, take the batteries out for 10 seconds and try again.
3. **Channel 1.** Hold the remote against the coordinator and press the small button **4 times** quickly. The first LED blinks amber, and stops when the channel is bound.
4. **Channel 2.** Press the small button **4 times** again and then, within 5 seconds, the front button **once**: now the second LED blinks. Hold the remote against the coordinator until it stops.
5. **Channel 3.** The same, but press the front button until the **third** LED blinks, always within 5 seconds. It usually takes two presses; for one user one was enough.

After channel 1, and at the end, the notification looks like this. The pictures are from Miguel, the first to tell us that it works on a real ZHA:

<p align="center">
  <img src="images/zha-channel-1.png" width="400" alt="Notification of Home Assistant: channel 1 unlocked. For channel 2, press the small button 4 times again, then the front button once within 5 seconds, so that the second LED blinks. Hold it against the coordinator until it stops.">
  <img src="images/zha-all-done.png" width="400" alt="Notification of Home Assistant: channel 3 unlocked. All done: the button on the front now switches channel.">
</p>

If something goes wrong, [most of the answers](troubleshooting.md#the-channels-do-not-unlock) are the same as for Zigbee2MQTT.

## Use it

[![Import the blueprint for ZHA into Home Assistant](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fminimalistikz-FF%2Fikea-bilresa-zigbee%2Fblob%2Fmain%2Fhomeassistant%2Fblueprints%2Fbilresa_three_channels_zha.yaml)

It is the same blueprint as for Zigbee2MQTT, and [its guide](home-assistant.md#the-blueprint) holds here too, examples included. The only difference: you choose the remote from a list instead of writing an MQTT topic.

For an automation of your own, listen to the event `bilresa_zha_event`. For example, a click on channel 2:

```yaml
triggers:
  - trigger: event
    event_type: bilresa_zha_event
    event_data:
      channel: 2
conditions:
  - "{{ trigger.event.data.action in ['on', 'off'] }}"
actions:
  - action: scene.turn_on
    target:
      entity_id: scene.evening
```

With more than one remote, add its `device_id` too. In *Developer tools → Events* you can listen to `bilresa_zha_event` and see what arrives:

| In the event | What it says |
| --- | --- |
| `action` | `brightness_move_to_level`, `on`, `off`, `on_double`, `off_double`: [the same words as Zigbee2MQTT](home-assistant.md#what-the-remote-sends) |
| `channel` | 1, 2 or 3; not there for two and three clicks |
| `action_group` | 21658, 21659 or 21660 |
| `action_level` | the level of the wheel, from 1 to 255 |
| `device_id`, `device_ieee` | which remote |

## Is it safe?

The unlock only answers BILRESA remotes already paired with your ZHA, only while it is listening, and puts the radio back as it was when it ends. The bigger table for group messages is asked for every time ZHA starts, and is not stored in the coordinator.

The integration relies on internal parts of ZHA and of its driver, which an update can change. If something in your Zigbee network looks wrong, delete the integration and restart Home Assistant: everything goes back to how it was.

## If it does not work

Turn on the log, try again, and [open an issue](https://github.com/minimalistikz-FF/ikea-bilresa-zigbee/issues) with what it says, your coordinator and its firmware:

```yaml
logger:
  logs:
    custom_components.bilresa_zha: debug
```

It contains the name of the remote and some network details, so read it before you publish it.
