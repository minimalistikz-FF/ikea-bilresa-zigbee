# IKEA BILRESA on Zigbee: all three channels, no bulb

[![Tests](https://github.com/minimalistikz-FF/ikea-bilresa-zigbee/actions/workflows/tests.yml/badge.svg)](https://github.com/minimalistikz-FF/ikea-bilresa-zigbee/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/minimalistikz-FF/ikea-bilresa-zigbee)](https://github.com/minimalistikz-FF/ikea-bilresa-zigbee/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/hero-dark.svg">
    <img src="docs/images/hero-light.svg" width="880" alt="One remote with three channels: 1 a lamp, 2 a blind, 3 a speaker. The light bulb is crossed out, the Zigbee coordinator is ticked.">
  </picture>
</p>

The IKEA BILRESA scroll wheel (E2490) can control three things, one for each LED. On Zigbee it starts with one channel only, and the button on the front does nothing: channels 2 and 3 appear after the remote has been bound, up close, to a light.

**Here your Zigbee coordinator plays that light.** No Touchlink bulb to borrow, no IKEA hub, no extra hardware. In our test all three channels took about two minutes.

| What is inside | |
| --- | --- |
| [**Unlock extension**](extension/bilresa-unlock.js) | One file for Zigbee2MQTT. It answers the remote as a bulb would, tells you what to do at each step, then puts the radio back as it was. |
| [**Home Assistant blueprint**](docs/home-assistant.md) | A light, a cover or a media player on each channel. It always starts from the real value, so nothing jumps. |
| [**Wheel tuning**](docs/wheel-freezes.md) | Optional, for Docker. The wheel no longer freezes when you turn it for more than three seconds. |

**Contents:** [What you need](#what-you-need) · [1. Matter to Zigbee](#1-from-matter-to-zigbee) · [2. Unlock](#2-unlock-the-three-channels) · [3. Home Assistant](#3-use-it-in-home-assistant) · [Other ways](#is-this-the-right-way-for-you) · [Compatibility](#compatibility) · [Problems](#if-something-goes-wrong) · [How it works](#how-it-works)

## What you need

| | Tested with |
| --- | --- |
| BILRESA remote with scroll wheel, E2490 | firmware 1.8.5 |
| A Silicon Labs Zigbee coordinator that you can touch with the remote | SONOFF Dongle Plus V2 (ZBDongle-E, EFR32MG21) |
| **EmberZNet 8.2.2** on the coordinator | [build by Nerivec](https://github.com/Nerivec/silabs-firmware-builder/releases/tag/v2025.6.2-update1) |
| Zigbee2MQTT with the `ember` driver | 2.14.4 |
| Home Assistant, only for the blueprint | 2024.10 and 2026.12 |

This is the only setup tested so far. [Tell us about yours](#compatibility).

**EmberZNet 7.4.4 does not work.** The remote is found, but the messages it sends to the coordinator never reach the computer ([zigbee-herdsman #1968](https://github.com/Koenkk/zigbee-herdsman/issues/1968)). Zigbee2MQTT shows your version in *Settings → About*, under *Coordinator*. Before [updating the coordinator](https://www.zigbee2mqtt.io/guide/adapters/emberznet.html#firmware-flashing), make a backup of Zigbee2MQTT.

## 1. From Matter to Zigbee

*Is the remote already in Zigbee2MQTT? Go to [step 2](#2-unlock-the-three-channels).*

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/convert-dark.svg">
    <img src="docs/images/convert-light.svg" width="880" alt="1: hold the small button for 10 seconds, red LEDs and then amber. 2: press it 4 times, the first LED blinks. 3: press it 8 times, the LEDs go off; never press it once. 4: the remote appears in Zigbee2MQTT.">
  </picture>
</p>

1. Open the battery compartment: there is a small button inside. Stay near the coordinator and away from other Zigbee devices.
2. **Hold it for about 10 seconds.** The LEDs blink red. Let go when they pulse amber: the remote is reset, and in Matter mode.
3. In Zigbee2MQTT open *Permit join*, if you can only for the coordinator.
4. **Press it 4 times quickly.** The first LED blinks amber.
5. **Press it 8 times quickly.** The LEDs go off. There is no other sign that it worked.
6. Wait until the remote appears in Zigbee2MQTT. It can take a few minutes, or a few attempts from point 2.

> [!WARNING]
> Never press the small button just once: the remote leaves Zigbee and goes back to Matter.

IKEA does not document this mode. The remote is either on Matter or on Zigbee, and IKEA updates its firmware only over Matter. If it does not pair, see [the coordinator firmware that others report as good or bad](docs/troubleshooting.md#the-remote-does-not-pair).

## 2. Unlock the three channels

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/unlock-dark.svg">
    <img src="docs/images/unlock-light.svg" width="880" alt="1: click the wheel, the click shows up on the computer. 2: press the small button 4 times and hold the remote against the coordinator, the first LED blinks. 3: 4 times, then within 5 seconds the front button once, second LED. 4: 4 times, then the front button twice, third LED.">
  </picture>
</p>

**Load the extension**

1. Zigbee2MQTT has to allow external JavaScript. In installations made since version 2.11.0 it is off: turn on *Settings → Settings → Advanced → Enable external JS*, or add this to `configuration.yaml`, and restart Zigbee2MQTT.

   ```yaml
   advanced:
     enable_external_js: true
   ```

2. Open *Settings → Dev console → External Extensions* and choose *Create new extension*. Call it `bilresa-unlock.js`, paste [the whole file](extension/bilresa-unlock.js) (its page has a *Copy raw file* button) and save. It starts by itself and listens for 20 minutes.

**Unlock**

1. **Click the wheel once.** The click must show up in Zigbee2MQTT. If it does not, take the batteries out for 10 seconds and try again.
2. **Channel 1.** Hold the remote against the coordinator and press the small button **4 times** quickly. The first LED blinks amber, and stops when the channel is bound.
3. **Channel 2.** Press the small button **4 times** again and then, within 5 seconds, the front button **once**: now the second LED blinks. Hold the remote against the coordinator until it stops.
4. **Channel 3.** The same, with **two** presses of the front button: third LED.

That is all: the front button now switches channel.

Keep the *Logs* page open while you do it: the extension writes there what it sees and what to do next.

```text
BILRESA unlock: Living Room Remote found (-39 dBm). Hold it still until the LED stops blinking.
BILRESA unlock: Living Room Remote: channel 1 unlocked. For channel 2, press the small button 4 times again, ...
BILRESA unlock: Living Room Remote: channel 3 unlocked. All done: the button on the front now switches channel.
```

If you stop halfway and start it again, begin from channel 1 again. When you have finished you can remove the extension, or leave it: it sleeps until you call it.

<details>
<summary>Other ways to start it and follow it</summary>

- From Zigbee2MQTT: *Settings → Dev console → MQTT*, topic `bilresa_unlock/start`, payload the number of minutes (1 to 30). `bilresa_unlock/stop` ends it early.
- From any MQTT client: `zigbee2mqtt/bilresa_unlock/start`, with your base topic. The instructions arrive on `zigbee2mqtt/bilresa_unlock`, the technical log on `zigbee2mqtt/bilresa_unlock/log`.
- From Home Assistant: [this package](homeassistant/packages/bilresa_unlock.yaml) adds a script that starts it and shows the instructions in a notification.
- As a file: copy it to `external_extensions` in the data folder of Zigbee2MQTT and restart. Loaded this way it waits for the `start` message.

</details>

## 3. Use it in Home Assistant

[![Import the blueprint into Home Assistant](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fminimalistikz-FF%2Fikea-bilresa-zigbee%2Fblob%2Fmain%2Fhomeassistant%2Fblueprints%2Fbilresa_three_channels.yaml)

1. Create a text helper, one for each remote: *Settings → Devices & services → Helpers → Create helper → Text*.
2. Import the blueprint and create an automation from it. Fill in the MQTT topic (`zigbee2mqtt/` and the name of the remote), the helper, and a target for each channel you want to use.

| | Light | Cover | Media player |
| --- | --- | --- | --- |
| **Turn the wheel** | brightness | position, sent when the wheel stops | volume |
| **Click** | on, off | open, close, or stop if it is moving | play, pause |
| **Two or three clicks** | your own actions | your own actions | your own actions |

With a locked remote channel 1 works anyway. The messages of the remote, several remotes together and your own automations are in [docs/home-assistant.md](docs/home-assistant.md).

**Does the wheel seem to freeze after a few seconds?** The coordinator is dropping its messages. [Here is why, and the fix](docs/wheel-freezes.md).

## Is this the right way for you?

| | You need | Channels 2 and 3 | Good to know |
| --- | --- | --- | --- |
| **This project** | Silicon Labs coordinator with EmberZNet 8.2.2 | yes | no light stays tied to the remote |
| [A real Touchlink light](https://www.zigbee2mqtt.io/devices/E2490.html#touchlink) | a light with Touchlink, already on the same Zigbee network and within reach | yes | the simplest way if you have one; that light then obeys the remote until you take it out of the groups |
| [DieserMerlin's integration](https://github.com/DieserMerlin/BILRESA-Zigbee-HA) | Zigbee2MQTT, HACS | not needed: three clicks change mode, in software. It can also follow the real channels | a panel to assign actions, much richer than our blueprint |
| [kenwer's blueprint](https://github.com/kenwer/ha-e2490-bilresa-blueprint) | Zigbee2MQTT, or ZHA for brightness only | not used: two clicks change what the wheel controls | also colour temperature and hue |
| [An ESP32-C6 board that plays the light](https://github.com/tdamsma/ikea-bilresa-e2490#touchlink-to-a-non-ikea-target-works) | the board, and firmware to build | yes, but outside Zigbee2MQTT: the remote makes a small network of its own | tdamsma did it, and explains it step by step |
| Matter over Thread | a Thread border router and a Matter controller | yes, from the start | the official way, with firmware updates; [tdamsma measured it in detail](https://github.com/tdamsma/ikea-bilresa-e2490) |

As far as we know, nobody else has unlocked the channels with the coordinator alone. If you know of someone, [open an issue](https://github.com/minimalistikz-FF/ikea-bilresa-zigbee/issues) and we will link them here.

## Compatibility

| Remote | Coordinator | EmberZNet | Zigbee2MQTT | Result |
| --- | --- | --- | --- | --- |
| E2490, 1.8.5 | SONOFF Dongle Plus V2 (ZBDongle-E) | 8.2.2 | 2.14.4 | ✅ all three channels |
| E2490, 1.8.5 | SONOFF Dongle Plus V2 (ZBDongle-E) | 7.4.4 | 2.14.4 | ❌ found, never bound |

**Your setup is missing? [Report it](https://github.com/minimalistikz-FF/ikea-bilresa-zigbee/issues/new?template=compatibility.yml), also if it failed.** It takes a minute and tells the next person whether to try.

Not tried yet:

- other Silicon Labs coordinators, such as Home Assistant Connect ZBT-1 and ZBT-2 or SMLIGHT SLZB-06M: there is an 8.2.2 build for them too
- EmberZNet 9: [another user](https://github.com/Koenkk/zigbee-herdsman/issues/1968) receives Touchlink answers with 9.1.2, so there is hope
- newer firmware on the remote (1.8.7, 1.9.15)
- pairing from scratch with 8.2.2: our remotes were already paired
- whether the channels survive a change of batteries

It cannot work with Texas Instruments coordinators (`zstack`) or with ZHA: the extension talks to the `ember` driver of Zigbee2MQTT.

## If something goes wrong

| What happens | What to do |
| --- | --- |
| No click shows up in Zigbee2MQTT | Press firmly: a light press clicks without registering. If that is not enough, batteries out for 10 seconds. |
| `No remote was heard` | Hold the remote right against the coordinator and press the small button 4 times, quickly. |
| `did not come back to the network` | The remote was offline. Batteries out for 10 seconds, check that a click shows up, 4 presses again. |
| The first LED blinks again instead of the second | The front button came too late, and channel 1 was bound again. No harm done: 4 presses, then the front button at once. |
| A real light blinks | The remote found that one instead. Switch off the Touchlink lights nearby. |
| The pages of the extension are not there | `enable_external_js` is off, or Zigbee2MQTT has not been restarted. |

More in [docs/troubleshooting.md](docs/troubleshooting.md).

## How it works

To bind a channel the remote uses Touchlink, a short-range way for Zigbee devices to talk before being on the same network. It asks "is there a light here?" and picks one. If both are already on the same network, it rejoins and sends that light one ordinary command: "add yourself to group 21658". That is channel 1; 21659 and 21660 are channels 2 and 3. A channel becomes selectable once somebody has answered.

The extension makes the coordinator answer: "I am a dimmable light, already on your network, at address 0". It then accepts the group. Afterwards nothing is bound to anything: the remote simply believes it has found three lights, and sends each channel to its own group, which Zigbee2MQTT reports as `action_group`.

The whole exchange, second by second, is in [docs/how-it-works.md](docs/how-it-works.md).

**Is it safe?** It only answers BILRESA remotes already paired to your Zigbee2MQTT. It ignores resets and network changes, and never writes the network key in its log. It changes three radio settings of the coordinator while it listens and puts them back at the end. Still, an extension is code that runs inside your Zigbee2MQTT: read it before you save it. There are [tests](test) you can run too.

## Thanks

- u/Remarkable-Loquat-38, who [found the Zigbee mode](https://www.reddit.com/r/tradfri/comments/1plqavn/bilresa_on_zigbee/)
- whoever wrote the [E2490 page of Zigbee2MQTT](https://www.zigbee2mqtt.io/devices/E2490.html), where the groups and the Touchlink steps come from
- [tdamsma](https://github.com/tdamsma/ikea-bilresa-e2490), [DieserMerlin](https://github.com/DieserMerlin/BILRESA-Zigbee-HA) and [kenwer](https://github.com/kenwer/ha-e2490-bilresa-blueprint), for their measurements and their code in the open
- [Nerivec](https://github.com/Nerivec/silabs-firmware-builder), for the coordinator firmware and the `ember` driver

If it saved you a bulb, a ⭐ helps others find it.

## License

[MIT](LICENSE). Not affiliated with or endorsed by IKEA, which is a trademark of Inter IKEA Systems B.V. The Zigbee mode of this remote is unofficial and a future firmware could remove it. You use all of this at your own risk.
