// Prepares an "ember" Zigbee coordinator for the IKEA BILRESA scroll wheel (E2490).
// https://github.com/minimalistikz-FF/ikea-bilresa-zigbee (MIT)
//
// 1. More room for group messages. While you turn it, the wheel sends a group message about every 0.3 seconds. The coordinator remembers each of
//    them for about ten seconds, and with the default settings it accepts 9: the next ones are dropped, and the wheel seems frozen for 6 to 9 seconds.
//    This asks the coordinator for a bigger table. That is only possible right after it restarts, before the network is up, so it has to happen
//    while Zigbee2MQTT is starting. An external extension would be too late.
// 2. The groups of the three channels (21658, 21659, 21660) are listened to from the start. Zigbee2MQTT learns a group from its first message, which
//    is lost: after every restart the first click or the first turn of each channel did nothing.
//
// How to use it (Docker): put this file in a folder, mount the folder on /preload and set NODE_OPTIONS=--require=/preload/bilresa-wheel-tuning.js.
// See docs/wheel-freezes.md. Nothing is written to the coordinator for good: remove NODE_OPTIONS and restart, and everything is as before.
// If something does not match, for example after an update, Zigbee2MQTT starts anyway and the log says "bilresa-wheel-tuning: ... failed".
"use strict";

const SIZES = [100, 60, 40, 30, 20]; // the first one the coordinator accepts; 6 bytes each. Default: 15, of which 9 can be used by incoming messages
const GROUPS = [21658, 21659, 21660];

const say = (text) => console.log(`bilresa-wheel-tuning: ${text}`);

const { isMainThread } = require("node:worker_threads");
const { dirname, join } = require("node:path");

const app = dirname(process.argv[1] ?? "");
let isZigbee2mqtt = false;
try {
  isZigbee2mqtt = isMainThread && require(join(app, "package.json")).name === "zigbee2mqtt";
} catch {
  // node was started for something else
}

if (isZigbee2mqtt) {
  try {
    const herdsman = dirname(require.resolve("zigbee-herdsman", { paths: [app] }));
    const { EmberAdapter } = require(join(herdsman, "adapter/ember/adapter/emberAdapter.js"));
    const { EzspConfigId } = require(join(herdsman, "adapter/ember/ezsp/enums.js"));
    const version = EmberAdapter.prototype.emberVersion;
    if (typeof version !== "function" || EzspConfigId.BROADCAST_TABLE_SIZE !== 43 || EzspConfigId.NEW_BROADCAST_ENTRY_THRESHOLD !== 53) {
      throw new Error("Zigbee2MQTT has changed");
    }
    // emberVersion is the first command after the coordinator restarts: settings can be changed right after it
    EmberAdapter.prototype.emberVersion = async function (...x) {
      const result = await version.apply(this, x);
      try {
        for (const size of SIZES) {
          if ((await this.ezsp.ezspSetConfigurationValue(EzspConfigId.BROADCAST_TABLE_SIZE, size)) === 0) break;
        }
        const [, size] = await this.ezsp.ezspGetConfigurationValue(EzspConfigId.BROADCAST_TABLE_SIZE);
        await this.ezsp.ezspSetConfigurationValue(EzspConfigId.NEW_BROADCAST_ENTRY_THRESHOLD, size);
        const [, threshold] = await this.ezsp.ezspGetConfigurationValue(EzspConfigId.NEW_BROADCAST_ENTRY_THRESHOLD);
        say(`room for ${size} group messages, ${threshold} of them for incoming ones`);
      } catch (error) {
        say(`bigger table failed (${error?.message})`);
      }
      return result;
    };
    // after the built-in groups come ours; Zigbee2MQTT keeps the list in multicastTable, in the same order as the coordinator
    const register = EmberAdapter.prototype.registerFixedEndpoints;
    if (typeof register !== "function") throw new Error("Zigbee2MQTT has changed: not listening to the groups");
    EmberAdapter.prototype.registerFixedEndpoints = async function (...x) {
      const result = await register.apply(this, x);
      const ready = [];
      try {
        for (const group of GROUPS) {
          if (this.multicastTable.includes(group)) continue;
          const status = await this.ezsp.ezspSetMulticastTableEntry(this.multicastTable.length, { multicastId: group, endpoint: 1, networkIndex: 0 });
          if (status !== 0) throw new Error(`group ${group}, status ${status}`);
          this.multicastTable.push(group);
          ready.push(group);
        }
        say(`listening to groups ${ready.join(", ")}`);
      } catch (error) {
        say(`listening to the groups failed (${error?.message})`);
      }
      return result;
    };
  } catch (error) {
    say(`failed (${error?.message})`);
  }
}
