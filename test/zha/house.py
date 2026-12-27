"""What a throwaway Home Assistant needs to run the real ZHA on the fake coordinator."""
import asyncio
import json
import pathlib
import shutil

from stick import Remote, Stick

REPO = pathlib.Path(__file__).parent.parent.parent
STAMP = "2026-01-01T00:00:00+00:00"


def entry(domain, data, version=1, minor=1):
    return {
        "created_at": STAMP, "modified_at": STAMP, "data": data, "disabled_by": None, "discovery_keys": {}, "domain": domain, "entry_id": f"test_{domain}",
        "minor_version": minor, "options": {}, "pref_disable_new_entities": False, "pref_disable_polling": False, "source": "user", "subentries": [],
        "title": domain, "unique_id": None, "version": version,
    }  # fmt: skip


def prepare(config, ours=True, **x):
    """Start the coordinator and tell Home Assistant about it, and about the integration unless `ours` is False."""
    stick = Stick(**x).start()
    device = {"path": f"socket://127.0.0.1:{stick.port}", "baudrate": 115200, "flow_control": None}
    entries = [entry("zha", {"device": device, "radio_type": "ezsp"}, 5, 2)] + ([entry("bilresa_zha", {})] if ours else [])
    (config / ".storage").mkdir(exist_ok=True)
    (config / ".storage/core.config_entries").write_text(
        json.dumps({"version": 1, "minor_version": 5, "key": "core.config_entries", "data": {"entries": entries}}), encoding="utf-8"
    )
    shutil.copytree(REPO / "custom_components/bilresa_zha", config / "custom_components/bilresa_zha", dirs_exist_ok=True)
    return stick


async def loaded(hass, domain="zha", seconds=40):
    """Wait until it is running."""
    for _ in range(seconds * 10):
        entries = hass.config_entries.async_entries(domain)
        if entries and entries[0].state.name == "LOADED":
            return entries[0]
        await asyncio.sleep(0.1)
    raise TimeoutError(f"{domain} does not start")


async def pair(hass, stick, number, model="09BA"):
    """Pair a remote the way people do. The remote, and its device in Home Assistant."""
    from homeassistant.components.zha.helpers import get_zha_gateway
    from homeassistant.helpers import device_registry as dr

    zha = await loaded(hass)
    remote = Remote(stick, number, model)
    for i in range(450):
        if i % 150 == 0:  # on a busy computer ZHA may give up halfway: people try again, and so do we
            await stick.do(remote.join())
        device = dr.async_get(hass).async_get_device_by_identifier(("zha", remote.address), zha.entry_id)
        known = next((d for d in get_zha_gateway(hass).application_controller.devices.values() if str(d.ieee) == remote.address), None)
        if device is not None and known is not None and known.is_initialized and known.model == model:
            return remote, device.id
        await asyncio.sleep(0.1)
    raise TimeoutError(f"remote {number} does not pair")
