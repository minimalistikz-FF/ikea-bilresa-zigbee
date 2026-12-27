"""A fake Zigbee coordinator and fake BILRESA remotes, for ZHA. ZHA connects to it over TCP and believes it is a real one.

It speaks the serial protocol of Silicon Labs byte by byte, and behaves like EmberZNet 8.2.2 where it matters here:
- its table of group messages remembers each one for about ten seconds and drops those that do not fit; it can be enlarged up to 30, before the network is up;
- it passes on only the groups it has been told to listen to;
- it holds one radio filter, and only matching messages from outside the network get through;
- it writes the delivery status in front of the message, where the library does not look for it.
It runs in a thread of its own: everything goes through the socket, as with a real one. The addresses are invented.
"""
import asyncio
import threading
import time
import traceback

from bellows.ash import AshProtocol, RStackFrame
from bellows.ezsp.v18.commands import COMMANDS
import bellows.types as t

OURS = bytes.fromhex("0807060504030201")
PAN = 0x4242
NETWORK = bytes([1, 2, 3, 4, 5, 6, 7, 8])
GROUP = {1: 21658, 2: 21659, 3: 21660}
BY_ID = {number: (name, tx, rx) for name, (number, tx, rx) in COMMANDS.items()}
REMEMBERS = 10  # seconds


def u16(n):
    return int(n).to_bytes(2, "little")


class Serial(AshProtocol):
    """Our end of the cable."""

    def rst_frame_received(self, frame):
        super().rst_frame_received(frame)
        self._tx_seq = self._rx_seq = 0
        self._write_frame(RStackFrame(version=t.uint8_t(2), reset_code=t.NcpResetCode.RESET_SOFTWARE))
        self._ezsp_protocol.restart()


class Stick:
    def __init__(self, version=(8, 2, 2), channel=25, most=30):
        self.version, self.channel, self.most = version, channel, most
        self.remotes = {}
        self.starts = 0
        self.refuse = set()  # settings to refuse: "filter", "policy"
        self.history = []  # filter, policy, passthrough, answer: in order
        self.sent = []  # answers outside the network
        self.dropped = 0
        self.deaf = 0  # messages the radio filter has kept out
        self.serial = None
        self.restart()

    # --- the thread

    def start(self):
        ready = threading.Event()

        def work():
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            server = self.loop.run_until_complete(self.loop.create_server(lambda: Serial(self), "127.0.0.1", 0))
            self.port = server.sockets[0].getsockname()[1]
            ready.set()
            self.loop.run_forever()

        threading.Thread(target=work, daemon=True).start()
        ready.wait()
        return self

    async def do(self, what):
        """Run a coroutine of this side from the other one."""
        return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(what, self.loop))

    # --- the cable

    def connection_made(self, serial):
        self.serial = serial

    def connection_lost(self, _error):
        self.serial = None

    def eof_received(self):
        pass

    def error_received(self, _code):
        pass

    def restart(self):
        """Everything that is not written for good goes back to normal."""
        self.starts += 1
        self.modern = self.up = False
        self.settings = {0x2B: 15, 0x35: 9, 0x06: 8, 0x0C: 5}
        self.groups = {}
        self.table = []
        self.filter, self.policy, self.passthrough = 1, 0, 0
        self.queue = asyncio.Queue()

    def write(self, data):
        if self.serial is not None:
            self.queue.put_nowait(data)
            if self.queue.qsize() == 1:
                asyncio.ensure_future(self.flush(self.queue))

    async def flush(self, queue):
        while not queue.empty():
            try:
                await self.serial.send_data(queue._queue[0])
            except Exception:  # noqa: BLE001 - the other side has gone
                while not queue.empty():
                    queue.get_nowait()
                return
            queue.get_nowait()

    def say(self, name, *values, raw=None):
        """Something nobody has asked for."""
        number, _, schema = COMMANDS[name]
        body = raw if raw is not None else b"".join(kind(value).serialize() for kind, value in zip(schema.values(), values, strict=True))
        self.write(b"\x00\x90\x01" + u16(number) + body)

    def data_received(self, data):
        try:
            self.command(data)
        except Exception:  # a mistake of this file, not of what is being tested
            traceback.print_exc()

    def command(self, data):
        if not self.modern and data[2] == 0:  # the first question, in the old format: which version are you?
            self.modern = data[3] == 18
            self.write(bytes([data[0], 0x80, 0, 18, 2]) + u16(0x8220))
            return
        number = int.from_bytes(data[3:5], "little")
        name, asks, answers = BY_ID[number]
        args = t.deserialize_dict(data[5:], asks)[0] if isinstance(asks, dict) else {}
        after = []
        known = getattr(self, f"on_{name}", None)
        values = known(after, **args) if known else {}
        if values is None:
            self.write(bytes([data[0], 0x80, 1]) + u16(0x58) + b"\x36\0\0\0")  # invalid command
            return
        body = b""
        for key, kind in answers.items():  # what is not said is zero
            value = values.get(key)
            body += (kind(value) if value is not None else kind.deserialize(bytes(300))[0]).serialize()
        self.write(bytes([data[0], 0x80, 1]) + u16(number) + body)
        for what in after:
            what()

    # --- the commands that matter

    def on_version(self, _after, **_x):
        return {"protocolVersion": 18, "stackType": 2, "stackVersion": 0x8220}

    def on_customFrame(self, _after, **_x):
        return {"status": 1}

    def on_getTokenData(self, _after, **_x):
        return None

    def on_getMfgToken(self, _after, tokenId):
        return {"tokenData": b"\xff" * 8}

    def on_getValue(self, _after, valueId):
        return {"value": u16(436) + bytes([*self.version, 0, 0xAA])} if valueId == 0x11 else {"status": 1}

    def on_getConfigurationValue(self, _after, configId):
        return {"value": self.settings.get(int(configId), 0)}

    def on_setConfigurationValue(self, _after, configId, value):
        if self.up or (configId == 0x2B and value > self.most) or (configId == 0x35 and value > self.settings[0x2B]):
            return {"status": 0x21}
        self.settings[int(configId)] = int(value)
        return {}

    def on_networkInit(self, after, **_x):
        self.up = True
        after.append(lambda: self.say("stackStatusHandler", 0x15))
        return {}

    def on_networkState(self, _after):
        return {"status": 2 if self.up else 0}

    def on_readCounters(self, _after):
        return {"values": [0] * 41}

    on_readAndClearCounters = on_readCounters

    def on_getEui64(self, _after):
        return {"eui64": t.EUI64.deserialize(OURS)[0]}

    def on_getNetworkParameters(self, _after):
        raw = NETWORK + u16(PAN) + bytes([8, self.channel, 0]) + u16(0) + bytes([3]) + (0x07FFF800).to_bytes(4, "little")
        return {"nodeType": 1, "parameters": t.EmberNetworkParameters.deserialize(raw)[0]}

    def on_getCurrentSecurityState(self, _after):
        return {"state": t.EmberCurrentSecurityState(bitmask=t.EmberCurrentSecurityBitmask(4), trustCenterLongAddress=t.EUI64.deserialize(OURS)[0])}

    def on_exportKey(self, _after, context):
        return {"key": t.KeyData(bytes(range(16))), "context": context}

    def on_getNetworkKeyInfo(self, _after):
        return {"network_key_info": t.SecurityManagerNetworkKeyInfo(
            network_key_set=True, alternate_network_key_set=False, network_key_sequence_number=0, alt_network_key_sequence_number=0, network_key_frame_counter=1)}  # fmt: skip

    def on_setMulticastTableEntry(self, _after, index, value):
        self.groups[int(index)] = int(value.multicastId) if value.endpoint else None
        return {}

    def on_setValue(self, _after, valueId, value):
        if valueId == 9:
            if len(value) != 2 or ("filter" in self.refuse and value != b"\x01\x00"):
                return {"status": 0x21}
            self.filter = int.from_bytes(value, "little")
            self.history.append(("filter", self.filter))
        elif valueId == 1:
            self.passthrough = value[0]
            self.history.append(("passthrough", value[0]))
        return {}

    def on_setPolicy(self, _after, policyId, decisionId):
        if policyId == 8:
            if "policy" in self.refuse:
                return {"status": 5}
            self.policy = int(decisionId)
            self.history.append(("policy", self.policy))
        return {}

    def on_sendUnicast(self, after, message_type, nwk, aps_frame, message_tag, message):
        def deliver():
            self.say("messageSentHandler", 0, message_type, nwk, aps_frame, message_tag, b"")
            if nwk == 0 and aps_frame.profileId == 0:
                self.about_itself(aps_frame, bytes(message))
            for remote in self.remotes.values():
                if remote.nwk == nwk:
                    remote.asked(aps_frame, bytes(message))

        after.append(deliver)
        return {"sequence": aps_frame.sequence}

    def about_itself(self, asked, message):
        """ZHA also asks the coordinator what it is."""
        simple = b"\x01\x04\x01\x05\x00\x00\x01\x00\x00\x01\x06\x00"
        answer = {
            2: b"\0\0\0" + bytes([0, 0x40, 0x8E]) + u16(0x1234) + bytes([82]) + u16(82) + u16(0x2C41) + u16(82) + b"\0",
            5: b"\0\0\0\x01\x01",
            4: b"\0\0\0" + bytes([len(simple)]) + simple,
        }.get(int(asked.clusterId), b"\x84")
        aps = t.EmberApsFrame(profileId=0, clusterId=asked.clusterId | 0x8000, sourceEndpoint=0, destinationEndpoint=0, options=0, groupId=0, sequence=0)
        self.say("incomingMessageHandler", 0, aps, 0, t.EUI64.deserialize(OURS)[0], 255, 255, 255, 0, 0, message[:1] + answer)

    def on_sendBroadcast(self, after, destination, aps_frame, message_tag, **_x):
        after.append(lambda: self.say("messageSentHandler", 0, t.EmberOutgoingMessageType.OUTGOING_BROADCAST, destination, aps_frame, message_tag, b""))
        return {}

    def on_sendRawMessageExtended(self, after, message, priority, useCca):
        def deliver():
            to = next((remote for remote in self.remotes.values() if remote.ieee == message[5:13]), None)
            arrived = to is not None and to.rssi > -90
            self.say("rawTransmitCompleteHandler", raw=(0 if arrived else 64).to_bytes(4, "little") + bytes([len(message)]) + bytes(message))
            if arrived:
                to.answered(bytes(message))

        self.sent.append(bytes(message))
        self.history.append(("answer", bytes(message)))
        after.append(deliver)
        return {}

    # --- the radio

    def network(self, remote, cluster, data, group=None, profile=0x0104, ep=1, kind=None):
        """A message inside the network."""
        if group is not None:
            now = time.monotonic()
            self.table = [moment for moment in self.table if now - moment < REMEMBERS]
            if len(self.table) >= self.settings[0x35]:
                self.dropped += 1
                return
            self.table.append(now)
            if group not in self.groups.values():
                return
        remote.counter = (remote.counter + 1) % 256
        aps = t.EmberApsFrame(profileId=profile, clusterId=cluster, sourceEndpoint=ep, destinationEndpoint=ep, options=0, groupId=group or 0, sequence=remote.counter)
        kind = kind if kind is not None else 2 if group is not None else 0  # to a group, or to us
        self.say("incomingMessageHandler", kind, aps, remote.nwk, t.EUI64.deserialize(bytes(8))[0], 255, 255, 200, remote.rssi, 0, data)

    def outside(self, frame, rssi=-39, both=False):
        """A message outside any network: to everyone (0x02) or to us (0x22), from our network (0x08) or from another one (0x04)."""
        long = frame[1] & 0x0C == 0x0C
        ours = int.from_bytes(frame[13:15] if long else frame[7:9], "little") == PAN
        info = t.SlRxPacketInfo.deserialize(bytes(12) + bytes([220]) + t.int8s(rssi).serialize() + bytes(4))[0]
        if both:
            self.say("macPassthroughMessageHandler", 128, info, frame)
        if self.filter != (0x22 if long else 0x02) | (8 if ours else 4) or not self.policy or not self.passthrough:
            self.deaf += 1
            return
        self.say("macFilterMatchMessageHandler", self.filter, 0, info, frame)


class Remote:
    """A BILRESA with firmware 1.8.5, as ZHA users see it (https://github.com/zigpy/zha-device-handlers/issues/4647)."""

    def __init__(self, stick, number, model="09BA"):
        self.stick, self.model = stick, model
        self.ieee = bytes([number, 0x77, 0x66, 0x55, 0x44, 0x33, 0x22, 0x11])
        self.nwk = 0x1200 + number
        self.counter = self.sequence = 0
        self.rssi = -39
        self.online = True
        self.unlocked = 0
        self.heard = []  # what we have been answered, in and out of the network
        self.scan_id = number
        self.selected = 0
        self.told = asyncio.Event()

    @property
    def address(self):
        return ":".join(f"{byte:02x}" for byte in reversed(self.ieee))

    # --- pairing

    async def join(self):
        self.stick.remotes[self.ieee] = self
        self.stick.say("trustCenterJoinHandler", self.nwk, t.EUI64.deserialize(self.ieee)[0], 1, 0, 0)
        await asyncio.sleep(0.1)
        self.announce()

    def announce(self):
        self.stick.network(self, 0x0013, bytes([1]) + u16(self.nwk) + self.ieee + b"\x80", profile=0, ep=0, kind=4)

    def asked(self, aps, data):
        """A question or a command from the coordinator."""
        if not self.online:
            return
        if aps.profileId == 0:
            seq, me = data[:1], u16(self.nwk)
            simple = b"\x01\x04\x01\x06\x00\x01" + bytes([4]) + b"".join(map(u16, (0, 1, 3, 0x20))) + bytes([6]) + b"".join(map(u16, (3, 4, 5, 6, 8, 0x1000)))
            answer = {
                0x0002: b"\x00" + me + bytes([2, 0x40, 128]) + u16(4476) + bytes([127]) + u16(242) + u16(11776) + u16(242) + b"\x00",
                0x0005: b"\x00" + me + b"\x01\x01",
                0x0004: b"\x00" + me + bytes([len(simple)]) + simple,
                0x0021: b"\x00", 0x0022: b"\x00",
            }.get(int(aps.clusterId), b"\x84")  # fmt: skip
            if not aps.clusterId & 0x8000:
                self.stick.network(self, aps.clusterId | 0x8000, seq + answer, profile=0, ep=0)
            return
        control, rest = data[0], data[3:] if data[0] & 4 else data[1:]
        seq, command, body = rest[0], rest[1], rest[2:]
        if control & 3:  # a command of the cluster
            self.heard.append((int(aps.clusterId), command, body))
            self.told.set()
            return
        maker = data[1:3] if control & 4 else b""
        answer = b""
        if command == 0:  # read
            texts = {4: "IKEA of Sweden", 5: self.model}
            for i in range(0, len(body), 2):
                key = int.from_bytes(body[i : i + 2], "little")
                if aps.clusterId == 0 and key in texts:
                    answer += body[i : i + 2] + bytes([0, 0x42, len(texts[key])]) + texts[key].encode()
                elif (aps.clusterId, key) == (0, 7):
                    answer += body[i : i + 2] + b"\x00\x30\x03"
                elif (aps.clusterId, key) == (1, 0x21):
                    answer += body[i : i + 2] + b"\x00\x20\xc8"
                else:
                    answer += body[i : i + 2] + b"\x86"
        elif command in (2, 6):  # write, report
            answer = b"\x00"
        else:
            if command == 0x0B:
                self.heard.append((int(aps.clusterId), "done", body))
                self.told.set()
            return
        self.stick.network(self, aps.clusterId, bytes([0x1C if maker else 0x18]) + maker + bytes([seq, {0: 1, 2: 4, 6: 7}[command]]) + answer)

    # --- the wheel and the button

    def command(self, cluster, command, body=b"", group=None, control=0x01, maker=b"", late=0):
        """`late`: it left this many messages ago, and arrives only now."""
        if not late:
            self.sequence = (self.sequence + 1) % 256
        self.stick.network(self, cluster, bytes([control]) + maker + bytes([(self.sequence - late) % 256, command]) + body, group)

    def wheel(self, level, group, late=0):
        self.command(8, 4, bytes([level]) + u16(1) + b"\x00\x00", group, late=late)

    def click(self, on, group, late=0):
        self.command(6, 1 if on else 0, group=group, late=late)

    def held(self):
        """The next message has left, but does not arrive yet."""
        self.sequence = (self.sequence + 1) % 256

    def clicks(self, number):
        """Two or three."""
        self.command(5, 7, u16(254 + number) + bytes([13, 0]), control=0x05, maker=u16(0x117C))

    # --- Touchlink

    def frame(self, content, to_us, pan=PAN, profile=0xC05E):
        control, to = (0xCC21, OURS) if to_us else (0xC801, b"\xff\xff")
        return u16(control) + b"\x4d\xff\xff" + to + u16(pan) + self.ieee + b"\x0b\x00" + (b"\x03" if to_us else b"\x0b") + u16(0x1000) + u16(profile) + content

    def scan(self, **x):
        self.stick.outside(self.frame(b"\x11\x07\x00" + self.scan_id.to_bytes(4, "little") + b"\x02\x12", False), self.rssi, **x)

    def direct(self, command, body=b""):
        self.stick.outside(self.frame(bytes([0x11, 8, command]) + self.scan_id.to_bytes(4, "little") + body, True), self.rssi)

    def answered(self, frame):
        self.heard.append(("touchlink", frame[30:]))
        self.told.set()

    async def wait_for(self, what, seconds):
        """Wait for an answer that `what` recognises."""
        end = self.stick.loop.time() + seconds
        while True:
            for item in self.heard:
                if what(item):
                    self.heard.remove(item)
                    return item
            if (left := end - self.stick.loop.time()) <= 0:
                return None
            self.told.clear()
            try:
                await asyncio.wait_for(self.told.wait(), left)
            except TimeoutError:
                return None

    async def small_button(self, front=0, after=2, seconds=20):
        """4 presses of the small button, and the front button `front` times: what the real remote does then. The channel it has bound, or None."""
        self.scan_id += 0x01000000
        self.heard.clear()
        self.selected = 0
        self.stick.loop.call_later(after, lambda: setattr(self, "selected", min(front, self.unlocked)))
        end = self.stick.loop.time() + seconds
        while self.stick.loop.time() < end:
            self.scan()
            answer = await self.wait_for(lambda item: item[0] == "touchlink" and item[1][2] == 1, 2)
            if answer is None:
                continue
            await asyncio.sleep(0.3)
            self.direct(2, b"\x00")
            if await self.wait_for(lambda item: item[0] == "touchlink" and item[1][2] == 3, 1) is None:
                continue
            self.direct(6, b"\x0a\x00")
            if not self.online:
                return None
            await asyncio.sleep(1)
            self.announce()
            channel = self.selected + 1
            await asyncio.sleep(0.5)
            self.command(4, 4)  # leave every group
            if await self.wait_for(lambda item: item[0] == 4 and item[1] == "done", 2) is None:
                return None
            self.command(4, 0, u16(GROUP[channel]) + b"\x00")
            if await self.wait_for(lambda item: item == (4, 0, b"\x00" + u16(GROUP[channel])), 2) is None:
                return None
            self.unlocked = max(self.unlocked, channel)
            self.command(3, 0x40, b"\x00\x00")  # blink
            await self.wait_for(lambda item: item[0] == 3, 1)
            return channel
        return None
