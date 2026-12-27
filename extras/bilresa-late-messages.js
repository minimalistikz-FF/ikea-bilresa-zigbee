// BILRESA in order: for the IKEA BILRESA scroll wheel (E2490) in Zigbee mode when its signal is weak.
// https://github.com/minimalistikz-FF/ikea-bilresa-zigbee (MIT)
//
// With a weak signal the remote has to repeat itself, and an old message can arrive after a newer one. The wheel sends the level it has reached, so the
// old one looks like a turn back and forth: at our home a 17 in a row of 255 meant 17 notches down and 17 up in a tenth of a second. But every message
// has a number, one higher each time, and there is one counter for the wheel, the clicks and the three channels. This extension stops a level that is
// older than the last message it has let through. Nothing is lost: the newer level already contains those notches. A click always passes, even late: it
// counts.
//
// When something went wrong, a line in the log of Zigbee2MQTT says so at the end of the gesture: how many messages arrived, how many of them had been
// waiting (the remote sends one every 0.28 seconds, so two at once have been held up somewhere), how many came late or never, and how strong the signal
// was. This does not make a weak signal stronger, but tells you whether that is the problem.
//
// How to use it: paste it in the External Extensions of Zigbee2MQTT, as you did with bilresa-unlock.js. It does not touch the coordinator, and leaves
// the other devices alone. Delete it, and everything is as before.
"use strict";

const GROUPS = [21658, 21659, 21660];
const FRESH = 5000; // ms since the last new message. Later the numbers are not compared: with new batteries they start again
const BEHIND = 30; // a late message is at most this many numbers old
const TOGETHER = 150; // ms: two messages closer than this had been waiting
const QUIET = 3000; // ms: the gesture is over

class BilresaInOrder {
  constructor(_zigbee, _mqtt, _state, _publishEntityState, eventBus, _enableDisable, _restart, _add, _settings, logger) {
    this.eventBus = eventBus;
    this.logger = logger;
    this.remotes = new Map();
  }

  async start() {
    const { eventBus } = this;
    const pass = eventBus.emitDeviceMessage;
    if (typeof pass !== "function") throw new Error("BILRESA in order: Zigbee2MQTT has changed, and this cannot work any more");
    this.before = Object.hasOwn(eventBus, "emitDeviceMessage") ? pass : undefined;
    this.filter = (message) => {
      let late = false;
      try {
        late = !this.off && this.late(message);
      } catch (error) {
        this.logger?.error(`BILRESA in order: ${error?.message}`); // and the message passes
      }
      if (!late) pass.call(eventBus, message);
    };
    eventBus.emitDeviceMessage = this.filter;
  }

  async stop() {
    this.off = true;
    for (const remote of this.remotes.values()) clearTimeout(remote.timer);
    if (this.eventBus.emitDeviceMessage !== this.filter) return; // somebody else is on top of us: from now on we let everything through
    if (this.before) this.eventBus.emitDeviceMessage = this.before;
    else delete this.eventBus.emitDeviceMessage; // the method of the class shows through again
  }

  // Is it a level of the wheel, older than the last message that has passed?
  late({ device, type, cluster, groupID, linkquality, meta }) {
    const number = meta?.zclTransactionSequenceNumber;
    if (number === undefined || device?.definition?.model !== "E2490") return false;
    // what the remote says by itself: wheel, clicks (two and three are "genScenes"), battery. An answer has the number of our question instead
    if (!GROUPS.includes(groupID) && type !== "attributeReport" && cluster !== "genScenes") return false;
    const now = Date.now();
    let r = this.remotes.get(device.ieeeAddr);
    if (!r) this.remotes.set(device.ieeeAddr, (r = {}));
    const ahead = (number - r.number) & 0xff;
    const behind = (r.number - number) & 0xff;
    const fresh = now - r.moved < FRESH;
    if (fresh && behind === 0) return false; // the same one twice: Zigbee2MQTT drops it by itself
    const late = fresh && behind <= BEHIND;
    if (!r.arrived) Object.assign(r, { arrived: 0, waited: 0, late: 0, lost: 0, weakest: 255, strongest: 0 });
    r.arrived++;
    if (now - r.last < TOGETHER) r.waited++;
    if (late) {
      r.late++;
      r.lost = Math.max(0, r.lost - 1); // it seemed lost
    } else {
      if (fresh && ahead <= BEHIND) r.lost += ahead - 1;
      r.number = number;
      r.moved = now;
    }
    r.last = now;
    r.weakest = Math.min(r.weakest, linkquality ?? 255);
    r.strongest = Math.max(r.strongest, linkquality ?? 0);
    clearTimeout(r.timer);
    r.timer = setTimeout(() => this.tell(device, r), QUIET);
    return late && cluster === "genLevelCtrl";
  }

  tell(device, r) {
    const { arrived, waited, late, lost, weakest, strongest } = r;
    r.arrived = 0;
    if (waited + late + lost === 0) return;
    const story = `${arrived} messages, ${waited} had been waiting, ${late} came late, ${lost} never came, signal from ${weakest} to ${strongest}`;
    this.logger?.info(`BILRESA in order: ${device.name}: ${story}`);
  }
}

module.exports = BilresaInOrder;
