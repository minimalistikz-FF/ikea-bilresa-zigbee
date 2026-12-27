# Unlock the three channels

This page is for Zigbee2MQTT. On ZHA, [go here](zha.md).

The remote has to be in Zigbee2MQTT already. If it is still on Matter, [start here](matter-to-zigbee.md).

You also need a Silicon Labs coordinator with **EmberZNet 8.2.2**, the version we measured. Zigbee2MQTT shows yours in *Settings → About*, under *Coordinator*. [What works and what does not](compatibility.md)

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="images/unlock-dark.svg">
    <img src="images/unlock-light.svg" width="880" alt="1: click the wheel, the click shows up on the computer. 2: press the small button 4 times and hold the remote against the coordinator, the first LED blinks. 3: 4 times, then within 5 seconds the front button once, second LED. 4: 4 times, then the front button until the third LED blinks, one or two presses.">
  </picture>
</p>

## Load the extension

1. Zigbee2MQTT has to allow external JavaScript. In installations made since version 2.11.0 it is off: turn on *Settings → Settings → Advanced → Enable external JS*, or add this to `configuration.yaml`, and restart Zigbee2MQTT.

   ```yaml
   advanced:
     enable_external_js: true
   ```

2. Open *Settings → Dev console → External Extensions* and choose *Create new extension*. Call it `bilresa-unlock.js`, paste [the whole file](../extension/bilresa-unlock.js) (its page has a *Copy raw file* button) and save. It starts by itself and listens for 20 minutes.

## Unlock

The small button is in the battery compartment.

> [!WARNING]
> Keep the remote away from every other mains-powered Zigbee device while you do this: relays, plugs, distribution boards with modules inside. One of them can answer in place of the coordinator. It happened to us: a relay ended up on channel 1 and switched at every click. If something that is not yours to switch reacts to the remote, [take it out](troubleshooting.md#another-device-switches-with-the-remote) before you use the remote again.

1. **Click the wheel once.** The click must show up in Zigbee2MQTT. If it does not, take the batteries out for 10 seconds and try again.
2. **Channel 1.** Hold the remote against the coordinator and press the small button **4 times** quickly. The first LED blinks amber, and stops when the channel is bound.
3. **Channel 2.** Press the small button **4 times** again and then, within 5 seconds, the front button **once**: now the second LED blinks. Hold the remote against the coordinator until it stops.
4. **Channel 3.** The same, but press the front button until the **third** LED blinks, always within 5 seconds. It usually takes two presses; for one user one was enough.

That is all: the front button now switches channel. In our test the three channels took about two minutes.

Keep the *Logs* page open while you do it: the extension writes there what it sees and what to do next.

```text
BILRESA unlock: Remote found (-39 dBm). Hold it still until the LED stops blinking.
BILRESA unlock: Remote: channel 1 unlocked. For channel 2, press the small button 4 times ...
BILRESA unlock: Remote: channel 3 unlocked. All done: the button on the front now switches channel.
```

If you stop halfway and start it again, begin from channel 1 again. When you have finished you can remove the extension, or leave it: it sleeps until you call it.

## Other ways to start it and follow it

- From Zigbee2MQTT: *Settings → Dev console → MQTT*, topic `bilresa_unlock/start`, payload the number of minutes (1 to 30). `bilresa_unlock/stop` ends it early.
- From any MQTT client: `zigbee2mqtt/bilresa_unlock/start`, with your base topic. The instructions arrive on `zigbee2mqtt/bilresa_unlock`, the technical log on `zigbee2mqtt/bilresa_unlock/log`.
- From Home Assistant: [this package](../homeassistant/packages/bilresa_unlock.yaml) adds a script that starts it and shows the instructions in a notification.
- As a file: copy it to `external_extensions` in the data folder of Zigbee2MQTT and restart. Loaded this way it waits for the `start` message.

## If something goes wrong

| What happens | What to do |
| --- | --- |
| No click shows up in Zigbee2MQTT | Press firmly: a light press clicks without registering. If that is not enough, batteries out for 10 seconds. |
| `No remote was heard` | Hold the remote right against the coordinator and press the small button 4 times, quickly. |
| `did not come back to the network` | The remote was offline. Batteries out for 10 seconds, check that a click shows up, 4 presses again. |
| The first LED blinks again instead of the second | The front button came too late, and channel 1 was bound again. No harm done: 4 presses, then the front button at once. |
| A real light blinks | The remote found that one instead. Switch off the Touchlink lights nearby. |
| There is no *External Extensions* page | *Enable external JS* is off, or Zigbee2MQTT has not been restarted. |

More in [Problems and solutions](troubleshooting.md).

Next: [use it in Home Assistant](home-assistant.md).
