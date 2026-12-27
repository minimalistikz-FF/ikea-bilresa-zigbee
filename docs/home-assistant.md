# The remote in Home Assistant

- [The blueprint](#the-blueprint)
- [Your own actions](#your-own-actions)
- [Examples](#examples)
- [What the remote sends](#what-the-remote-sends)
- [Without the blueprint](#without-the-blueprint)
- [More than one remote](#more-than-one-remote)
- [Unlock from Home Assistant](#unlock-from-home-assistant)

## The blueprint

This page is for Zigbee2MQTT. On ZHA, [the import button and the first steps are here](zha.md#use-it); the rest is the same.

Each channel does what you want. Choose a device and it works at once, add [your own actions](#your-own-actions), or do both.

[![Import the blueprint into Home Assistant](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fminimalistikz-FF%2Fikea-bilresa-zigbee%2Fblob%2Fmain%2Fhomeassistant%2Fblueprints%2Fbilresa_three_channels.yaml)

1. **Create a text helper** in *Settings → Devices & services → Helpers → Create helper → Text*. Its normal settings are fine. The automation keeps its notes there: the last level of the wheel, the channel and where it was heading.
2. **Import the blueprint** and choose *Create automation*. As *MQTT topic* write the base topic and the name of the remote as in Zigbee2MQTT, for example `zigbee2mqtt/Living Room Remote`. Capital letters matter. As *Text helper* choose the one you have just created.
3. **Set the channels you use**, each in its own section.
4. **Turn the wheel one notch.** The first message only tells the automation where the wheel is. From the second one on it works.

This is what a device does by itself:

| | Turn | Click |
| --- | --- | --- |
| **Light** | brightness, 6% for each notch. Never below 3%, never off. From off, turning up switches it on from the bottom | on, off |
| **Cover** | position, 4% for each notch, sent when the wheel has been still for 0.4 seconds | open or close; stop if it is moving |
| **Media player** | volume, 2% for each notch, up to the maximum you choose | play, pause |
| **Thermostat** | temperature, half a degree for each notch, sent when the wheel has been still for a second | nothing, so that nobody switches the heating off by mistake |

A cover that can only open and close does just that. A player that has no volume scale gets *volume up* and *volume down*. A thermostat that only takes whole degrees moves by one.

The steps and the limits are under *Fine tuning*. Two of them are there because we needed them at home:

- **A cover never moves by less than 5%**, or 10% when it starts from fully open or closed. Motors that work by time get very short moves wrong: asked for 98%, two of ours were found at 18%. Most likely the stop got lost.
- **There is no fade between one brightness and the next.** On our dimmers a fade that starts before the last one has ended makes a flash. If yours do better, 0.3 seconds is smoother.

**Why it does not jump.** The remote sends the level it has reached, not how far you have turned, and that level is one for all the channels. Copied to a light, it would make it jump at every change of channel. The blueprint counts the notches instead, and adds them to the real value of the device.

**A notch right after a click does not count.** The finger that presses the button often brushes the wheel, and a notch arrives 0.2 to 0.4 seconds after the click. At our home it opened a cover that a click had just stopped, and switched lights back on. So the blueprint ignores the wheel for the first 0.6 seconds after a click. A turn you mean starts later than that, except when you switch a light on and dim it at once: there the notches count.

**Keep the history small.** The helper changes at every message. If you do not want it in the database:

```yaml
recorder:
  exclude:
    entities:
      - input_text.living_room_remote
```

## Your own actions

Every channel has three fields: *Wheel to the right*, *Wheel to the left* and *Click*. Anything Home Assistant can do fits in them: a scene, a script, a fan, the next track. If you have also chosen a device, both work together. For a click that only runs your actions, turn off *A click also works on the device*.

While the wheel turns, its actions run up to three times a second. Two variables help:

| In a template | What it says |
| --- | --- |
| `{{ notches }}` | how many notches since the last time: usually 1, more if you turn fast |
| `{{ first }}` | true only when the wheel starts to turn, or changes direction |

Use `notches` for what goes up and down, and `first` for what should happen once for each turn.

If your action adds to a value and the device is slow to say that it has changed, some notches get lost. Keep the count in a number helper, like in the last example.

Two and three clicks have their own fields. They are the same on every channel, because the remote does not say on which one they were made.

## Examples

Open the automation, choose *Edit in YAML* and add the lines you like under `input:`, with your own entities. The number at the end of each name is the channel. The [automatic tests](../test/blueprint/run.py) take these examples from this page and run them.

**The speed of a fan**, and a click to switch it on and off.

```yaml
right_2:
  - action: fan.increase_speed
    target:
      entity_id: fan.bedroom
left_2:
  - action: fan.decrease_speed
    target:
      entity_id: fan.bedroom
click_2:
  - action: fan.toggle
    target:
      entity_id: fan.bedroom
```

**The wheel dims one lamp, the click switches the whole room.** Here `light.living_room` is a group of lights.

```yaml
channel_1: light.desk
click_device_1: false
click_1:
  - action: light.toggle
    target:
      entity_id: light.living_room
```

**Next and previous track**, one for each turn of the wheel, however long.

```yaml
right_3:
  - condition: "{{ first }}"
  - action: media_player.media_next_track
    target:
      entity_id: media_player.speaker
left_3:
  - condition: "{{ first }}"
  - action: media_player.media_previous_track
    target:
      entity_id: media_player.speaker
click_3:
  - action: media_player.media_play_pause
    target:
      entity_id: media_player.speaker
```

**A scene on each side**, and a click to switch all the lights off.

```yaml
right_2:
  - condition: "{{ first }}"
  - action: scene.turn_on
    target:
      entity_id: scene.work
left_2:
  - condition: "{{ first }}"
  - action: scene.turn_on
    target:
      entity_id: scene.evening
click_2:
  - action: light.turn_off
    target:
      entity_id: all
```

**Warmer and cooler white**, 100 kelvin for each notch. It needs a number helper that goes from the warmest to the coolest white of the lamp, here from 2200 to 6500.

```yaml
right_2:
  - action: input_number.set_value
    target:
      entity_id: input_number.desk_white
    data:
      value: "{{ [states('input_number.desk_white') | int + 100 * notches, 6500] | min }}"
  - action: light.turn_on
    target:
      entity_id: light.desk
    data:
      color_temp_kelvin: "{{ states('input_number.desk_white') | int }}"
left_2:
  - action: input_number.set_value
    target:
      entity_id: input_number.desk_white
    data:
      value: "{{ [states('input_number.desk_white') | int - 100 * notches, 2200] | max }}"
  - action: light.turn_on
    target:
      entity_id: light.desk
    data:
      color_temp_kelvin: "{{ states('input_number.desk_white') | int }}"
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
- **After a freeze**, the first message brings together all the notches that [the coordinator has lost](wheel-freezes.md), whatever way you are turning now.
- **With a weak signal** an old message can arrive after a newer one, and looks like a turn back and forth. [It can be left out](wheel-freezes.md#or-is-it-the-signal).
- **A click arrives after about half a second**, because the remote waits to see whether there is a second one.
- **A locked remote** sends everything as channel 1.

## Without the blueprint

An automation of your own can listen to the same messages. For example, a click on channel 2:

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
