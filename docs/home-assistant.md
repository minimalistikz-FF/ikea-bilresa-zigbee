# The remote in Home Assistant

- [The blueprint](#the-blueprint)
- [What the remote sends](#what-the-remote-sends)
- [Your own automations](#your-own-automations)
- [More than one remote](#more-than-one-remote)
- [Unlock from Home Assistant](#unlock-from-home-assistant)

## The blueprint

[![Import the blueprint into Home Assistant](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fminimalistikz-FF%2Fikea-bilresa-zigbee%2Fblob%2Fmain%2Fhomeassistant%2Fblueprints%2Fbilresa_three_channels.yaml)

1. **Create a text helper** in *Settings → Devices & services → Helpers → Create helper → Text*. The automation keeps its notes there: the last level of the wheel, the channel and where it was heading.
2. **Import the blueprint**, choose *Create automation* and fill in:
   - **MQTT topic**: base topic and name of the remote as in Zigbee2MQTT, for example `zigbee2mqtt/Living Room Remote`. Capital letters matter.
   - **Text helper**: the one you have just created.
   - **Channel 1, 2, 3**: a light, a cover or a media player. Leave empty the ones you do not use.
3. **Turn the wheel one notch.** The first message only tells the automation where the wheel is. From the second one on it works.

| | Light | Cover | Media player |
| --- | --- | --- | --- |
| **Turn** | brightness, 6% for each notch. Never below 3%, never off. From off, turning up switches it on from the bottom | position, 4% for each notch, sent when the wheel has been still for 0.4 seconds | volume, 2% for each notch, up to the maximum you choose |
| **Click** | on, off | open or close; stop if it is moving | play, pause |

The steps and the limits are under *Fine tuning*. Two and three clicks run the actions you choose, the same on every channel, because the remote does not say on which channel they were made.

**Why it does not jump.** The remote sends the level it has reached, not how far you have turned, and that level is one for all the channels. Copied to a light, it would make it jump at every change of channel. The blueprint counts the notches instead, and adds them to the real value of the target.

**Keep the history small.** The helper changes at every message. If you do not want it in the database:

```yaml
recorder:
  exclude:
    entities:
      - input_text.living_room_remote
```

## What the remote sends

Measured with firmware 1.8.5 and Zigbee2MQTT 2.14.4. The front button never sends anything: it changes channel inside the remote, and you see it in the next message.

| Gesture | `action` | `action_group` |
| --- | --- | --- |
| Turn the wheel | `brightness_move_to_level`, with `action_level` from 1 to 255 | yes |
| One click | `on` and `off`, one after the other whatever the light is doing | yes |
| Two clicks | `on_double` | no |
| Three clicks | `off_double` | no |
| Four clicks, long press | nothing | |

| Channel | `action_group` |
| --- | --- |
| 1 | 21658 |
| 2 | 21659 |
| 3 | 21660 |

```json
{"action": "brightness_move_to_level", "action_group": 21659, "action_level": 141, "action_transition_time": 1, "battery": 100, "linkquality": 160}
```

If you write your own automation, these are the details that bite:

- **The wheel**: 14 levels for each notch, one message every 0.28 seconds at most. A fast turn arrives as bigger jumps, not as more messages.
- **At the ends of the scale** the same level is repeated about once a second while you keep turning. That is how you know it is still turning.
- **`action_level: null`** means 255.
- **One level for all the channels.** With new batteries it starts again from 254.
- **Now and then the level drops to 1 by itself**, right after an `off`: about once in 25.
- **A click arrives after about half a second**, because the remote waits to see whether there is a second one.
- **A locked remote** sends everything as channel 1.

## Your own automations

For example, a click on channel 2:

```yaml
triggers:
  - trigger: mqtt
    topic: zigbee2mqtt/Living Room Remote
conditions:
  - "{{ trigger.payload_json.get('action') in ['on', 'off'] and trigger.payload_json.get('action_group') == 21659 }}"
actions:
  - action: scene.turn_on
    target:
      entity_id: scene.evening
```

## More than one remote

Unlock them one at a time, then create one text helper and one automation for each. What tells the remotes apart is their MQTT topic.

The groups do not: every BILRESA uses the same three. If you add bulbs to group 21658 in Zigbee2MQTT, every BILRESA in the house will drive them.

## Unlock from Home Assistant

[`homeassistant/packages/bilresa_unlock.yaml`](../homeassistant/packages/bilresa_unlock.yaml) adds the script *BILRESA: unlock the channels* and shows the instructions of the extension in a notification. The extension has to be in Zigbee2MQTT already.

1. Copy the file to `packages` in your configuration folder.
2. If you do not use packages yet, add this to `configuration.yaml`:

   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```

3. Restart Home Assistant and run the script.

If your Zigbee2MQTT base topic is not `zigbee2mqtt`, change it in the file, in two places.
