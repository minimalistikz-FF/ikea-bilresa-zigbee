// Tests of extras/bilresa-late-messages.js. Run by "npm test" on a plain event bus. In the container of Zigbee2MQTT they run in the real one too: the
// messages go in where the driver puts them, and what counts is what comes out on MQTT.
"use strict";
const fs = require("node:fs");
const os = require("node:os");
const { join } = require("node:path");

const FILE = join(__dirname, "../extras/bilresa-late-messages.js");
const silent = () => {};
const wait = (ms = 30) => new Promise((resolve) => setTimeout(resolve, ms));
let done = 0;
let failed = 0;
let where = "";
const check = (what, good, detail) => {
  done++;
  if (!good) failed++;
  console.log(`${good ? "ok    " : "FAIL  "}${where}: ${what}${good || detail === undefined ? "" : `  ${JSON.stringify(detail)}`}`);
};
let skipped = 0; // time that did not really pass
const clock = Date.now;
Date.now = () => clock() + skipped;

// A house has an event bus, two remotes and another device, a way to load and remove the extension, and says what has come out for a device
const plain = async () => {
  const lines = [];
  let passed = [];
  const bus = new (class {
    emitDeviceMessage(message) {
      passed.push(message);
    }
  })();
  const device = (ieeeAddr, name, model) => ({ ieeeAddr, name, definition: { model } });
  let extension;
  return {
    bus,
    lines,
    bedroom: device("0x01", "Bedroom", "E2490"),
    kitchen: device("0x02", "Kitchen", "E2490"),
    other: device("0x03", "Other", "E1743"),
    load: async () => {
      await extension?.stop();
      const Extension = require(FILE);
      extension = new Extension(null, null, null, null, bus, null, null, null, null, { info: (line) => lines.push(line), error: (line) => lines.push(line) });
      await extension.start();
      return extension;
    },
    remove: () => extension.stop(),
    out: async (name) => {
      const heard = passed.filter((message) => message.device.name === name).map(({ type, data }) => data.level ?? { commandOn: "on", commandOff: "off" }[type]);
      passed = [];
      return heard;
    },
  };
};

const zigbee2mqtt = async () => {
  const data = (process.env.ZIGBEE2MQTT_DATA = fs.mkdtempSync(join(os.tmpdir(), "zigbee2mqtt-")));
  fs.writeFileSync(
    join(data, "configuration.yaml"),
    'mqtt: {base_topic: zigbee2mqtt, server: "mqtt://localhost"}\nserial: {port: /dev/fake, adapter: ember}\nadvanced: {enable_external_js: true, log_level: error, log_output: [console]}\ndevices: {"0x01": {friendly_name: Bedroom}, "0x02": {friendly_name: Kitchen}, "0x03": {friendly_name: Other}}\n',
  );
  const { Controller } = require("/app/dist/controller.js");
  const { default: Device } = require("/app/dist/model/device.js");
  const { default: logger } = require("/app/dist/util/logger.js");
  const lines = [];
  const z2m = new Controller(silent, silent);
  let published = [];
  z2m.mqtt.client = { publishAsync: async (topic, m) => void published.push([topic, m ? JSON.parse(m) : m]) };
  const find = (name) => [...z2m.extensions].find((extension) => extension.constructor.name === name);
  await find("Receive").start();
  await find("ExternalExtensions").start();
  const device = async (ieeeAddr, modelID) => {
    const zh = { ieeeAddr, modelID, type: "EndDevice", manufacturerName: "IKEA of Sweden", interviewed: true, interviewState: "SUCCESSFUL", customClusters: {}, meta: {}, getEndpoint: () => undefined, save: silent };
    zh.endpoints = [{ ID: 1, deviceID: 2080, profileID: 260, inputClusters: [0, 1, 3], outputClusters: [3, 4, 6, 8], getDevice: () => zh, supportsInputCluster: () => false, supportsOutputCluster: () => false }];
    const result = new Device(zh);
    await result.resolveDefinition();
    return result;
  };
  const page = async (operation) => {
    published = [];
    z2m.mqtt.onMessage(`zigbee2mqtt/bridge/request/extension/${operation}`, Buffer.from(JSON.stringify({ name: "bilresa-late-messages.js", code: fs.readFileSync(FILE, "utf8") })));
    await wait(300);
    const answer = published.find(([topic]) => topic === `zigbee2mqtt/bridge/response/extension/${operation}`)?.[1]?.status;
    published = [];
    if (answer !== "ok") throw new Error(`the page says ${answer}`);
  };
  logger.info = (line) => String(line).startsWith("BILRESA in order") && lines.push(line);
  logger.error = (line) => lines.push(line);
  return {
    bus: z2m.zigbee.eventBus,
    lines,
    bedroom: await device("0x01", "09BA"),
    kitchen: await device("0x02", "09BA"),
    other: await device("0x03", "TRADFRI on/off switch"),
    load: async () => {
      await page("save");
      const loaded = [...z2m.extensions].filter((extension) => extension.constructor.name === "BilresaInOrder");
      if (loaded.length !== 1) throw new Error(`loaded ${loaded.length} times`);
      return loaded[0];
    },
    remove: () => page("remove"),
    out: async (name) => {
      await wait();
      const heard = published.filter(([topic]) => topic === `zigbee2mqtt/${name}`).map(([, m]) => (m.action === "brightness_move_to_level" ? m.action_level : m.action));
      published = [];
      return heard;
    },
  };
};

const tests = async ({ bus, lines, bedroom, kitchen, other, load, remove, out }) => {
  check("it knows the remote", bedroom.definition?.model === "E2490" && other.definition?.model === "E1743", [bedroom.definition?.model, other.definition?.model]);
  const send = (device, number, cluster, type, data, groupID, meta) =>
    bus.emitDeviceMessage({ device, type, cluster, data, groupID, linkquality: 40, endpoint: device.zh?.endpoints[0], meta: meta ?? { zclTransactionSequenceNumber: number & 255, rawData: Buffer.from([1, number & 255, 0]) } });
  const wheel = (number, level, device = bedroom, groupID = 21658, meta) => send(device, number, "genLevelCtrl", "commandMoveToLevel", { level, transtime: 10 }, groupID, meta);
  const click = (number, on, device = bedroom, groupID = 21658) => send(device, number, "genOnOff", on ? "commandOn" : "commandOff", {}, groupID);
  const later = (ms) => (skipped += ms);
  const says = async (what, expected, name = "Bedroom") => {
    const heard = await out(name);
    check(what, heard.join() === expected, heard);
  };

  const row = (first) => {
    wheel(first, 45);
    for (const [number, level] of [[2, 101], [3, 157], [4, 227], [5, 255], [1, 17], [6, 255], [7, 255]]) wheel(first + number, level); // prettier-ignore
  };
  row(32);
  await says("without the extension an old level gets through", "45,101,157,227,255,17,255,255");
  let extension = await load();
  later(60000);
  row(52);
  await says("the old level is stopped, the others pass in the same order", "45,101,157,227,255,255,255");
  later(20000);
  wheel(60, 30, bedroom, 21659);
  for (const [number, level] of [[63, 156], [61, 86], [62, 142], [64, 226]]) wheel(number, level, bedroom, 21659); // prettier-ignore
  await says("two old levels on channel 2: no turn back and forth", "30,156,226");
  later(20000);
  wheel(100, 60);
  click(102, true);
  wheel(101, 88);
  await says("a level older than a click: stopped", "60,on");
  wheel(103, 102);
  click(105, false);
  click(104, true);
  wheel(106, 116);
  await says("a click always passes, even late, and the wheel goes on", "102,off,on,116");
  later(20000);
  for (const [number, level] of [[254, 60], [256, 88], [255, 74], [257, 102]]) wheel(number, level); // prettier-ignore
  await says("the numbers start again after 255", "60,88,102");
  wheel(200, 130, kitchen);
  wheel(2, 116);
  wheel(201, 144, kitchen);
  await says("two remotes at once: a counter for each", "116");
  later(5100);
  wheel(3, 200, kitchen);
  wheel(4, 214, kitchen);
  await says("new batteries, the numbers start again: passes at once", "200,214", "Kitchen");
  wheel(120, 100, kitchen);
  await says("far ahead: passes", "100", "Kitchen");
  click(9, true, other, 901);
  click(8, false, other, 901);
  await says("the other devices are left alone", "on,off", "Other");
  later(20000);
  wheel(20, 60);
  send(bedroom, 200, "genBasic", "readResponse", {}, 0);
  wheel(21, 74);
  check("an answer, which has the number of our question, does not count", (await out("Bedroom")).filter(Boolean).join() === "60,74");
  wheel(22, 88, bedroom, 21658, { rawData: Buffer.alloc(3) });
  await says("a message without a number passes", "88");
  const { late } = extension;
  extension.late = () => {
    throw new Error("broken");
  };
  wheel(23, 102);
  extension.late = late;
  await says("if it breaks, the messages pass", "102");
  check("and it says so", lines.at(-1) === "BILRESA in order: broken", lines.at(-1));

  later(20000);
  await wait(3100); // the end of the last gesture
  lines.length = 0;
  for (const [number, level] of [[30, 45], [31, 59], [32, 73]]) {
    wheel(number, level);
    await wait(290);
  }
  await wait(3000);
  check("a gesture without problems: nothing in the log", !lines.length, lines);
  later(20000);
  wheel(40, 45);
  await wait(290);
  for (const [number, level] of [[42, 101], [41, 17], [45, 157]]) wheel(number, level); // prettier-ignore
  await wait(3200);
  check("a gesture with problems: one line, with the right numbers", lines.join() === "BILRESA in order: Bedroom: 4 messages, 2 had been waiting, 1 came late, 2 never came, signal from 40 to 40", lines);

  await out("Bedroom");
  extension = await load();
  later(20000);
  wheel(51, 45);
  wheel(53, 101);
  wheel(52, 17);
  await says("loaded again: one is at work", "45,101");
  await remove();
  check("removed: everything is as before", !Object.hasOwn(bus, "emitDeviceMessage"));
  later(20000);
  wheel(61, 45);
  wheel(63, 101);
  wheel(62, 17);
  await says("and the old level gets through again", "45,101,17");
};

(async () => {
  where = "plain bus";
  await tests(await plain());
  if (fs.existsSync("/app/dist/controller.js")) {
    where = "Zigbee2MQTT";
    await tests(await zigbee2mqtt());
  }
  console.log(`\n${done} checks, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})().catch((error) => {
  console.log("FAIL  ", error);
  process.exit(1);
});
