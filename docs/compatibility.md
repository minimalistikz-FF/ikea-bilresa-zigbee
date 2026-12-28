# Compatibility

| Remote | Coordinator | EmberZNet | Software | Result | Source |
| --- | --- | --- | --- | --- | --- |
| E2490, 1.8.5 | SONOFF Dongle Plus V2 (ZBDongle-E) | 8.2.2 | Zigbee2MQTT 2.14.4 | ✅ all three channels | measured |
| E2490, 1.8.5 | SONOFF Dongle Plus V2 (ZBDongle-E) | 7.4.4 | Zigbee2MQTT 2.14.4 | ❌ found, never bound | measured |
| E2490, firmware not known | SONOFF ZBDongle-E | 9.1.1 | [ZHA](zha.md), Home Assistant 2026.12.2 (Container) | ✅ all three channels | reported by one user |

*Measured* is by us, with the extension as we first wrote it. The one here is its translation, with clearer messages and the same timings, radio filters and answers. So far it has only passed its automatic tests: the real Zigbee2MQTT, with a simulated coordinator and a simulated remote.

**Your setup is missing? [Report it](https://github.com/minimalistikz-FF/ikea-bilresa-zigbee/issues/new?template=compatibility.yml), also if it failed.** It takes a minute and tells the next person whether to try.

## The firmware of the coordinator

Two versions have worked so far:

- **EmberZNet 8.2.2**, the one we measured, on Zigbee2MQTT: here is [the build by Nerivec](https://github.com/Nerivec/silabs-firmware-builder/releases/tag/v2025.6.2-update1), with a file for each model.
- **EmberZNet 9.1.1**, reported by one user, on ZHA: the official SONOFF build for the ZBDongle-E. Nobody has tried it on Zigbee2MQTT.

Before [updating the coordinator](https://www.zigbee2mqtt.io/guide/adapters/emberznet.html#firmware-flashing), make a backup of Zigbee2MQTT or of ZHA.

EmberZNet 7.4.4 does not work: the remote is found, but the messages it sends to the coordinator never reach the computer ([zigbee-herdsman #1968](https://github.com/Koenkk/zigbee-herdsman/issues/1968)).

## Nobody has tried yet

- other Silicon Labs coordinators, such as Home Assistant Connect ZBT-1 and ZBT-2 or SMLIGHT SLZB-06M: there is an 8.2.2 build for them too
- EmberZNet 9 on Zigbee2MQTT: 9.1.1 worked on ZHA, and [2000one](https://github.com/Koenkk/zigbee-herdsman/issues/1968) receives Touchlink answers with 9.1.2, so there is hope
- newer firmware on the remote (1.8.7, 1.9.15)
- whether the channels survive a change of batteries

## It cannot work

- with Texas Instruments coordinators (`zstack`, or ZNP in ZHA)

The extension talks to the `ember` driver of Zigbee2MQTT, the integration for ZHA to the same firmware through `bellows`. [Other ways to get there](other-ways.md)

## Home Assistant

Only the blueprint needs it. Automatic tests run it in Home Assistant 2024.10 and in the current version, with a simulated remote. The version for ZHA needs 2026.12.
