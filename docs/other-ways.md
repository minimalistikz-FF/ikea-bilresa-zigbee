# Is this the right way for you?

| | You need | Channels 2 and 3 | Good to know |
| --- | --- | --- | --- |
| **This project** | Silicon Labs coordinator with EmberZNet 8.2.2, on Zigbee2MQTT; [on ZHA](zha.md) one user has done it, with 9.1.1 | yes | no light stays tied to the remote |
| [A real Touchlink light](https://www.zigbee2mqtt.io/devices/E2490.html#touchlink) | a light with Touchlink, already on the same Zigbee network and within reach | yes | the simplest way if you have one; that light then obeys the remote until you take it out of the groups. [louwii did it with three bulbs](https://blog.louwii.com/post/2026/10/ikea-bilresa-scroll-wheel-version-with-z2m-zigbee/) |
| [DieserMerlin's integration](https://github.com/DieserMerlin/BILRESA-Zigbee-HA) | Zigbee2MQTT, HACS | not needed: three clicks change mode, in software. It can also follow the real channels | a panel to assign actions, richer than our blueprint |
| [kenwer's blueprint](https://github.com/kenwer/ha-e2490-bilresa-blueprint) | Zigbee2MQTT, or ZHA for brightness only | not used: two clicks change what the wheel controls | also colour temperature and hue |
| [helmerj's blueprint](https://gist.github.com/helmerj/a317636fbfc735da015c1b96acd478d8) | Zigbee2MQTT, with the channels already unlocked | yes, each with its own devices | lights, switches and fans; two and three clicks can step a light through its colours |
| [An ESP32-C6 board that plays the light](https://github.com/tdamsma/ikea-bilresa-e2490#touchlink-to-a-non-ikea-target-works) | the board, and firmware to build | yes, but outside Zigbee2MQTT: the remote makes a small network of its own | tdamsma did it, and explains it step by step |
| Matter over Thread | a Thread border router and a Matter controller | yes, from the start | the official way, with firmware updates; [tdamsma measured it in detail](https://github.com/tdamsma/ikea-bilresa-e2490) |

## Has anyone else done it with the coordinator alone?

Not that we know. On 24 December 2026 we looked in more than 350 GitHub repositories that name this remote, in the Zigbee2MQTT documentation and in the Home Assistant forum. We could not search Reddit.

tdamsma tried with an ESP32-C6 as the coordinator and a remote that was on no network, and [explains why that cannot work](https://github.com/tdamsma/esp32c6-zigbee-probe/blob/main/TOUCHLINK-INVESTIGATION.md#step-2-why-the-coordinator-role-is-wrong): such a remote wants to take the light into a network of its own, and a coordinator cannot leave its network. Here the remote is already on the network of the coordinator, so nobody has to move: [how it works](how-it-works.md).

If you know of someone else, [open an issue](https://github.com/minimalistikz-FF/ikea-bilresa-zigbee/issues) and we will link them here.
