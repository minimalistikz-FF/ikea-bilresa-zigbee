# How it works

Everything marked *measured* comes from one BILRESA E2490 (firmware 1.8.5) and one SONOFF Dongle Plus V2 with EmberZNet 8.2.2, Zigbee2MQTT 2.14.4 and radio channel 25. The rest is linked to its source.

## Three channels, three groups

In Zigbee mode the remote sends its commands to a group: 21658 for channel 1, 21659 for channel 2, 21660 for channel 3. The groups are the same for every BILRESA and cannot be changed ([Zigbee2MQTT](https://www.zigbee2mqtt.io/devices/E2490.html#binding)).

The remote does not offer a channel until it has bound it once. Channel 2 can be chosen only after channel 1, and channel 3 only after channel 2 ([Zigbee2MQTT](https://www.zigbee2mqtt.io/devices/E2490.html#touchlink)). Until then the button on the front has nothing to switch to.

## What binding a channel means

The remote binds with Touchlink, a way for two Zigbee devices to talk at close range before being on the same network. Four presses of the small button and it starts asking: is there a light here?

What happens next depends on who is on which network ([Zigbee2MQTT](https://www.zigbee2mqtt.io/devices/E2490.html#touchlink)):

- The remote has no network: it takes the light with it, into a small network of its own.
- The remote has a network and the light is not on it: the light blinks, and that is all.
- Both are on the same network: the remote only has to tell the light which group to join.

The last case is the one the extension recreates: the coordinator says it is a light, already on this network, at address 0. Nobody has to move, so no network key travels either. There are no keys in this repository.

## The real exchange

*Measured*, channel 1, start to finish in four seconds:

```mermaid
sequenceDiagram
    participant R as BILRESA
    participant C as Coordinator,<br/>playing a light
    Note over R,C: Touchlink, outside the network
    R->>C: 12:19:52 Is there a light? (-39 dBm)
    C->>R: Yes: dimmable, already on your network, address 0
    R->>C: 12:19:53 Tell me more
    C->>R: One device, endpoint 1
    R->>C: 12:19:53 Identify yourself for 10 seconds
    Note over R,C: Zigbee, inside the network
    R->>C: 12:19:54 I am back (announce)
    R->>C: 12:19:55 Check-in
    R->>C: 12:19:55 Join group 21658
    C->>R: Done
    R->>C: 12:19:56 Identify, with an effect
```

The command that unlocks the channel is one ordinary Zigbee message, *Groups: add group*, with these three bytes: `9a 54 00`. The first two are 21658, the last one is an empty name.

| Channel | First scan | Bound | Bytes | Group |
| --- | --- | --- | --- | --- |
| 1 | 12:19:52 | 12:19:55 | `9a 54 00` | 21658 |
| 2 | 12:20:40 | 12:20:55 | `9b 54 00` | 21659 |
| 3 | 12:21:33 | 12:21:49 | `9c 54 00` | 21660 |

Two things worth knowing:

- **The remote has to be online.** If it is not on the network when it starts, it stops after *identify*: it blinks the light and never sends the group. The extension notices and says so.
- **Channels 2 and 3 take longer on purpose.** After four presses our remote starts from the first LED and scans every 2 seconds (one user saw theirs [start from the second](troubleshooting.md#the-channels-do-not-unlock), twice; we do not know why). An immediate answer would bind channel 1 again, so the extension stays silent for 5.5 seconds, the time to press the front button. It also stays silent while the signal is weaker than −60 dBm, that is, while the remote is not near the coordinator. Against the coordinator we measured −35 to −39 dBm.

## What the extension does to the coordinator

Normally the coordinator throws Touchlink messages away without telling the computer. For as long as it listens, the extension changes three settings, and at the end it puts them back:

| Setting | While listening | Afterwards |
| --- | --- | --- |
| Radio filter (`MAC_FILTER_LIST`) | `0x000a`, scans sent to everyone; for 5 seconds after each answer `0x002a`, messages sent to the coordinator | `0x0001`, nothing |
| Touchlink module (`ZLL_POLICY`) | 1, on | 0, off |
| Pass-through (`MAC_PASSTHROUGH_FLAGS`) | `0xd9` | 0 |

EmberZNet 8.2.2 accepts a single filter, which is why it has to alternate. The Touchlink module never gets the *target* bit: with it the coordinator would answer by itself, and could be talked into moving to another network.

Zigbee2MQTT keeps working normally in the meantime: the extension queues its commands together with the others.

If the remote receives the answer and does not choose the light, the extension introduces itself differently at the next scan: first as a Zigbee 3.0 light, then as an older Light Link one. With firmware 1.8.5 the first one was enough. Until version 1.3.0 there was a third way, with a free address in place of 0: a real remote chose it, but then sent the group of the channel to an address nobody has, so the channel never stuck.

## Why the firmware of the coordinator matters

*Measured:* with EmberZNet 7.4.4 the scans arrive, but the messages sent directly to the coordinator do not, so the remote is found and never bound. With 8.2.2 they arrive.

2000one met the same wall from the other side, scanning for lights with the coordinator, and found out that the driver never sets the radio filter Touchlink needs. The versions agree with ours: 7.4.4 and 8.0.2 no, 8.2.2 yes, and 9.1.2 yes ([zigbee-herdsman #1968](https://github.com/Koenkk/zigbee-herdsman/issues/1968)). We have not tried 8.0.2 or 9.1.2. One user reports that the unlock works with 9.1.1, on ZHA.

## What stays afterwards

- In the remote: three channels, and a front button that switches between them.
- In the coordinator and in Zigbee2MQTT: nothing. No group is created and no light is bound.

From then on each message carries `action_group`, and [Home Assistant can tell the channels apart](home-assistant.md).

## Tests

[`test/test-unlock.js`](../test/test-unlock.js) sends raw radio frames to the real driver code of Zigbee2MQTT and checks the answers byte by byte, with a fake remote and a fake coordinator that behaves like 8.2.2. With Docker:

```sh
docker run --rm --network none -v "$PWD:/w:ro" -e NODE_PATH=/app/node_modules --entrypoint node ghcr.io/koenkk/zigbee2mqtt:2.14.4 /w/test/test-unlock.js
```
