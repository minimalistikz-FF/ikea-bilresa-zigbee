"""IKEA BILRESA scroll wheel (E2490) in Zigbee mode, on ZHA.

https://github.com/minimalistikz-FF/ikea-bilresa-zigbee (MIT)

ZHA already receives the wheel. What it lacks is added here, without touching its database:
- the channel. ZHA drops the group of each message, the only thing that tells the three channels apart. Here every message of the remote also becomes
  a `bilresa_zha_event`, with the same words Zigbee2MQTT uses (remote.py);
- the groups of the three channels, listened to from the start: a Silicon Labs coordinator passes on only the groups it has been told about;
- more room for group messages, or the wheel freezes after three seconds of turning (tuning.py);
- the unlock of channels 2 and 3 without a bulb (unlock.py);
- a wheel that does not jump when the signal is weak: a level that arrives after a newer one is left out (remote.py).
"""

from __future__ import annotations

import asyncio
from datetime import timedelta
from importlib import import_module
import logging
import time
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED, ConfigEntry, ConfigEntryState
from homeassistant.core import HassJob, HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_track_time_interval

from . import tuning
from .const import DOMAIN, EVENT, GROUPS, LEVEL, ZHA, is_wheel
from .remote import Frame, Order, action
from .unlock import Unlock

_LOGGER = logging.getLogger(__name__)
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
MINUTES = vol.Schema({vol.Optional("minutes", default=20): vol.All(vol.Coerce(int), vol.Range(min=1, max=30))})


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Home Assistant is starting. ZHA is not a dependency on purpose: the table has to be asked for before ZHA connects."""
    await hass.async_add_import_executor_job(tuning.install)

    def bilresa() -> Bilresa:
        if (entry := next(iter(hass.config_entries.async_loaded_entries(DOMAIN)), None)) is None:
            raise HomeAssistantError("The IKEA BILRESA integration is not loaded")
        return entry.runtime_data

    async def unlock(call: ServiceCall) -> None:
        await bilresa().unlock(call.data["minutes"])

    async def stop(_call: ServiceCall) -> None:
        await bilresa().stop_unlock()

    hass.services.async_register(DOMAIN, "unlock", unlock, schema=MINUTES)
    hass.services.async_register(DOMAIN, "stop", stop)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Start following ZHA."""
    await hass.async_add_import_executor_job(tuning.install)
    entry.runtime_data = bilresa = Bilresa(hass)

    @callback
    def changed(_change, other: ConfigEntry) -> None:
        if other.domain == ZHA:
            entry.async_create_task(hass, bilresa.follow())

    entry.async_on_unload(async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, changed))
    entry.async_on_unload(async_track_time_interval(hass, bilresa.follow, timedelta(minutes=1)))
    # Not at the stop event: ZHA closes the coordinator then, and a command that meets it halfway never comes back
    entry.async_on_unload(hass.async_add_shutdown_job(HassJob(bilresa.stop_unlock, "BILRESA unlock", cancel_on_shutdown=False)))
    await bilresa.follow()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Leave ZHA as it was. The bigger table stays until ZHA restarts, and does no harm."""
    await entry.runtime_data.stop_unlock()
    entry.runtime_data.detach()
    tuning.uninstall()
    return True


class Bilresa:
    """Sits between the radio and ZHA, and only listens."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Nothing happens until ZHA is there."""
        self.hass = hass
        self.app = None
        self.zha: ConfigEntry | None = None
        self.unlocking: Unlock | None = None
        self.restarted = False
        self.last: tuple[Any, float] = (None, 0)
        self.orders: dict[Any, Order] = {}

    # --- ZHA comes and goes: it makes a new radio object every time it starts

    async def follow(self, _now=None) -> None:
        """Attach to the radio ZHA is using now, if it is another one, and make sure that we hear the groups."""
        zha = next((e for e in self.hass.config_entries.async_entries(ZHA) if e.state is ConfigEntryState.LOADED), None)
        app = self._radio() if zha else None
        if app is not self.app:
            self.detach()
            if app is not None:
                self.attach(app, zha)
        if app is None:
            return
        await self._listen_to_groups(app)
        if tuning.missed(app) and not self.restarted and self.app is app:
            # ZHA was running before us, as it happens the first time: only a restart of the coordinator makes room. Once, whatever comes of it.
            self.restarted = True
            _LOGGER.info("Restarting ZHA once, to make room for the messages of the wheel")
            self.hass.config_entries.async_schedule_reload(zha.entry_id)

    def _radio(self):
        # Not a normal import: Home Assistant would want ZHA among the dependencies, and start it before us (see async_setup)
        helpers = import_module("homeassistant.components.zha.helpers")
        try:
            return helpers.get_zha_gateway(self.hass).application_controller
        except (ValueError, AttributeError):
            return None

    async def _listen_to_groups(self, app) -> None:
        # Silicon Labs only, and not with the firmware that passes on every group. The other radios pass them all on by themselves.
        if (table := getattr(app, "multicast", None)) is None:
            return
        for group in GROUPS:
            try:
                async with asyncio.timeout(10):
                    status = await table.subscribe(group)
            except Exception as error:  # noqa: BLE001 - the coordinator may be going away; in a minute we try again
                _LOGGER.debug("Group %s: %r", group, error)
                return
            if int(status) != 0:
                _LOGGER.warning("The coordinator has no room to listen to group %s: %r", group, status)

    def attach(self, app, zha: ConfigEntry) -> None:
        """Every message passes through here on its way to ZHA."""
        original = app.packet_received

        def packet_received(packet) -> None:
            try:
                taken = self.received(packet)
            except Exception:  # ZHA must get its messages whatever happens here
                _LOGGER.exception("Reading a message")
                taken = False
            if not taken:
                original(packet)

        app.packet_received = packet_received
        self.app, self.zha = app, zha

    def detach(self) -> None:
        """The radio has gone, or we are leaving."""
        if self.unlocking is not None:
            self.unlocking.abandon()
            self.unlocking = None
        if self.app is not None:
            vars(self.app).pop("packet_received", None)  # the method of the class shows through again
        self.app = self.zha = None

    # --- Messages

    def received(self, packet) -> bool:
        """A message from the Zigbee network. True if it was for the bulb we are playing, and ZHA must not see it."""
        if packet.src is None or packet.src_ep == 0 or packet.dst_ep == 0:
            return False
        try:
            device = self.app.get_device_with_address(packet.src)
        except KeyError:
            return False
        if not is_wheel(getattr(device, "model", None)):
            return False
        data = packet.data.serialize()
        try:
            frame = Frame(data)
        except ValueError:
            return False
        group = int(packet.dst.address) if packet.dst.addr_mode.name == "Group" else None
        if (said := action(packet.cluster_id, frame, group)) is not None:
            late = self.orders.setdefault(device.ieee, Order()).late(frame.sequence, time.monotonic())
            if late and packet.cluster_id == LEVEL:
                # the newer level already contains these notches. A click passes even late: it counts
                _LOGGER.debug("An old level of the wheel has arrived after a newer one, left out: %s", said)
            else:
                self.fire(device, said, (device.ieee, packet.cluster_id, data))
            return False
        return self.unlocking is not None and group is None and self.unlocking.asked(device, packet, frame)

    def fire(self, device, said: dict[str, Any], message) -> None:
        """Tell the automations."""
        now = time.monotonic()
        if message == self.last[0] and now - self.last[1] < 1:
            return  # the same message by another way: its sequence number is the same too
        self.last = (message, now)
        self.hass.bus.async_fire(EVENT, {"device_id": self.device_id(device), "device_ieee": str(device.ieee), **said})
        if self.unlocking is not None:
            self.unlocking.heard(device)

    def _entry(self, device) -> dr.DeviceEntry | None:
        registry, identifier = dr.async_get(self.hass), (ZHA, str(device.ieee))
        if hasattr(registry, "async_get_device_by_identifier"):
            return registry.async_get_device_by_identifier(identifier, self.zha.entry_id)
        return registry.async_get_device(identifiers={identifier})

    def device_id(self, device) -> str | None:
        """The device in Home Assistant."""
        entry = self._entry(device)
        return entry.id if entry else None

    def name(self, device) -> str:
        """The name you have given it."""
        entry = self._entry(device)
        return (entry.name_by_user or entry.name) if entry else "The remote"

    # --- Unlock

    async def unlock(self, minutes: int) -> None:
        """Play the bulb for a while."""
        await self.follow()
        if self.app is None:
            raise HomeAssistantError("ZHA is not running")
        if self.unlocking is None or not self.unlocking.is_open:
            self.unlocking = Unlock(self.hass, self.app, self.name)
        await self.unlocking.open(minutes)

    async def stop_unlock(self) -> None:
        """End it early."""
        if self.unlocking is not None:
            await self.unlocking.close()
