# Is this the right way for you?

| | You need | Channels 2 and 3 | Good to know |
| --- | --- | --- | --- |
| **This project** | Silicon Labs coordinator with EmberZNet 8.2.2 | yes | no light stays tied to the remote |
| [A real Touchlink light](https://www.zigbee2mqtt.io/devices/E2490.html#touchlink) | a light with Touchlink, already on the same Zigbee network and within reach | yes | the simplest way if you have one; that light then obeys the remote until you take it out of the groups |
| [DieserMerlin's integration](https://github.com/DieserMerlin/BILRESA-Zigbee-HA) | Zigbee2MQTT, HACS | not needed: three clicks change mode, in software. It can also follow the real channels | a panel to assign actions, much richer than our blueprint |
| [kenwer's blueprint](https://github.com/kenwer/ha-e2490-bilresa-blueprint) | Zigbee2MQTT, or ZHA for brightness only | not used: two clicks change what the wheel controls | also colour temperature and hue |
| [An ESP32-C6 board that plays the light](https://github.com/tdamsma/ikea-bilresa-e2490#touchlink-to-a-non-ikea-target-works) | the board, and firmware to build | yes, but outside Zigbee2MQTT: the remote makes a small network of its own | tdamsma did it, and explains it step by step |
| Matter over Thread | a Thread border router and a Matter controller | yes, from the start | the official way, with firmware updates; [tdamsma measured it in detail](https://github.com/tdamsma/ikea-bilresa-e2490) |

As far as we know, nobody else has unlocked the channels with the coordinator alone. If you know of someone, [open an issue](https://github.com/minimalistikz-FF/ikea-bilresa-zigbee/issues) and we will link them here.
