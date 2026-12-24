// Tests of extras/bilresa-wheel-tuning.js with the real zigbee-herdsman classes and a fake coordinator. Run by "npm test".
"use strict";

const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

let failed = 0;
let total = 0;
const check = (what, good, detail) => {
  total++;
  if (!good) failed++;
  console.log(`${good ? "ok    " : "FAIL  "}${what}${good || detail === undefined ? "" : `  ${JSON.stringify(detail)}`}`);
};

const herdsman = path.dirname(require.resolve("zigbee-herdsman", { paths: [process.cwd(), "/app", path.join(__dirname, "..")] }));
const { EmberAdapter } = require(path.join(herdsman, "adapter/ember/adapter/emberAdapter.js"));
const script = path.join(__dirname, "../extras/bilresa-wheel-tuning.js");
const originals = { emberVersion: EmberAdapter.prototype.emberVersion, registerFixedEndpoints: EmberAdapter.prototype.registerFixedEndpoints };

const lines = [];
const log = console.log;
const load = (app) => {
  const argv = process.argv[1];
  process.argv[1] = path.join(app, "index.js");
  delete require.cache[require.resolve(script)];
  console.log = (line) => lines.push(line);
  try {
    require(script);
  } finally {
    console.log = log;
    process.argv[1] = argv;
  }
};
const quiet = async (f) => {
  console.log = (line) => lines.push(line);
  try {
    return await f();
  } finally {
    console.log = log;
  }
};

// a coordinator that accepts at most `room` places
const coordinator = (room, refuse) => {
  const config = { 43: 15, 53: 9 };
  const table = [];
  return Object.assign(Object.create(EmberAdapter.prototype), {
    config,
    table,
    multicastTable: [0, 901],
    ezsp: {
      ezspSetConfigurationValue: async (id, value) => (id === 43 && value > room ? 0x35 : ((config[id] = value), 0)),
      ezspGetConfigurationValue: async (id) => [0, config[id]],
      ezspSetMulticastTableEntry: async (index, entry) => (refuse ? 1 : ((table[index] = entry.multicastId), 0)),
    },
  });
};

(async () => {
  // a folder that looks like Zigbee2MQTT and finds the same zigbee-herdsman
  const app = fs.mkdtempSync(path.join(os.tmpdir(), "z2m-"));
  fs.writeFileSync(path.join(app, "package.json"), '{"name":"zigbee2mqtt"}');
  fs.mkdirSync(path.join(app, "node_modules"));
  let root = herdsman;
  while (path.basename(root) !== "zigbee-herdsman") root = path.dirname(root);
  fs.symlinkSync(root, path.join(app, "node_modules/zigbee-herdsman"), "junction");
  const other = fs.mkdtempSync(path.join(os.tmpdir(), "other-"));
  fs.writeFileSync(path.join(other, "package.json"), '{"name":"something-else"}');

  check("zigbee-herdsman still has the two methods", typeof originals.emberVersion === "function" && typeof originals.registerFixedEndpoints === "function");
  load(other);
  check("another program: nothing is touched", EmberAdapter.prototype.emberVersion === originals.emberVersion && !lines.length, lines);

  EmberAdapter.prototype.emberVersion = async () => "version";
  EmberAdapter.prototype.registerFixedEndpoints = async () => "endpoints";
  load(app);
  check("Zigbee2MQTT: loads without errors", !lines.length, lines);

  const a = coordinator(30);
  const version = await quiet(() => a.emberVersion());
  check("takes the biggest table the coordinator accepts", a.config[43] === 30 && a.config[53] === 30, a.config);
  check("the original command still answers", version === "version", version);
  const endpoints = await quiet(() => a.registerFixedEndpoints());
  check("adds the three groups after the built-in ones", a.table.join() === ",,21658,21659,21660" && a.multicastTable.join() === "0,901,21658,21659,21660", a.multicastTable);
  check("the original registration still answers", endpoints === "endpoints", endpoints);
  await quiet(() => a.registerFixedEndpoints());
  check("a second time: no duplicates", a.multicastTable.length === 5, a.multicastTable);

  const b = coordinator(10, true);
  await quiet(() => b.emberVersion());
  check("coordinator with no room: keeps its own table and uses all of it", b.config[43] === 15 && b.config[53] === 15, b.config);
  await quiet(() => b.registerFixedEndpoints());
  check("groups refused: says so and goes on", lines.at(-1).includes("failed") && b.multicastTable.length === 2, lines.at(-1));

  Object.assign(EmberAdapter.prototype, originals);
  console.log(`\n${total} checks, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
