# From Matter to Zigbee

IKEA sells the BILRESA scroll wheel (E2490) as a Matter remote. It also has a Zigbee mode that IKEA does not document. This page takes it there.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="images/convert-dark.svg">
    <img src="images/convert-light.svg" width="880" alt="1: hold the small button for 10 seconds, red LEDs and then amber. 2: press it 4 times, the first LED blinks. 3: press it 8 times, the LEDs go off; never press it once. 4: the remote appears in Zigbee2MQTT.">
  </picture>
</p>

1. Open the battery compartment: there is a small button inside. Stay near the coordinator and away from other Zigbee devices.
2. **Hold it for about 10 seconds.** The LEDs blink red. Let go when they pulse amber: the remote is reset, and in Matter mode.
3. In Zigbee2MQTT turn on *Permit join*. If you can choose, only for the coordinator.
4. **Press it 4 times quickly.** The first LED blinks amber.
5. **Press it 8 times quickly.** The LEDs go off. There is no other sign that it worked.
6. Wait until the remote appears in Zigbee2MQTT. It can take a few minutes, or a few attempts from point 2.

> [!WARNING]
> Never press the small button just once: the remote leaves Zigbee and goes back to Matter.

## Before you start

- **One or the other.** The remote is either on Matter or on Zigbee. The reset takes it out of its Matter home, and to go back you need its setup code.
- **No updates on Zigbee.** IKEA updates this remote only over Matter ([Zigbee2MQTT](https://www.zigbee2mqtt.io/devices/E2490.html#firmware)). Everything here was measured with firmware 1.8.5.
- **It could disappear.** The mode is unofficial, and a future firmware could remove it.

If the remote never appears, the firmware of the coordinator may be the reason: [which ones others report as good or bad](troubleshooting.md#the-remote-does-not-pair).

Next: [unlock the three channels](unlock.md).
