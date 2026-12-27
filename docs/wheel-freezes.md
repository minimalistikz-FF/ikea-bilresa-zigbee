# The wheel freezes: why, and the fix

Two annoyances have nothing to do with the channels, and you meet them with a locked remote too:

- You turn the wheel for more than about three seconds and it stops working. It comes back after 6 to 9 seconds.
- After every restart of Zigbee2MQTT, the first click or the first turn of each channel does nothing.

## Why

**The coordinator runs out of memory for group messages.** The wheel sends them to a group, one every 0.28 seconds at most. The coordinator remembers each one for about ten seconds, so as not to take the copies that go round the network for new messages. With the default settings it accepts 9. The tenth is dropped, and so are the following ones until the oldest expire.

When the messages get through again, the first one brings together all the notches lost in the meantime. Our [blueprint](home-assistant.md) recognises it and starts again from the real value. In an automation of your own it looks like a sudden jump.

**The first message of a group is lost.** Zigbee2MQTT starts listening to a group when it notices somebody using it. The message that made it notice does not get through.

## The fix

**On ZHA** [the integration](zha.md) does it by itself. What follows is for Zigbee2MQTT.

[`extras/bilresa-wheel-tuning.js`](../extras/bilresa-wheel-tuning.js) asks the coordinator for more room, and listens to the three groups from the start.

| | Room for incoming group messages | Non-stop turning before losing any |
| --- | --- | --- |
| Default | 9 | about 2.5 s |
| With the fix, EmberZNet 7.4.4 | 15 | about 4 s |
| With the fix, EmberZNet 8.2.2 | 30 | about 8 s |

The room is measured, the seconds are calculated. The whole scale, from the lowest level to the highest, is 18 notches.

The room can only be changed right after the coordinator restarts, before the network is up. An external extension starts too late, so this file is loaded by Node, together with Zigbee2MQTT.

### Docker

1. Put `bilresa-wheel-tuning.js` in a folder next to your `docker-compose.yml`, for example `preload`.
2. Add the two marked lines and recreate the container:

   ```yaml
   services:
     zigbee2mqtt:
       image: ghcr.io/koenkk/zigbee2mqtt
       volumes:
         - ./data:/app/data
         - ./preload:/preload:ro # this one
       environment:
         NODE_OPTIONS: --require=/preload/bilresa-wheel-tuning.js # and this one
   ```

3. Look at the output of the container, `docker logs zigbee2mqtt`. It should say:

   ```text
   bilresa-wheel-tuning: room for 30 group messages, 30 of them for incoming ones
   bilresa-wheel-tuning: listening to groups 21658, 21659, 21660
   ```

To undo it, remove the two lines and recreate the container. Nothing is stored in the coordinator.

The file changes two functions of the driver in memory. If an update of Zigbee2MQTT changes them, it writes `failed` in the output and Zigbee2MQTT starts anyway, without the fix.

### Home Assistant app and other installations

The Zigbee2MQTT app for Home Assistant has no option for `NODE_OPTIONS`, so the fix cannot be used there. Turning the wheel in shorter strokes avoids the problem.

Without Docker, the same variable can go in the service that starts Zigbee2MQTT. We have not tried it.

## Or is it the signal?

If the wheel answers late, and several steps at a time, the signal is probably weak. The remote sends a message every 0.28 seconds at most: when three or four arrive together, they have been held up on the way. At our home it happens with a remote whose link quality is about 45. The other one, at about 150, is fine.

More room in the coordinator does not help here. A better signal does: bring the coordinator closer, or move it away from the computer with a USB extension cable. A mains-powered Zigbee device halfway can repeat the messages, but it has a table of its own, which this fix cannot make bigger: the wheel may freeze again. We have not measured that.

**Old messages that arrive late.** With a weak signal an old message can also arrive after a newer one. The wheel sends the level it has reached, so the old one looks like a turn back and forth, and the light follows it. [`extras/bilresa-late-messages.js`](../extras/bilresa-late-messages.js) leaves it out. Nothing is lost, because the newer level already contains those notches. Paste it in the *External Extensions* of Zigbee2MQTT, [as you did with the first one](unlock.md#load-the-extension). On ZHA the integration does it by itself.

It also tells you whether the signal is the problem. After a turn where something went wrong there is a line like this in the log of Zigbee2MQTT, with the link quality at the end:

```text
BILRESA in order: Bedroom Remote: 8 messages, 7 had been waiting, 1 came late, 0 never came, signal from 48 to 56
```

The extension has passed its automatic tests in the real Zigbee2MQTT, with simulated messages. The same filter has been at work at our home since 27 December 2026.

## Is it really the table?

Once an hour Zigbee2MQTT writes a line in its log that starts with `[NCP COUNTERS]`. The 34th number counts the group messages dropped in the last hour because the table was full (`BROADCAST_TABLE_FULL`). If it grows when you use the wheel, this is your problem.
