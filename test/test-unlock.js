// Tests for extension/bilresa-unlock.js. They need zigbee-herdsman, not a coordinator: a fake remote sends raw radio frames to the real Zigbee2MQTT
// driver code (Ezsp and EmberAdapter), and a fake coordinator behaves like EmberZNet 8.2.2 (one radio filter, only matching frames get through).
//
//   npm test
//   or, with the version of Zigbee2MQTT you run:
//   docker run --rm --network none -v "$PWD:/w:ro" -e NODE_PATH=/app/node_modules --entrypoint node ghcr.io/koenkk/zigbee2mqtt:2.14.4 /w/test/test-unlock.js
//
// The second way also gives the extension to the real Zigbee2MQTT, the way its External Extensions page does.
"use strict";
const { dirname, join } = require("node:path");
const { EventEmitter } = require("node:events");
const fs = require("node:fs");
const os = require("node:os");
const { Zcl, setLogger } = require("zigbee-herdsman");
const base = dirname(require.resolve("zigbee-herdsman"));
const { EmberAdapter } = require(join(base, "adapter/ember/adapter/emberAdapter.js"));
const Unlock = require("../extension/bilresa-unlock.js");

const silent = () => {};
setLogger({ debug: silent, info: silent, warning: silent, error: silent }); // the driver prints every frame

// invented addresses
const REMOTE = "0x1122334455667788";
const OURS = "0x0102030405060708";
const PAN = 0x4242;
let failed = 0;
let done = 0;
const ok = (what, good, detail) => {
  done++;
  console.log((good ? "ok    " : "FAIL  ") + what, good || detail === undefined ? "" : JSON.stringify(detail));
  if (!good) failed++;
};
const wait = (ms = 25) => new Promise((resolve) => setTimeout(resolve, ms));

const adapter = new EmberAdapter(
  { panID: PAN, extendedPanID: [1, 2, 3, 4, 5, 6, 7, 8], channelList: [25], networkKey: Array(16).fill(1), networkKeyDistribute: false },
  { path: "/dev/fake", adapter: "ember" },
  join(os.tmpdir(), "bilresa-unlock-test", "coordinator_backup.json"),
  { concurrent: 16, delay: 0, disableLED: false },
);
const { ezsp } = adapter;
const sent = [];
const filters = [];
const said = []; // for people
const log = []; // technical
const replies = [];
const policies = [];
const passes = [];
const order = [];
let filter = 1;
let slow = 0;
let refusedPolicy = 0;
let refusedFilter = 0;
let lost = 0;
let delivery = 0;
let version = { major: 8, minor: 2, patch: 2 };
adapter.queue = { execute: async (f) => await f() };
adapter.emberGetPanId = async () => PAN;
adapter.emberGetEui64 = async () => OURS;
adapter.getCoordinatorVersion = async () => ({ type: "EmberZNet", meta: version });
ezsp.ezspGetNetworkParameters = async () => [0, 1, { extendedPanId: [1, 2, 3, 4, 5, 6, 7, 8], panId: PAN, radioChannel: 25, nwkUpdateId: 3 }];
ezsp.ezspSetValue = async (id, length, value) => {
  if (id === 1) return passes.push(value[0]), 0;
  if (id !== 9) return 33;
  if (refusedFilter && value[0] !== 1) return refusedFilter;
  if (length !== 2 || value.length !== 2) return 33; // 8.2.2 refuses a list of filters
  filters.push((filter = value[0] | (value[1] << 8)));
  order.push("filter");
  return 0;
};
ezsp.ezspSetPolicy = async (id, value) => {
  if (slow) await wait(slow);
  policies.push([id, value]);
  return value || refusedPolicy === 2 ? refusedPolicy : 0;
};
// The transmission status the way 8.2.2 writes it: 5 bytes of header, 4 of status, then the frame; the library misreads it.
ezsp.ezspSendRawMessage = async (m) => {
  sent.push(Buffer.from(m));
  order.push("answer");
  setTimeout(() => {
    const b = Buffer.alloc(9);
    b.writeUInt16LE(0x0190, 1);
    b.writeUInt16LE(0x98, 3);
    b.writeUInt32LE(delivery, 5);
    Buffer.concat([b, m]).copy(ezsp.callbackFrameContents);
    ezsp.ezspRawTransmitCompleteHandler(Buffer.alloc(0), 0x01000000);
  }, 2);
  return 0;
};

const remote = { ieeeAddr: REMOTE, modelID: "09BA", networkAddress: 0x1234, getEndpoint: () => ({ commandResponse: async (...x) => void replies.push(x) }) };
const plug = { ieeeAddr: "0x1100000000000011", modelID: "PLUG", networkAddress: 0x5678 };
const sensor = { ieeeAddr: "0x2200000000000022", modelID: "SENSOR", networkAddress: 0x2b1b };
const devices = [remote, plug, sensor];
const controller = {
  adapter,
  getDeviceByIeeeAddr: (address) => devices.find((d) => d.ieeeAddr === address),
  getDeviceByNetworkAddress: (address) => devices.find((d) => d.networkAddress === address),
  getDevicesByType: () => [{ ieeeAddr: OURS }],
};
const bus = new EventEmitter();
const eventBus = { onMQTTMessage: (_key, f) => bus.on("message", f), removeListeners: () => bus.removeAllListeners("message") };
const command = (name, message = "") => bus.emit("message", { topic: `zigbee2mqtt/bilresa_unlock/${name}`, message });

const reversed = (hex) => Buffer.from(hex.slice(2), "hex").reverse();
const u16 = (n) => [n & 255, n >> 8];
// a raw frame the way the coordinator passes it: radio header, stub network and application headers, body
const raw = (body, { from = REMOTE, unicast = false, pan = PAN, profile = 0xc05e } = {}) =>
  Buffer.concat([
    Buffer.from(u16((unicast ? 0xcc01 : 0xc801) | (unicast ? 0x20 : 0))),
    Buffer.from([77]),
    Buffer.from(u16(0xffff)),
    unicast ? reversed(OURS) : Buffer.from(u16(0xffff)),
    Buffer.from(u16(pan)),
    reversed(from),
    Buffer.from([0x0b, 0x00, unicast ? 0x03 : 0x0b, ...u16(0x1000), ...u16(profile)]),
    body,
  ]);
const info = (rssi = -20) => ({ lastHopLqi: 220, lastHopRssi: rssi });
// the filter of 8.2.2: to everyone (0x02) or to us (0x22), from our network (0x08) or from another one (0x04)
const radio = (m, rssi) => {
  const long = (m[1] & 0x0c) === 0x0c;
  const needed = (long ? 0x22 : 0x02) | (m.readUInt16LE(long ? 13 : 7) === PAN ? 8 : 4);
  if (filter !== needed) return void lost++;
  ezsp.ezspMacFilterMatchMessageHandler(filter, 0, info(rssi), m);
};
const network = (cluster, buffer, from) =>
  adapter.emit("zclPayload", { clusterID: cluster, data: buffer, header: Zcl.Header.fromBuffer(buffer), address: from, endpoint: 1, linkquality: 200, groupID: 0, wasBroadcast: false, destinationEndpoint: 1 });
const groups = (name, x, seq) => Zcl.Frame.create(Zcl.FrameType.SPECIFIC, Zcl.Direction.CLIENT_TO_SERVER, false, undefined, seq, name, 4, x, {}).toBuffer();
const direct = (seq, id, ...body) => raw(Buffer.concat([Buffer.from([0x11, seq, id, 0x78, 0x56, 0x34, 0x12]), ...body.map((x) => Buffer.from(x))]), { unicast: true });
// The scan as the remote really sends it: information 0x02 and 0x12, a battery device, not factory new, that does not announce Zigbee 3.0.
const scanBody = (n = 0x12345678) =>
  Zcl.Frame.create(Zcl.FrameType.SPECIFIC, Zcl.Direction.CLIENT_TO_SERVER, true, undefined, 7, "scanRequest", 0x1000, { transactionID: n, zigbeeInformation: 2, touchlinkInformation: 0x12 }, {}).toBuffer();
const scan = scanBody();
const read = (frame) => {
  const x = frame.subarray(30);
  return { info: x[9], address: x.readUInt16LE(28), profile: x.readUInt16LE(33), device: x.readUInt16LE(35) };
};
const create = async ({ directWindow = 60, rejoin = 5000 } = {}) => {
  for (const list of [sent, filters, said, log, replies, policies, passes, order]) list.length = 0;
  lost = 0;
  const x = new Unlock(
    { zhController: controller, resolveEntity: () => ({ name: "Remote" }) },
    { publish: async (topic, m) => void (topic === "bilresa_unlock" ? said : log).push(JSON.parse(m)) },
    {}, null, eventBus,
  );
  await x.start();
  x.directWindow = directWindow;
  x.rejoin = rejoin;
  return x;
};
const opened = async (x) => {
  const u = await create(x);
  command("start", "10");
  await wait();
  return u;
};
const states = (name) => said.filter((d) => d.state === name);
const notes = (name) => log.filter((d) => d.what === name);

(async () => {
  let u = await create();
  ezsp.ezspMacFilterMatchMessageHandler(10, 0, info(), raw(scan));
  await wait();
  ok("asleep: does not touch the coordinator and does not answer", !filters.length && !policies.length && !sent.length && !said.length);
  refusedFilter = 33;
  command("start", "10");
  await wait();
  ok("filter refused: says so, stays off and puts everything back", said.length === 1 && said[0].state === "error" && /8\.2\.2/.test(said[0].message) && !u.isOpen && policies.at(-1)[1] === 0 && passes.at(-1) === 0 && filter === 1 && !Object.hasOwn(ezsp, "ezspMacFilterMatchMessageHandler"), said);
  refusedFilter = 0;
  said.length = policies.length = passes.length = 0;
  command("start", "10");
  await wait();
  ok("open: filter on scans from our network, Touchlink module on, pass-through open", filter === 0x0a && policies.at(-1).join() === "8,1" && passes.at(-1) === 217 && said[0].state === "open" && said[0].radio_channel === 25, { filters, policies, passes, said });
  ok("open: tells people what to do", /4 times/.test(said[0].message) && /never just once/.test(said[0].message), said[0]);
  bus.emit("message", { topic: "zigbee2mqtt/Remote", message: "{}" });
  const n0 = filters.length;
  command("start", "5");
  await wait();
  ok("started again: only extends the time", filters.length === n0 && said.length === 2);
  radio(raw(scan));
  await wait();
  ok("scan from the radio: one answer, found, close", sent.length === 1 && states("found").length === 1 && states("found")[0].name === "Remote" && states("found")[0].rssi === -20 && states("found")[0].far === false, said);
  ok("the remote acknowledged: in the technical log", notes("delivery").length === 1 && notes("delivery")[0].received === true && !("code" in notes("delivery")[0]), notes("delivery"));
  ok("first the answer, then the filter moves to the messages sent to us", order.slice(-2).join() === "answer,filter" && filter === 0x2a, order);
  const r = sent[0];
  ok("answer: straight to the remote, PAN 0xffff, from our address, Touchlink", r.readUInt16LE(0) === 0xcc21 && r.readUInt16LE(3) === 0xffff && r.subarray(5, 13).equals(reversed(REMOTE)) && r.readUInt16LE(13) === PAN && r.subarray(15, 23).equals(reversed(OURS)) && r.subarray(23, 30).toString("hex") === "0b000300105ec0", r.toString("hex"));
  const x = r.subarray(30);
  let i = 3;
  const n8 = () => x.readUInt8(i++);
  const n16 = () => ((i += 2), x.readUInt16LE(i - 2));
  const n32 = () => ((i += 4), x.readUInt32LE(i - 4));
  const p = { transactionID: n32(), rssiCorrection: n8(), zigbeeInformation: n8(), touchlinkInformation: n8(), keyBitmask: n16(), responseID: n32(), extendedPanID: ((i += 8), Buffer.from(x.subarray(i - 8, i)).reverse().toString("hex")), networkUpdateID: n8(), logicalChannel: n8(), panID: n16(), networkAddress: n16(), numberOfSubDevices: n8(), totalGroupIdentifiers: n8(), endpointID: n8(), profileID: n16(), deviceID: n16(), version: n8(), groupIDCount: n8() };
  ok("body: right header and exact length", x[0] === 0x19 && x[1] === 7 && x[2] === 1 && i === x.length, { bytes: x.length });
  ok("same scan, same network, channel 25, Zigbee 3.0 light on endpoint 1", p.transactionID === 0x12345678 && p.extendedPanID === "0807060504030201" && p.logicalChannel === 25 && p.panID === PAN && p.networkAddress === 0 && p.networkUpdateID === 3 && p.numberOfSubDevices === 1 && p.endpointID === 1 && p.profileID === 0x0104 && p.deviceID === 0x0101 && p.version === 2 && p.groupIDCount === 0 && p.rssiCorrection === 20 && p.zigbeeInformation === 5 && p.touchlinkInformation === 128 && p.keyBitmask === 16 && p.responseID > 0, p);
  // counter-check: with an address the library accepts (it only refuses 0, the coordinator) it reads the same fields
  const y = Buffer.from(x);
  y.writeUInt16LE(1, 28);
  const z = Zcl.Frame.fromBuffer(0x1000, Zcl.Header.fromBuffer(y), y, {}).payload;
  ok("zigbee-herdsman reads the same fields", z.networkAddress === 1 && z.deviceID === 0x0101 && z.profileID === 0x0104 && z.endpointID === 1 && z.logicalChannel === 25 && z.panID === PAN && z.responseID === p.responseID && z.extendedPanID === "0x0807060504030201", z);
  await wait(15);
  radio(direct(8, 6, [5, 0]));
  await wait(40);
  ok("identify: heard because the filter moved, no answer", sent.length === 1 && u.seen.identify === 1, u.seen);
  ok("as long as it talks to us the filter stays on direct messages", filter === 0x2a, filters);
  ok("identify means the remote has chosen: noted once", notes("chosen").length === 1 && u.chosen);
  await wait(60);
  ok("then silence: back to the scans, with the persona that worked", filter === 0x0a && u.persona === 0 && !notes("persona").length, filters);
  radio(raw(scan));
  await wait();
  ok("next scan: same response id, found said only once", sent.length === 2 && sent[1].subarray(30).equals(x) && states("found").length === 1);
  const key = "a1b2c3d4e5f60718293a4b5c6d7e8f90";
  radio(direct(8, 7));
  radio(direct(8, 16, [8, 7, 6, 5, 4, 3, 2, 1, 4], Buffer.from(key, "hex"), Buffer.alloc(20)));
  await wait();
  ok("factory reset and new network: heard, ignored, and the key is never logged", sent.length === 2 && u.seen["factory reset"] === 1 && u.seen["network start"] === 1 && !JSON.stringify([said, log]).includes("a1b2c3"), log.slice(-2));
  radio(direct(9, 2, [0]));
  await wait();
  const d3 = sent[2]?.subarray(30);
  ok("device information: one device, our address, same persona", d3 && d3[2] === 3 && d3.length === 3 + 4 + 3 + 16 && d3.subarray(10, 18).equals(reversed(OURS)) && d3.subarray(18).toString("hex") === "0104010101020000", d3?.toString("hex"));
  radio(direct(10, 18, Buffer.alloc(40, 7)));
  await wait();
  ok("join as a router: done, nothing changes", sent[3]?.subarray(30).toString("hex") === "190a137856341200");
  await wait(90);
  radio(raw(scan, { from: "0x9900000000000099" }));
  radio(raw(scan, { from: plug.ieeeAddr }));
  radio(raw(scan, { profile: 0x0104 }));
  ezsp.ezspMacFilterMatchMessageHandler(10, 0, info(), Buffer.from([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]));
  await wait();
  ok("other devices and odd frames: no answer, the filter stays on scans", sent.length === 4 && filter === 0x0a, notes("error"));
  network(4, groups("removeAll", {}, 20), 0x1234);
  network(4, groups("add", { groupid: 21658, groupname: "" }, 21), 0x1234);
  await wait();
  network(4, groups("removeAll", {}, 22), 0x1234);
  network(4, groups("add", { groupid: 21659, groupname: "" }, 23), 0x1234);
  await wait();
  ok("remove all and add, as the BILRESA does: groups 21658 and 21659 accepted", replies.length === 2 && replies.every((q) => q[1] === "addRsp" && q[2].status === 0) && replies[0][2].groupid === 21658 && replies[1][4] === 23, replies);
  ok("channels 1 and 2 announced, with the next step", states("channel").map((d) => d.channel).join() === "1,2" && /channel 2, press the small button 4 times again, then the front button once/.test(states("channel")[0].message) && /then the front button until the third LED blinks/.test(states("channel")[1].message), states("channel"));
  network(4, groups("getMembership", { groupcount: 0, grouplist: [] }, 24), 0x1234);
  network(4, groups("getMembership", { groupcount: 1, grouplist: [21660] }, 25), 0x1234);
  network(4, groups("view", { groupid: 21659 }, 26), 0x1234);
  await wait();
  ok("group list and single group", replies[2][2].groupcount === 1 && replies[2][2].grouplist[0] === 21659 && replies[3][2].groupcount === 0 && replies[4][2].status === 0, replies.slice(2));
  network(4, groups("add", { groupid: 21660, groupname: "" }, 27), 0x5678);
  network(8, Buffer.from([1, 1, 0, 1]), 0x1234);
  await wait();
  ok("another device, and normal use of the wheel: nothing", replies.length === 5 && u.channels.join() === "1,2");

  // Channels 2 and 3: time to choose. Fake clock: t moves the scans forward by what the real remote does.
  {
    const real = Date.now;
    let ahead = 0;
    let n = 100;
    Date.now = () => real() + ahead;
    const t = async (s, rssi) => {
      ahead += s * 1000;
      const before = sent.length;
      radio(raw(scanBody(n++)), rssi);
      await wait(90);
      return sent.length - before;
    };
    const bind = async () => {
      ezsp.ezspMacFilterMatchMessageHandler(42, 0, info(), direct(n, 6, [10, 0]));
      await wait();
    };
    lost = 0;
    await bind();
    ok("channels 1 and 2 done, 4 presses while close: the first scan is not answered", (await t(20)) === 0 && notes("choosing").at(-1)?.close === true, log.at(-1));
    ok("front button after 2 seconds: still nothing", (await t(2)) === 0);
    ok("after 6 seconds it answers", (await t(4)) === 1);
    ok("if the remote insists, it keeps answering", (await t(2)) === 1);
    await bind();
    ok("channel bound, 4 presses right after: time to choose again", (await t(4)) === 0 && (await t(6)) === 1);
    await bind();
    ok("the remote gave up after one scan: next time it answers at once", (await t(5)) === 0 && (await t(30)) === 1);
    ok("after two and a half minutes it starts over", (await t(150)) === 0);
    await bind();
    ok("4 presses from far away: silent all the time", (await t(20, -80)) === 0 && (await t(6, -78)) === 0 && (await t(6, -70)) === 0);
    ok("it gets close: answers at once", (await t(6, -35)) === 1);
    await bind();
    ok("a whole round from far away: at the next one, close, time to choose again", (await t(20, -80)) === 0 && (await t(30, -30)) === 0 && (await t(6, -30)) === 1);
    ok("no scan lost because of the filter", lost === 0, lost);
    Date.now = real;
  }
  command("stop");
  await wait();
  const last = said.at(-1);
  ok("closed: everything put back, with a summary", filter === 1 && policies.at(-1)[1] === 0 && passes.at(-1) === 0 && last.state === "closed" && last.channels.join() === "1,2" && last.seen.scan >= 3 && /Unlocked: 1, 2/.test(last.message), last);
  ok("hooks removed", !["ezspMacFilterMatchMessageHandler", "ezspMacPassthroughMessageHandler", "ezspIncomingMessageHandler", "ezspRawTransmitCompleteHandler"].some((n) => Object.hasOwn(ezsp, n)));
  const before = sent.length;
  ezsp.ezspMacFilterMatchMessageHandler(10, 0, info(), raw(scan));
  await wait(90);
  ok("asleep again: as before", sent.length === before && filter === 1);
  command("start");
  await wait();
  radio(raw(scan));
  await u.stop();
  await wait(120);
  ok("removed while answering: nothing stays hooked and the filter stays off", bus.listenerCount("message") === 0 && adapter.listenerCount("zclPayload") === 0 && !u.isOpen && filter === 1, filters.slice(-4));
  ok("never the target bit", policies.length > 0 && policies.every(([id, v]) => id === 8 && (v === 0 || v === 1)), policies);

  // the remote gets the answer and then goes silent: another persona next time
  {
    const g = await opened({ directWindow: 30 });
    const round = async (n, rssi) => {
      radio(raw(scanBody(n)), rssi);
      await wait(80);
      return read(sent.at(-1));
    };
    const v = [await round(1), await round(2), await round(3), await round(4)];
    ok("received and silent: Zigbee 3.0, then Light Link, then again, always with the address of the coordinator", v.map((q) => [q.info, q.profile, q.device].join("/")).join(" ") === "128/260/257 0/49246/256 128/260/257 0/49246/256" && v.every((q) => q.address === 0), v);
    delivery = 64;
    const w = [await round(5, -86), await round(6, -86), await round(7, -86)];
    ok("far away and not acknowledged: same persona, and it says so", w.every((q) => q.info === w[0].info && q.profile === w[0].profile) && notes("delivery").at(-1).received === false && notes("delivery").at(-1).code === 64 && states("found").at(-1).far === true && /too far/.test(states("found").at(-1).message), w);
    const k = [await round(8, -30), await round(9, -30)];
    ok("close and not acknowledged: it changes anyway", k[0].profile !== k[1].profile || k[0].address !== k[1].address, k);
    delivery = 0;
    const q = g.persona;
    radio(raw(scanBody(10)));
    await wait(10);
    radio(direct(8, 2, [0]));
    await wait(80);
    ok("asks for information and then goes silent: it changes", !g.chosen && g.persona !== q);
    const q2 = g.persona;
    radio(raw(scanBody(12)));
    await wait(10);
    radio(direct(8, 6, [5, 0]));
    await wait(80);
    radio(raw(scanBody(13)));
    await wait(80);
    radio(raw(scanBody(14)));
    await wait(80);
    ok("once the remote has chosen, the persona does not change any more", g.chosen && g.persona === q2, { q2, now: g.persona });
    await g.stop();
  }
  // frames through both ways, tiny frames, questions about the light
  {
    const g = await opened();
    ezsp.ezspMacPassthroughMessageHandler(128, info(), raw(scan));
    await wait();
    ok("scan through the pass-through: answered", sent.length === 1);
    await wait(80);
    const twice = raw(scan);
    twice[2] = 78;
    ezsp.ezspMacPassthroughMessageHandler(128, info(), twice);
    ezsp.ezspMacFilterMatchMessageHandler(10, 0, info(), twice);
    await wait();
    ok("the same frame through both ways: one answer", sent.length === 2);
    ezsp.ezspMacPassthroughMessageHandler(8, info(), Buffer.from([1, 2, 3]));
    await wait();
    ok("tiny frame: noted and nothing else", sent.length === 2 && notes("radio").at(-1).bytes === 3 && !notes("error").length, notes("radio").at(-1));
    const zdo = Buffer.from([5, 0, 0, 1]);
    let passed = 0;
    const count = () => passed++;
    ezsp.on("zdoResponse", count);
    ezsp.ezspIncomingMessageHandler(0, { profileId: 0, clusterId: 4 }, { senderShortId: 0x1234 }, zdo);
    ezsp.ezspIncomingMessageHandler(0, { profileId: 0, clusterId: 4 }, { senderShortId: 0x5678 }, zdo);
    await wait();
    ezsp.off("zdoResponse", count);
    ok("questions about the light: only the remote's are noted, all reach Zigbee2MQTT", passed === 2 && notes("network").length === 1 && notes("network")[0].cluster === 4, notes("network"));
    await g.stop();
  }
  // after choosing the light the remote rejoins the network and sends the group; if it was offline the group never arrives
  {
    const g = await opened({ rejoin: 150 });
    const choose = async (n) => {
      const m = raw(scanBody(n));
      radio(m, -80);
      const q = Buffer.from(m);
      q[2]++;
      radio(q, -35);
      await wait(10);
      radio(direct(n, 6, [10, 0]));
      await wait(10);
    };
    await choose(20);
    network(4, groups("add", { groupid: 21658, groupname: "" }, 30), 0x1234);
    await wait(250);
    ok("chosen and then the group: channel bound, no alarm", states("channel").length === 1 && !states("offline").length, said.slice(-3));
    const n1 = sent.length;
    radio(raw(scanBody(22)));
    await wait();
    ok("channel 1 done: time to choose the next one", notes("choosing").length === 1 && sent.length === n1, log.slice(-4));
    await choose(21);
    await wait(250);
    ok("chosen and then silence: says once that the remote is offline", states("offline").length === 1 && states("offline")[0].name === "Remote" && /batteries/.test(states("offline")[0].message) && states("channel").length === 1, said.slice(-4));
    await wait(80);
    await choose(23);
    command("stop");
    await wait(250);
    ok("closed right after the choice: no late alarm", states("offline").length === 1 && said.at(-1).state === "closed" && said.at(-1).channels.join() === "1", said.slice(-3));
    await g.stop();
  }
  {
    slow = 40;
    const g = await create();
    command("start", "10");
    await wait(15);
    command("stop");
    await wait(200);
    slow = 0;
    ok("closed while opening: the last word is off", policies.at(-1)[1] === 0 && filter === 1 && passes.at(-1) === 0 && !g.isOpen && !states("open").length, { policies, passes, said });
    await g.stop();
  }
  {
    refusedPolicy = 5;
    const g = await opened();
    ok("a firmware that refuses the policy: says so and stays off", !g.isOpen && states("error").length === 1 && /5/.test(states("error")[0].message) && filter === 1, said);
    refusedPolicy = 0;
    await g.stop();
  }
  {
    const g = await opened();
    refusedPolicy = 2;
    command("stop");
    await wait();
    ok("if it cannot be put back it says so", states("error").some((d) => /still listening/.test(d.message)) && said.at(-1).state === "closed", said);
    refusedPolicy = 0;
    await g.stop();
  }
  {
    version = { major: 7, minor: 4, patch: 4 };
    const g = await opened();
    ok("old EmberZNet: warns that the remote will never be bound", states("warning").length === 1 && /7\.4\.4/.test(states("warning")[0].message) && said.at(-1).state === "open", said);
    version = { major: 8, minor: 2, patch: 2 };
    await g.stop();
  }
  // saved from the frontend while Zigbee2MQTT is running: it starts by itself
  {
    const real = process.uptime;
    process.uptime = () => 3600;
    const g = await create();
    await wait();
    process.uptime = real;
    ok("saved while Zigbee2MQTT is running: starts by itself", g.isOpen && states("open").length === 1 && states("open")[0].minutes === 20, said);
    await g.stop();
    ok("removed from the frontend: everything put back", !g.isOpen && filter === 1 && policies.at(-1)[1] === 0);
  }
  // another driver
  {
    const g = await create();
    g.zigbee = { zhController: { adapter: {} } };
    command("start", "5");
    await wait();
    ok("not a Silicon Labs coordinator: says so", states("error").length === 1 && /ember/.test(states("error")[0].message) && !g.isOpen, said);
    await g.stop();
  }
  // the real Zigbee2MQTT, without its radio and its broker: the file pasted in the page, saved again, removed
  if (fs.existsSync("/app/dist/controller.js")) {
    const data = (process.env.ZIGBEE2MQTT_DATA = fs.mkdtempSync(join(os.tmpdir(), "zigbee2mqtt-")));
    fs.writeFileSync(
      join(data, "configuration.yaml"),
      'mqtt: {base_topic: zigbee2mqtt, server: "mqtt://localhost"}\nserial: {port: /dev/fake, adapter: ember}\nadvanced: {enable_external_js: true, log_level: error, log_output: [console]}\n',
    );
    const { Controller } = require("/app/dist/controller.js");
    const z2m = new Controller(silent, silent);
    let published = [];
    z2m.mqtt.client = { publishAsync: async (topic, m) => void published.push([topic, JSON.parse(m)]) };
    Object.defineProperty(z2m.zigbee, "zhController", { get: () => controller });
    z2m.zigbee.resolveEntity = () => ({ name: "Remote" });
    await [...z2m.extensions].find((extension) => extension.constructor.name === "ExternalExtensions").start();
    const on = (topic) => published.filter(([t]) => t === `zigbee2mqtt/${topic}`).map(([, m]) => m);
    const page = async (operation, payload) => {
      published = [];
      sent.length = 0;
      z2m.mqtt.onMessage(`zigbee2mqtt/bridge/request/extension/${operation}`, Buffer.from(JSON.stringify(payload)));
      await wait(300);
      return on(`bridge/response/extension/${operation}`)[0]?.status;
    };
    const file = { name: "bilresa-unlock.js", code: fs.readFileSync(join(__dirname, "../extension/bilresa-unlock.js"), "utf8") };
    const real = process.uptime;
    process.uptime = () => 3600;
    const first = await page("save", file);
    ok("pasted in the page of Zigbee2MQTT: it loads and starts to listen", first === "ok" && on("bilresa_unlock")[0]?.state === "open" && filter === 0x0a, published);
    radio(raw(scan));
    await wait();
    ok("and it answers the remote", sent.length === 1 && on("bilresa_unlock").at(-1).state === "found", published);
    const again = await page("save", file);
    radio(raw(scanBody(0x12345679)));
    await wait();
    ok("saved again: the old one ends, the new one answers alone", again === "ok" && on("bilresa_unlock").map((m) => m.state).join() === "closed,open,found" && sent.length === 1, published);
    process.uptime = real;
    const removed = await page("remove", file);
    ok("removed: everything put back", removed === "ok" && on("bilresa_unlock").at(-1).state === "closed" && filter === 1 && policies.at(-1)[1] === 0 && passes.at(-1) === 0, published);
  }
  console.log(`\n${done} checks, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
