# Problems and solutions

Written for Zigbee2MQTT. On ZHA the remote behaves the same, and so do the messages of the unlock: [what changes](zha.md).

- [The remote does not pair](#the-remote-does-not-pair)
- [The extension does not start](#the-extension-does-not-start)
- [The channels do not unlock](#the-channels-do-not-unlock)
- [After the unlock](#after-the-unlock)
- [In Home Assistant](#in-home-assistant)
- [Ask for help](#ask-for-help)

## The small button

It is in the battery compartment and does different things depending on how you press it:

| Press | What it does |
| --- | --- |
| Hold for about 10 seconds | Resets the remote. Red LEDs; let go when they pulse amber. It is now in Matter mode |
| 4 times quickly | Touchlink, to bind a channel. One LED blinks amber |
| 8 times quickly, while in Touchlink | Looks for a Zigbee network. LEDs off, no other sign |
| Once | Back to Matter. If the remote is on Zigbee, avoid it |

## The remote does not pair

**It never appears in Zigbee2MQTT.** Start again from the reset: 10 seconds, 4 presses, 8 presses. All three are needed. Open *Permit join* only for the coordinator, stay close to it, and keep the remote away from other Zigbee devices: some routers get in the way ([Zigbee2MQTT](https://www.zigbee2mqtt.io/devices/E2490.html#pairing)). Others report that it can take several attempts and a few minutes.

**It gives up and goes back to Matter.** The firmware of the coordinator may be the reason. This is what we measured and what users report:

| EmberZNet | Pairing from scratch |
| --- | --- |
| 8.0.2 | works |
| 8.2.2 | works: measured on two remotes, on Zigbee2MQTT with a SONOFF ZBDongle-E |
| 9.0.0 | impossible |
| 9.1.1 | works: one user, on ZHA with a SONOFF ZBDongle-E |
| 9.1.2 | works |

8.0.2, 9.0.0 and 9.1.2 come from [the same report](https://github.com/Nerivec/silabs-firmware-builder/issues/102), with a way round the problem: pair with 8.0.2, then update the coordinator. For the unlock, [these versions have worked](compatibility.md#the-firmware-of-the-coordinator).

## The extension does not start

**There is no *External Extensions* page, or it says that it is disabled.** Turn on *Enable external JS* and restart Zigbee2MQTT. It is [off by default](https://www.zigbee2mqtt.io/advanced/more/external_extensions.html) in installations made since version 2.11.0.

**`this only works with a Silicon Labs coordinator and the "ember" driver`.** The extension cannot work with other coordinators. A Silicon Labs one needs `adapter: ember` in the `serial` section.

**`the coordinator refused to listen for remotes`** or **`is known not to work`.** The coordinator needs EmberZNet 8.2.2, or [another version that has worked](compatibility.md#the-firmware-of-the-coordinator). Yours is in *Settings → About*, under *Coordinator*.

**It loads and nothing happens.** If it was already there when Zigbee2MQTT started, it waits. Send `bilresa_unlock/start` from *Settings → Dev console → MQTT*, or save the extension again.

## Another device switches with the remote

During the unlock the remote can choose another mains-powered device nearby, a relay or a plug, instead of the coordinator. That device joins the group of the channel (21658, 21659 or 21660) and from then on follows every click.

- **Zigbee2MQTT:** in *Settings → Dev console → MQTT* send this to `zigbee2mqtt/NAME OF THE DEVICE/set`. It takes the device out of all its Zigbee groups, so add it back to the ones you made yourself:

  ```json
  {"command": {"cluster": "genGroups", "command": "removeAll", "payload": {}}}
  ```

- **ZHA:** open the device, *Manage Zigbee device → Clusters*, and send `remove_all` of the *Groups* cluster. We have not tried this one.

Then unlock the channel again, against the coordinator and away from that device.

## The channels do not unlock

The extension writes what it sees in the Zigbee2MQTT log and on the topic `zigbee2mqtt/bilresa_unlock`.

**`No remote was heard`.** Hold the remote right against the coordinator and press the small button 4 times, quickly: a pause between presses cancels the sequence. If the coordinator is behind furniture or in a metal box, a USB extension cable helps.

**`is too far away`.** Closer. Against the coordinator we measured −35 to −39 dBm; for channels 2 and 3 the extension waits for at least −60.

**`chose the light but did not come back to the network`.** The remote was asleep or offline, and the group got lost. Batteries out for 10 seconds, back in, click the wheel: when the click shows up in Zigbee2MQTT, press 4 times again.

**The LED of channel 1 blinks and you wanted another one.** After 4 presses our remote starts from the first LED. One user reports that one press was enough for channel 3, as if theirs started from the channel in use; we have not seen it and do not know why. In both cases, press the front button until the LED you want blinks. You have 5 seconds. If you are late, channel 1 is bound again, with no harm: try once more.

**The front button does not move the LED.** Channel 2 can be chosen only after channel 1, and channel 3 only after channel 2. With versions up to 1.3.0 channel 1 could look bound and not be, if the remote was not against the coordinator from the first press: update the file.

**You stopped halfway and started again.** Begin from channel 1. Every time the extension starts it answers the first request at once, so there is no time to choose another channel.

**A real light blinks instead.** A Touchlink light is nearby and the remote chose that one. If it is on the same Zigbee network, the channel is unlocked anyway, and the light now obeys the remote directly: to undo that, remove it from group 21658, 21659 or 21660. If it is on another network, nothing has happened: switch it off at the wall and try again.

**`the coordinator is still listening for remotes`.** The extension could not put the radio back. Restart Zigbee2MQTT: it starts again from its normal settings.

## After the unlock

**Every message still says `21658`.** Press the front button once and turn the wheel: the front button sends nothing by itself.

**The wheel stops after a few seconds, or the first gesture after a restart is ignored.** [Known, and it can be fixed](wheel-freezes.md).

**The light follows the wheel late, in jumps, or goes back for an instant.** The signal of the remote is weak: [what helps](wheel-freezes.md#or-is-it-the-signal).

**Some clicks are missing.** Press firmly. With a light press the button clicks and nothing is sent ([Zigbee2MQTT](https://www.zigbee2mqtt.io/devices/E2490.html#issues)).

**ZHA shows the battery at 0%, and the remote works.** One user saw it with rechargeable batteries; an hour before, Zigbee2MQTT gave 61% for the same ones. We do not know why. The same 0% is [reported for the BILRESA with two buttons](https://github.com/zigpy/zha-device-handlers/pull/4612), where two newly charged batteries brought it to 87%. The percentage [seems to be tuned for 1.5 V alkaline batteries](https://www.zigbee2mqtt.io/devices/E2490.html), so do not rely on it with rechargeable ones.

**You went back to Matter by mistake.** The remote has to be paired again from the reset, and the channels unlocked again.

## In Home Assistant

**The blueprint does nothing.** Check the topic: base topic, slash, name of the remote, with the same capital letters. The first turn after creating the automation only tells it where the wheel is. The text helper has to be there, and only for this remote.

**All the channels move the same thing.** The remote is still locked: look at `action_group` in the messages.

**A cover moves only when I stop turning.** That is on purpose: a motor does not like three new positions a second.

**One notch moves the cover more than 4%.** On purpose too: some motors get very short moves wrong. The shortest one is under *Fine tuning*.

**The light changes in steps.** Set a short fade under *Fine tuning*, and take it away if the light flashes.

**My own action runs many times.** While the wheel turns, it runs up to three times a second. Put the condition `{{ first }}` before it, and it runs once for each turn: [example](home-assistant.md#examples).

**A click takes half a second.** It is the remote: it waits to see whether there is a second click.

## Ask for help

[Open an issue](https://github.com/minimalistikz-FF/ikea-bilresa-zigbee/issues) with the versions of Zigbee2MQTT and EmberZNet, the coordinator, and what the log says from `BILRESA unlock` on.

The technical log on `zigbee2mqtt/bilresa_unlock/log` helps a lot. It contains the name of the remote and some network details, so read it before you publish it. Never publish `configuration.yaml` or `coordinator_backup.json`: they contain the key of your network.
