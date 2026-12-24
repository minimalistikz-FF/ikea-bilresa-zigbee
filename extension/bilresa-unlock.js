// BILRESA unlock: turns on channels 2 and 3 of the IKEA BILRESA scroll wheel (E2490) in Zigbee mode.
// No bulb, no Dirigera, no extra hardware: the Zigbee coordinator itself plays the bulb.
// https://github.com/minimalistikz-FF/ikea-bilresa-zigbee (MIT)
//
// In Zigbee mode the remote only offers a channel after it has been bound to it once, up close, through Touchlink. Here the coordinator answers the
// Touchlink scan. It says "I am a dimmable light, already on your network, at address 0", and then accepts groups 21658, 21659 and 21660
// (channels 1, 2 and 3), exactly as a bulb would. Nothing is bound to anything afterwards: the remote just believes it once found three lights.
//
// - It only answers BILRESA remotes that are already paired to this Zigbee2MQTT, and the remote must be online: check that a click shows up first.
//   Once it has chosen the light, the remote rejoins the network and sends the group from there. If it was offline that message is lost and the
//   channel does not stick ("offline"): take the batteries out for 10 seconds and try again.
// - Channel 1 is answered at once. For channels 2 and 3 it waits, or it would bind the previous channel again: it stays silent while the remote is
//   far away, and for 5.5 seconds if the remote is already close. A remote scans every 2 seconds.
// - If the remote gets the answer but does not choose the light, the light introduces itself differently at the next scan (PERSONAS).
// - Needs a Silicon Labs coordinator (driver "ember") with EmberZNet 8.2.2. With 7.4.4 the messages the remote sends directly to the coordinator never
//   reach the computer (https://github.com/Koenkk/zigbee-herdsman/issues/1968). It changes two radio filters while it runs, and puts them back.
// - It ignores factory resets and network changes, and never logs the network key, not even encrypted.
//
// How to start it: save it from the Zigbee2MQTT frontend while Zigbee2MQTT is running (it starts by itself), or publish to
// <base topic>/bilresa_unlock/start (minutes, 1 to 30). <base topic>/bilresa_unlock/stop ends it early.
// How to follow it: Zigbee2MQTT log, or <base topic>/bilresa_unlock ("open", "found", "channel", "offline", "error", "closed", each with a "message"
// that says what to do next). The technical log is on <base topic>/bilresa_unlock/log.
"use strict";

const TOUCHLINK = 0x1000;
const GROUPS = 0x0004;
const FIRST_GROUP = 21658;
// How to listen: the coordinator's Touchlink module on, pass-through of direct messages, and one radio filter.
// Never add 2 (target) to the policy. The coordinator would then answer by itself and, since that module still counts as "factory new", it could let
// itself be moved to another network.
const POLICY = 8; // EzspPolicyId.ZLL_POLICY
const PASSTHROUGH = 1; // EzspValueId.MAC_PASSTHROUGH_FLAGS
const FILTER = 9; // EzspValueId.MAC_FILTER_LIST
// EmberZNet 8.2.2 holds a single filter. So we listen for scans, which are sent to everyone, and right after answering, for a few seconds, for the
// messages sent to us.
const TO_ALL = 0x000a;
const TO_US = 0x002a;
const NOTHING = 0x0001;
const DIRECT_WINDOW = 5000; // ms spent on the messages sent to us after each answer, then back to the scans
const REJOIN = 12000; // ms the remote has to rejoin the network and send the group after choosing us (measured: 2 to 3 s)
const REQUESTS = { 0: "scan", 2: "device information", 6: "identify", 7: "factory reset", 16: "network start", 18: "join (router)", 20: "join (end device)", 22: "network update" };
const CARRY_KEYS = [16, 18, 20];
const RADIO_LINES = 150;
const CLOSE = -60; // dBm: weaker than this, the remote is far away
const CHOOSING = 5500; // ms to choose the channel while staying close, from the first scan of a round
const ROUND = 12000; // no scans for longer than this: the next one starts a new round
// How the light introduces itself: as a Zigbee 3.0 light, the Light Link way the remote itself uses when it scans, and finally with a free address
// instead of the coordinator's 0. The first one is enough for firmware 1.8.5.
const PERSONAS = [
  { info: 0x80, profile: 0x0104, device: 0x0101 },
  { info: 0x00, profile: 0xc05e, device: 0x0100 },
  { info: 0x00, profile: 0xc05e, device: 0x0100, free: true },
];
const ORDINAL = { 1: "first", 2: "second", 3: "third" };

const u16 = (n) => [n & 0xff, n >> 8];

class BilresaUnlock {
  constructor(zigbee, mqtt, _state, _publishEntityState, eventBus, _enableDisable, _restart, _add, _settings, logger) {
    this.zigbee = zigbee;
    this.mqtt = mqtt;
    this.eventBus = eventBus;
    this.logger = logger;
    this.isOpen = false;
    this.directWindow = DIRECT_WINDOW;
    this.rejoin = REJOIN;
  }

  async start() {
    this.eventBus.onMQTTMessage(this, ({ topic, message }) => {
      const command = /\/bilresa_unlock\/(start|stop)$/.exec(topic)?.[1];
      if (command === "start") this.open(Number(message) || 20).catch((error) => this.say("error", { text: error.message }));
      if (command === "stop") this.close();
    });
    // Saved from the frontend: start at once. Loaded together with Zigbee2MQTT: wait for the command.
    if (process.uptime() > 120) this.open(20).catch((error) => this.say("error", { text: error.message }));
    else this.logger?.info("BILRESA unlock is ready. Publish to <base topic>/bilresa_unlock/start to use it.");
  }

  async stop() {
    this.eventBus.removeListeners(this);
    await this.close();
  }

  // for people: state, and what to do now
  say(state, x = {}) {
    const message = this.explain(state, x);
    this.logger?.[state === "error" ? "error" : "info"](`BILRESA unlock: ${message}`);
    this.mqtt.publish("bilresa_unlock", JSON.stringify({ state, message, ...x, time: new Date().toISOString() }), {}).catch(() => {});
  }

  // for debugging
  note(what, x) {
    this.mqtt.publish("bilresa_unlock/log", JSON.stringify({ time: new Date().toISOString(), what, ...x }), {}).catch(() => {});
  }

  explain(state, x) {
    if (state === "open")
      return `listening for ${x.minutes} minutes. Click the wheel once: the click must show up in Zigbee2MQTT. Then hold the remote against the Zigbee coordinator and press the small button in the battery compartment 4 times quickly (never just once: that leaves Zigbee).`;
    if (state === "found")
      return x.far ? `${x.name} is too far away (${x.rssi} dBm). Hold it against the Zigbee coordinator.` : `${x.name} found (${x.rssi} dBm). Hold it still until the LED stops blinking.`;
    if (state === "channel" && x.channel === 3) return `${x.name}: channel 3 unlocked. All done: the button on the front now switches channel.`;
    if (state === "channel")
      return `${x.name}: channel ${x.channel} unlocked. For channel ${x.channel + 1}, press the small button 4 times again, then the front button ${x.channel === 1 ? "once" : "twice"} within 5 seconds, so that the ${ORDINAL[x.channel + 1]} LED blinks. Hold it against the coordinator until it stops.`;
    if (state === "offline")
      return `${x.name} chose the light but did not come back to the network, so the channel will not stick. Take the batteries out for 10 seconds, put them back, check that a click shows up in Zigbee2MQTT and press the small button 4 times again.`;
    if (state === "closed")
      return x.channels.length
        ? `finished. Unlocked: ${[...x.channels].sort().join(", ")}.`
        : Object.keys(x.seen).length
          ? "finished, no channel unlocked. The remote was heard but did not complete the binding: check that a click shows up in Zigbee2MQTT, then try again holding it against the coordinator."
          : "finished. No remote was heard: press the small button 4 times while holding the remote against the coordinator.";
    return x.text;
  }

  // commands to the coordinator, queued with those of Zigbee2MQTT
  ask(f) {
    return this.adapter.queue.execute(() => f(this.adapter.ezsp));
  }

  filter(value) {
    return this.ask((ezsp) => ezsp.ezspSetValue(FILTER, 2, u16(value)));
  }

  // listening on or off; returns the error codes, none if all went well
  async listen(on) {
    const results = [
      await this.filter(on ? TO_ALL : NOTHING),
      await this.ask((ezsp) => ezsp.ezspSetPolicy(POLICY, on ? 1 : 0)),
      await this.ask((ezsp) => ezsp.ezspSetValue(PASSTHROUGH, 1, [on ? 0xd9 : 0])),
    ];
    return results.filter((status) => status !== 0);
  }

  // Once answered, the remote talks directly to us. Then we go back to the scans; if the answer got through but the remote did not choose us, the
  // light changes persona for the next one.
  expectDirect() {
    if (!this.isOpen) return;
    const tune = (toUs) => {
      this.toUs = toUs;
      this.filter(toUs ? TO_US : TO_ALL)
        .then((status) => status && this.say("error", { text: `the coordinator refused the radio filter (code ${status})` }))
        .catch((error) => this.say("error", { text: error.message }));
    };
    clearTimeout(this.back);
    if (!this.toUs) tune(true);
    this.back = setTimeout(() => {
      tune(false);
      if (this.chosen || !(this.delivered || this.rssi >= CLOSE)) return;
      this.persona = (this.persona + 1) % PERSONAS.length;
      this.note("persona", { next: this.persona + 1 });
    }, this.directWindow);
  }

  hook() {
    let lines = 0;
    let last = {};
    this.onPayload = (m) => {
      try {
        this.received(m);
      } catch (error) {
        this.note("error", { text: error.message });
      }
    };
    this.adapter.on("zclPayload", this.onPayload);
    const { ezsp } = this.adapter;
    const { ezspMacFilterMatchMessageHandler: decode, ezspIncomingMessageHandler: incoming } = ezsp;
    // the technical log also gets the frames Zigbee2MQTT discards: length and header only
    const raw = (via, info, m) => {
      if (++lines <= RADIO_LINES) this.note("radio", { via, rssi: info.lastHopRssi, bytes: m.length });
      const now = Date.now();
      if (last.m?.equals(m) && now - last.at < 1000) return; // the same frame through both ways
      last = { m: Buffer.from(m), at: now };
      this.rssi = info.lastHopRssi;
      try {
        decode.call(ezsp, 0, 0, info, m);
      } catch {
        // too short: not a Touchlink frame
      }
    };
    this.hooks = {
      ezspMacFilterMatchMessageHandler: (filter, _type, info, m) => raw(`filter ${filter}`, info, m),
      ezspMacPassthroughMessageHandler: (type, info, m) => raw(`pass-through ${type}`, info, m),
      // Did the remote acknowledge the answer? In 8.2.2 the status is in the first 4 bytes after the header, and the library looks for it at the end.
      // 0 = received, 64 = no acknowledgement after four attempts.
      ezspRawTransmitCompleteHandler: () => {
        const code = ezsp.callbackFrameContents.readUInt32LE(5);
        this.delivered = code === 0;
        this.note("delivery", { received: this.delivered, ...(code && { code }) });
      },
      // Anything the remote asks about the light outside the home automation profile: the coordinator answers, here it is only noted.
      ezspIncomingMessageHandler: (type, aps, info, m) => {
        const d = aps.profileId !== 0x0104 && this.remote(info.senderShortId);
        if (d) this.note("network", { name: this.name(d), profile: aps.profileId, cluster: aps.clusterId, bytes: m.length });
        return incoming.call(ezsp, type, aps, info, m);
      },
    };
    Object.assign(ezsp, this.hooks);
  }

  unhook() {
    this.adapter.off("zclPayload", this.onPayload);
    for (const name of Object.keys(this.hooks)) delete this.adapter.ezsp[name]; // the original methods show through again
  }

  async open(minutes) {
    minutes = Math.min(Math.max(minutes, 1), 30);
    if (!this.isOpen) {
      this.adapter = this.zigbee.zhController.adapter;
      if (!this.adapter?.ezsp?.ezspSetPolicy) throw new Error('this only works with a Silicon Labs coordinator and the "ember" driver');
      this.isOpen = true;
      this.answers = new Map(); // response id of each scan
      this.groups = [];
      this.channels = [];
      this.seen = {};
      this.round = undefined;
      this.toUs = false;
      this.persona = 0;
      this.chosen = false; // the remote chose the current persona
      this.delivered = false;
      this.hook();
      this.pending = (async () => {
        [, , this.network] = await this.ask((ezsp) => ezsp.ezspGetNetworkParameters());
        return this.listen(true);
      })();
      const errors = await this.pending.catch((error) => [error.message]);
      if (!this.isOpen) return; // closed in the meantime
      if (errors.length) {
        this.isOpen = false;
        this.unhook();
        await this.listen(false).catch(() => {});
        throw new Error(`the coordinator refused to listen for remotes (${errors.join(", ")}): it needs EmberZNet 8.2.2`);
      }
      const { major, minor, patch } = (await Promise.resolve(this.adapter.getCoordinatorVersion?.()).catch(() => undefined))?.meta ?? {};
      if (major < 8) this.say("warning", { text: `EmberZNet ${major}.${minor}.${patch} is known not to work: the remote will be found but never bound. Update the coordinator to 8.2.2.` });
    }
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.close(), minutes * 60000);
    this.say("open", { minutes, radio_channel: this.network.radioChannel });
  }

  async close() {
    clearTimeout(this.timer);
    if (!this.isOpen) return;
    this.isOpen = false;
    clearTimeout(this.back);
    clearTimeout(this.missing);
    this.unhook();
    await this.pending.catch(() => {}); // a start still in progress would finish after the stop
    const errors = await this.listen(false).catch((error) => [error.message]);
    if (errors.length) this.say("error", { text: `the coordinator is still listening for remotes (${errors.join(", ")}): restart Zigbee2MQTT` });
    this.say("closed", { channels: this.channels, seen: this.seen });
  }

  // the remote, if it is one of ours: by long address (Touchlink frames) or short address (network messages)
  remote(address) {
    const c = this.zigbee.zhController;
    const d = typeof address === "string" ? c.getDeviceByIeeeAddr(address) : c.getDeviceByNetworkAddress(address);
    return d && /09BA|BILRESA|E2490/i.test(d.modelID ?? "") ? d : undefined;
  }

  name(d) {
    return this.zigbee.resolveEntity?.(d.ieeeAddr)?.name ?? "the remote";
  }

  received(m) {
    if (!m.header) return;
    if (m.clusterID === TOUCHLINK) return this.touchlink(m);
    const d = this.remote(m.address);
    if (!d) return;
    const { isGlobal, commandIdentifier: command, transactionSequenceNumber: seq } = m.header;
    if (!isGlobal && [5, 6, 8].includes(m.clusterID)) return; // normal use of the wheel and the click
    const data = m.data.subarray(m.header.length ?? 3);
    this.note("network", { name: this.name(d), cluster: m.clusterID, global: !!isGlobal, command, data: data.toString("hex"), endpoint: m.destinationEndpoint });
    if (m.clusterID === GROUPS && !isGlobal && !m.wasBroadcast) this.group(d, command, data, seq);
  }

  // Groups cluster, like a real bulb; "remove all" (4) is already answered by Zigbee2MQTT
  group(d, command, data, seq) {
    const id = data.length >= 2 ? data.readUInt16LE(0) : 0;
    const answer = (name, x) =>
      d
        .getEndpoint(1)
        .commandResponse("genGroups", name, x, {}, seq)
        .then(() => this.note("answered", { to: name, ...x }))
        .catch((error) => this.note("error", { text: `${name}: ${error.message}` }));
    if (command === 0 || command === 5) {
      if (!this.groups.includes(id)) this.groups.push(id);
      if (command === 0) answer("addRsp", { status: 0, groupid: id });
      const channel = id - FIRST_GROUP + 1;
      if (channel >= 1 && channel <= 3) {
        clearTimeout(this.missing);
        if (!this.channels.includes(channel)) this.channels.push(channel);
        this.say("channel", { name: this.name(d), channel });
      }
    } else if (command === 1) {
      answer("viewRsp", { status: this.groups.includes(id) ? 0 : 0x8b, groupid: id, groupname: "" });
    } else if (command === 2) {
      const wanted = [];
      for (let i = 1; i + 1 < data.length; i += 2) wanted.push(data.readUInt16LE(i));
      const list = wanted.length ? this.groups.filter((x) => wanted.includes(x)) : this.groups;
      answer("getMembershipRsp", { capacity: 16, groupcount: list.length, grouplist: list });
    } else if (command === 3) {
      const had = this.groups.includes(id);
      this.groups = this.groups.filter((x) => x !== id);
      answer("removeRsp", { status: had ? 0 : 0x8b, groupid: id });
    } else if (command === 4) {
      this.groups = [];
    }
  }

  // A round = the scans that follow 4 presses. Channel 1 is always answered. For the others there is no answer from far away, where one can choose the
  // channel calmly, and an answer as soon as the remote gets close. If it was close from the start, the first scans are skipped; if that round then ended
  // without an answer, the remote gave up too early and the next round is answered at once.
  tooEarly(d) {
    const now = Date.now();
    const close = this.rssi >= CLOSE;
    const before = this.round;
    if (!before || now - before.last > ROUND) {
      this.round = { start: now, atOnce: !this.channels.length || (!!before?.close && !before.answered && now - before.last < 120000) };
      if (!this.round.atOnce) this.note("choosing", { name: this.name(d), close });
    }
    const round = this.round;
    round.last = now;
    if (this.channels.length && !close) return (round.far = true);
    round.close = true;
    if (!round.atOnce && !round.far && now - round.start < CHOOSING) return true;
    round.answered = true;
    return false;
  }

  // an address nobody uses on our network
  freeAddress() {
    let n = 0x2b1b;
    while (this.zigbee.zhController.getDeviceByNetworkAddress(n)) n++;
    return n;
  }

  // Touchlink frames, outside the network
  touchlink(m) {
    const { commandIdentifier: command, transactionSequenceNumber: seq, frameControl } = m.header;
    if (frameControl?.direction === 1) return; // somebody else's answer
    const d = this.remote(m.address);
    const data = m.data.subarray(m.header.length ?? 3);
    const name = REQUESTS[command] ?? `command ${command}`;
    this.seen[name] = (this.seen[name] ?? 0) + 1;
    this.note("touchlink", { from: d ? this.name(d) : "another device", request: name, rssi: this.rssi, data: CARRY_KEYS.includes(command) ? "(not logged)" : data.toString("hex") });
    if (!d || data.length < 4) return;
    if (this.toUs) this.expectDirect(); // it is still talking to us: keep listening
    if (command === 6) {
      // It chose us. Now it rejoins the network and sends the group of the channel; if it does not, it was offline.
      this.chosen = true;
      this.round = undefined; // the next scan is for the next channel
      this.note("chosen", { name: this.name(d) });
      clearTimeout(this.missing);
      this.missing = setTimeout(() => this.say("offline", { name: this.name(d) }), this.rejoin);
    }
    const transaction = data.subarray(0, 4); // id of this scan, to be repeated in the answers
    const { info, profile, device, free } = PERSONAS[this.persona];
    const light = [1, ...u16(profile), ...u16(device), 2]; // endpoint 1, dimmable light, version 2
    const answer = (response, to, ...body) => {
      const frame = Buffer.concat([Buffer.from([0x19, seq, response]), transaction, ...body.map((x) => Buffer.from(x))]);
      return this.adapter
        .sendZclFrameInterPANToIeeeAddr({ cluster: { ID: TOUCHLINK }, header: { command: response, seq }, toBuffer: () => frame }, d.ieeeAddr)
        .then(() => this.note("answered", { to, persona: this.persona + 1 }))
        .catch((error) => this.note("error", { text: `${to}: ${error.message}` }));
    };
    if (command === 0) {
      if (this.tooEarly(d)) return;
      const key = transaction.toString("hex");
      if (!this.answers.has(key)) {
        const id = Buffer.alloc(4);
        id.writeUInt32LE(1 + Math.floor(Math.random() * 0xfffffffe));
        this.answers.set(key, id);
        this.say("found", { name: this.name(d), rssi: this.rssi, far: this.rssi < CLOSE });
      }
      const { extendedPanId, nwkUpdateId, radioChannel, panId } = this.network;
      this.delivered = false;
      answer(
        1,
        name,
        // signal correction (20, the maximum); router, always listening; already on a network; standard Touchlink key (index 4)
        [0x14, 0x05, info, 0x10, 0x00],
        this.answers.get(key),
        extendedPanId,
        // network address: 0, the coordinator; one device, no group requested; the light, with no groups of its own
        [nwkUpdateId, radioChannel, ...u16(panId), ...u16(free ? this.freeAddress() : 0), 1, 0, ...light, 0],
      ).then(() => this.expectDirect());
    } else if (command === 2) {
      const long = Buffer.from(this.zigbee.zhController.getDevicesByType("Coordinator")[0].ieeeAddr.slice(2), "hex").reverse();
      answer(3, name, [1, 0, 1], long, [...light, 0, 0]);
    } else if (command === 18) {
      answer(19, name, [0]); // "joined": we are already on the same network, nothing changes
    }
  }
}

module.exports = BilresaUnlock;
