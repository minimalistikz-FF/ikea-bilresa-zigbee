<h1 align="center">IKEA BILRESA on Zigbee:<br>three channels, no bulb</h1>

<p align="center">
  On Zigbee, channels 2 and 3 of this remote stay locked until it meets a Touchlink bulb.<br>
  <b>Here your Zigbee stick plays the bulb.</b>
</p>

<p align="center">
  <a href="https://minimalistikz-ff.github.io/ikea-bilresa-zigbee/"><img src="docs/images/hero.svg" width="880" alt="Channels 2 and 3 are locked. The remote touches the Zigbee stick, its three LEDs light up one after the other, and a lamp, a blind and a speaker start to work."></a>
</p>

<p align="center">
  <a href="docs/unlock.md"><img src="docs/images/button-unlock.svg" height="46" alt="Unlock yours"></a>&nbsp;
  <a href="https://minimalistikz-ff.github.io/ikea-bilresa-zigbee/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/button-try-dark.svg"><img src="docs/images/button-try-light.svg" height="46" alt="Try the wheel"></picture></a>&nbsp;
  <a href="https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fminimalistikz-FF%2Fikea-bilresa-zigbee%2Fblob%2Fmain%2Fhomeassistant%2Fblueprints%2Fbilresa_three_channels.yaml"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/button-blueprint-dark.svg"><img src="docs/images/button-blueprint-light.svg" height="46" alt="Import the blueprint into Home Assistant"></picture></a>
</p>

<p align="center">
  If it saves you a bulb, a ⭐ helps others find it.<br>
  <sub>Made by <a href="https://www.zornetta.com">www.zornetta.com</a></sub>
</p>

## What you need

- **An IKEA BILRESA with the scroll wheel** (E2490). Still on Matter? [Move it to Zigbee first](docs/matter-to-zigbee.md).
- **Zigbee2MQTT and a Silicon Labs stick** with EmberZNet 8.2.2. [Does it work with yours?](docs/compatibility.md)
- **On ZHA?** 🧪 There is a version for you, and one user has unlocked all three channels with it: [start here](docs/zha.md) instead of the three steps below.
- **Home Assistant**, only if you want the ready-made blueprint.

No Touchlink bulb to borrow, and no IKEA hub.

## Three steps

**1. Load one file.** In Zigbee2MQTT open *Settings → Dev console → External Extensions*, create an extension, paste [bilresa-unlock.js](extension/bilresa-unlock.js) and save. If the page is not there, [turn on external JavaScript first](docs/unlock.md#load-the-extension).

**2. Hold the remote against the stick.** Press the small button in the battery compartment 4 times and wait until the LED stops blinking. Once for each channel, and you choose the channel with the front button. [Every press, one by one](docs/unlock.md#unlock)

<p align="center">
  <a href="docs/unlock.md">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="docs/images/unlock-dark.svg">
      <img src="docs/images/unlock-light.svg" width="760" alt="1: click the wheel, the click shows up on the computer. 2: press the small button 4 times and hold the remote against the stick, the first LED blinks. 3: 4 times, then within 5 seconds the front button once, second LED. 4: 4 times, then the front button until the third LED blinks, one or two presses.">
    </picture>
  </a>
</p>

**3. Choose what each channel does.** [Import the blueprint](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fminimalistikz-FF%2Fikea-bilresa-zigbee%2Fblob%2Fmain%2Fhomeassistant%2Fblueprints%2Fbilresa_three_channels.yaml) and give each one a light, a cover, a media player or a thermostat, or any action you like. [The details](docs/home-assistant.md)

In our test the three channels took about two minutes.

## What you get

Each channel does what you want. These work as soon as you choose them:

| | Light | Cover | Media player | Thermostat |
| --- | --- | --- | --- | --- |
| **Turn the wheel** | brightness | position | volume | temperature |
| **Click** | on, off | open, close, stop | play, pause | nothing by itself |

For everything else, put your own actions on the wheel and on the click: the speed of a fan, the next track, a scene, a warmer white. [Here are five examples to copy](docs/home-assistant.md#examples).

- The wheel always starts from the real value, so nothing jumps when you change channel.
- Two and three clicks run your own actions too, the same on every channel.
- The wheel freezes after three seconds of turning? [That is a known limit of the coordinator, and here is the fix](docs/wheel-freezes.md).
- It answers late, or goes back for an instant? [The signal is weak: this helps](docs/wheel-freezes.md#or-is-it-the-signal).

## Tested, and not

[![Tests](https://github.com/minimalistikz-FF/ikea-bilresa-zigbee/actions/workflows/tests.yml/badge.svg)](https://github.com/minimalistikz-FF/ikea-bilresa-zigbee/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/minimalistikz-FF/ikea-bilresa-zigbee)](https://github.com/minimalistikz-FF/ikea-bilresa-zigbee/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

✅ Unlocked on a real E2490 (firmware 1.8.5) with a SONOFF Dongle Plus V2 on EmberZNet 8.2.2 and Zigbee2MQTT 2.14.4.<br>
🧪 After that the extension was translated and got clearer messages, with the same timings, radio filters and answers. In this form it has only passed its automatic tests: the real Zigbee2MQTT, with a simulated stick and a simulated remote.<br>
🧪 The blueprint has passed its own, in Home Assistant 2024.10 and in the current version, with a simulated remote.<br>
🧪 **[The version for ZHA](docs/zha.md) has unlocked all three channels for one user**, with a SONOFF ZBDongle-E on EmberZNet 9.1.1. It is a direct port of what we tested. We have no ZHA at home: our own tests run the real Home Assistant and ZHA, with a simulated stick and a simulated remote.<br>
❌ The unlock does not work with EmberZNet 7.4.4 or with Texas Instruments sticks.<br>
❔ Anything else has not been tried yet. **[Tell us about yours](https://github.com/minimalistikz-FF/ikea-bilresa-zigbee/issues/new?template=compatibility.yml), also if it failed.**

**Is it safe?** The extension only answers BILRESA remotes already paired with your Zigbee2MQTT, and puts the radio back as it was when it ends. It is still code that runs in your home: it is one file, [read it](extension/bilresa-unlock.js) before you save it.

## Read more

| | |
| --- | --- |
| [How it works](docs/how-it-works.md) | the real exchange between remote and stick, second by second |
| [Problems and solutions](docs/troubleshooting.md) | from "it does not pair" to "it unlocks the wrong channel" |
| [On ZHA](docs/zha.md) | the same three channels without Zigbee2MQTT |
| [In Home Assistant](docs/home-assistant.md) | the blueprint, your own actions with examples, what the remote sends |
| [Compatibility](docs/compatibility.md) | what works, what does not, what nobody has tried |
| [Other ways](docs/other-ways.md) | a real bulb, other projects, Matter: when they suit you better |

## New here, and found by others

**New, as far as we know:** the coordinator you already have plays the light and unlocks the channels, with no bulb and no extra board. On 24 December 2026 we looked for anyone who had done it before, in more than 350 GitHub repositories that name this remote, in the Zigbee2MQTT documentation and in the Home Assistant forum, and found nobody. Do you know of someone? [Tell us](https://github.com/minimalistikz-FF/ikea-bilresa-zigbee/issues), and we will link them here.

**Found by others,** and this project builds on it:

- the Zigbee mode of the remote: [u/Remarkable-Loquat-38](https://www.reddit.com/r/tradfri/comments/1plqavn/bilresa_on_zigbee/)
- how a bulb unlocks the channels, and the group of each one: [andrei-lazarov](https://github.com/Koenkk/zigbee2mqtt.io/pull/5039), in the [E2490 page of Zigbee2MQTT](https://www.zigbee2mqtt.io/devices/E2490.html)
- why Touchlink messages get lost in the coordinator, and which firmware lets them through: [2000one](https://github.com/Koenkk/zigbee-herdsman/issues/1968)
- that firmware, and the `ember` driver of Zigbee2MQTT: [Nerivec](https://github.com/Nerivec/silabs-firmware-builder)
- a board that plays the light, with every attempt written down, the failed ones too: [tdamsma](https://github.com/tdamsma/ikea-bilresa-e2490)
- the first try on a real ZHA, and that channel 3 can take one press instead of two: Miguel, thank you
- more measurements, and code in the open: [DieserMerlin](https://github.com/DieserMerlin/BILRESA-Zigbee-HA) and [kenwer](https://github.com/kenwer/ha-e2490-bilresa-blueprint)

The code, the texts and the drawings here were made for this project. [Other blueprints and integrations](docs/other-ways.md) for this remote may suit you better than ours.

[MIT license](LICENSE). Not affiliated with or endorsed by IKEA, which is a trademark of Inter IKEA Systems B.V. The Zigbee mode of this remote is unofficial and a future firmware could remove it. You use all of this at your own risk.
