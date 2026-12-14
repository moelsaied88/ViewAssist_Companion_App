"""Sensor for Wyoming."""

from __future__ import annotations

from functools import reduce
import logging
from typing import TYPE_CHECKING, Any
from datetime import timedelta

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import LIGHT_LUX, PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util.dt import now, parse_datetime

from .const import DOMAIN
from .devices import VASatelliteDevice
from .entity import VASatelliteEntity

if TYPE_CHECKING:
    from homeassistant.components.wyoming import DomainDataItem

UNKNOWN: str = "unknown"

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensor entities."""
    item: DomainDataItem = hass.data[DOMAIN][config_entry.entry_id]
    device: VASatelliteDevice = item.device  # type: ignore[assignment]

    # Setup is only forwarded for satellites
    assert item.device is not None

    entities = [
        WyomingSatelliteSTTSensor(device),
        WyomingSatelliteTTSSensor(device),
        WyomingSatelliteIntentSensor(device),
        WyomingSatelliteOrientationSensor(device),
        WyomingSatelliteBrowserPathSensor(device),
        WyomingSatelliteLastWakeVoteSensor(device),
        WyomingSatelliteWakeMicLevelSensor(device),
        WyomingSatellitePipelineMetricsSensor(device),
    ]

    if capabilities := device.capabilities:
        if capabilities.get("app_version"):
            entities.append(WyomingSatelliteAppVersionSensor(device))
        if capabilities.get("has_battery"):
            entities.append(WyomingSatelliteBatteryLevelSensor(device))
        if device.has_light_sensor():
            entities.append(WyomingSatelliteLightSensor(device))
        if capabilities.get("has_front_camera"):
            entities.append(WyomingSatelliteLastMotionSensor(device))

    async_add_entities(entities)


class WyomingSatelliteSTTSensor(VASatelliteEntity, RestoreSensor):
    """Entity to represent STT sensor for satellite."""

    entity_description = SensorEntityDescription(
        key="stt",
        translation_key="stt",
        icon="mdi:microphone-message",
    )
    _attr_native_value = UNKNOWN

    async def async_added_to_hass(self) -> None:
        """Call when entity about to be added to hass."""
        await super().async_added_to_hass()

        state = await self.async_get_last_state()
        if state is not None:
            self._value_changed(state.state)

        self._device.set_stt_listener(self._value_changed)

    @callback
    def _value_changed(self, value: str) -> None:
        """Call when value changed."""
        if value:
            if len(value) > 254:
                # Limit the length of the value to avoid issues with Home Assistant
                value = value[:252] + ".."
            self._attr_native_value = value
            self.async_write_ha_state()


class WyomingSatelliteTTSSensor(VASatelliteEntity, RestoreSensor):
    """Entity to represent TTS sensor for satellite."""

    entity_description = SensorEntityDescription(
        key="tts", translation_key="tts", icon="mdi:speaker-message"
    )
    _attr_native_value = UNKNOWN

    async def async_added_to_hass(self) -> None:
        """Call when entity about to be added to hass."""
        await super().async_added_to_hass()

        state = await self.async_get_last_state()
        if state is not None:
            self._value_changed(state.state)

        self._device.set_tts_listener(self._value_changed)

    @callback
    def _value_changed(self, value: str) -> None:
        """Call when value changed."""
        if value:
            if len(value) > 254:
                # Limit the length of the value to avoid issues with Home Assistant
                value = value[:252] + ".."
            self._attr_native_value = value
            self.async_write_ha_state()


class WyomingSatelliteIntentSensor(VASatelliteEntity, RestoreSensor):
    """Entity to represent intent sensor for satellite."""

    entity_description = SensorEntityDescription(
        key="intent", translation_key="intent", icon="mdi:message-bulleted"
    )
    _attr_native_value = UNKNOWN

    async def async_added_to_hass(self) -> None:
        """Call when entity about to be added to hass."""
        await super().async_added_to_hass()

        state = await self.async_get_last_state()
        if state is not None:
            self._attr_native_value = state.state
            self.async_write_ha_state()

        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                f"{DOMAIN}_{self._device.device_id}_intent_output",
                self.status_update,
            )
        )

    @callback
    def status_update(self, data: dict[str, Any]) -> None:
        """Update entity."""
        if data and data.get("intent_output"):
            value = str(
                self.get_key("intent_output.response.speech.plain.speech", data)
            )
            if value:
                if len(value) > 254:
                    # Limit the length of the value to avoid issues with Home Assistant
                    value = value[:252] + ".."
                self._attr_native_value = value

            self._attr_extra_state_attributes = data
            self.async_write_ha_state()

    def get_key(
        self, dot_notation_path: str, data: dict
    ) -> dict[str, dict | str | int] | str | int | None:
        """Try to get a deep value from a dict based on a dot-notation."""

        try:
            if "." in dot_notation_path:
                dn_list = dot_notation_path.split(".")
            else:
                dn_list = [dot_notation_path]
            return reduce(dict.get, dn_list, data)  # type: ignore[return-value]
        except (TypeError, KeyError):
            return None


class _WyomingSatelliteDeviceSensorBase(VASatelliteEntity, RestoreSensor):
    """Base class for device sensors."""

    _attr_native_value = 0
    _listener_class = "status_update"

    async def async_added_to_hass(self) -> None:
        """Call when entity about to be added to hass."""
        await super().async_added_to_hass()

        state = await self.async_get_last_state()
        if state is not None:
            if self.entity_description.device_class == SensorDeviceClass.TIMESTAMP:
                self._attr_native_value = self._get_timestamp_from_string(state.state)
            else:
                self._attr_native_value = state.state
            self.async_write_ha_state()

        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                f"{DOMAIN}_{self._device.device_id}_{self._listener_class}",
                self.status_update,
            )
        )

    def _get_native_value(self, value: Any) -> Any:
        """Get the native value from the data."""
        if isinstance(value, (int, float)):
            return value
        if isinstance(value, str):
            if value.isdigit():
                return int(value)
            return value
        return value

    def _get_timestamp_from_string(self, timestamp_str: str) -> Any:
        """Convert timestamp string to datetime object."""
        if timestamp_str.startswith("1970-01-01"):
            return now() - timedelta(days=14)  # Default to a long time ago
        if parsed_time := parse_datetime(timestamp_str):
            if parsed_time > now(parsed_time.tzinfo):
                return now(parsed_time.tzinfo)
            return parsed_time
        return None

    @callback
    def status_update(self, data: dict[str, Any]) -> None:
        """Update entity."""
        if self._listener_class == "status_update":
            if sensors := data.get("sensors"):
                if self.entity_description.key in sensors:
                    if (
                        self.entity_description.device_class
                        == SensorDeviceClass.TIMESTAMP
                    ):
                        # Handle timestamp conversion
                        timestamp_str = sensors[self.entity_description.key]
                        self._attr_native_value = self._get_timestamp_from_string(
                            timestamp_str
                        )
                    else:
                        self._attr_native_value = self._get_native_value(
                            sensors[self.entity_description.key]
                        )
                    self.async_write_ha_state()
        elif self._listener_class == "capabilities_update":
            if self._device.capabilities and self._device.capabilities.get(
                self.entity_description.key
            ):
                self._attr_native_value = self._get_native_value(
                    self._device.capabilities[self.entity_description.key]
                )
                self.async_write_ha_state()


class WyomingSatelliteLightSensor(_WyomingSatelliteDeviceSensorBase):
    """Entity to represent light sensor for satellite."""

    entity_description = SensorEntityDescription(
        key="light",
        translation_key="light_level",
        device_class=SensorDeviceClass.ILLUMINANCE,
        native_unit_of_measurement=LIGHT_LUX,
        suggested_display_precision=0,
    )


class WyomingSatelliteOrientationSensor(_WyomingSatelliteDeviceSensorBase):
    """Entity to represent orientation sensor for satellite."""

    _attr_native_value = UNKNOWN
    entity_description = SensorEntityDescription(
        key="orientation", translation_key="orientation", icon="mdi:screen-rotation"
    )


class WyomingSatelliteBatteryLevelSensor(_WyomingSatelliteDeviceSensorBase):
    """Entity to represent battery level sensor for satellite."""

    entity_description = SensorEntityDescription(
        key="battery_level",
        translation_key="battery_level",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
    )


class WyomingSatelliteBrowserPathSensor(_WyomingSatelliteDeviceSensorBase):
    """Entity to represent browser path sensor for satellite."""

    _attr_native_value = UNKNOWN
    entity_description = SensorEntityDescription(
        key="current_path", translation_key="current_path", icon="mdi:web"
    )


class WyomingSatelliteLastMotionSensor(_WyomingSatelliteDeviceSensorBase):
    """Entity to represent last motion for satellite."""

    _attr_native_value = now() - timedelta(days=14)  # Default to a long time ago
    entity_description = SensorEntityDescription(
        key="last_motion",
        translation_key="last_motion",
        icon="mdi:motion-sensor",
        device_class=SensorDeviceClass.TIMESTAMP,
    )


class WyomingSatelliteAppVersionSensor(_WyomingSatelliteDeviceSensorBase):
    """Entity to represent app version sensor for satellite."""

    _listener_class = "capabilities_update"
    _attr_native_value = UNKNOWN
    entity_description = SensorEntityDescription(
        key="app_version",
        translation_key="app_version",
        icon="mdi:application",
        entity_category=EntityCategory.DIAGNOSTIC,
    )

    async def async_added_to_hass(self) -> None:
        """Invalidate build details immediately when the transport changes."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                f"{DOMAIN}_{self._device.device_id}_connection_update",
                self._connection_update,
            )
        )
        if self._device.connected and self._device.capabilities:
            self.status_update(self._device.capabilities)

    @callback
    def _connection_update(self, connected: bool) -> None:
        """Keep the legacy version state but clear out-of-session build reports."""
        self.async_write_ha_state()

    def _get_native_value(self, value: Any) -> Any:
        """Get the native value from the data."""
        return value if value is not None else UNKNOWN

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return entity attributes."""
        return {
            "app_build": (
                self._device.running_app_build if self._device.connected else None
            ),
            "device_signature": self.get_capability("device_signature"),
            "android_version": self.get_capability("release"),
            "webview_version": self.get_capability("webview_version"),
            "has_battery": self.get_capability("has_battery"),
            "has_front_camera": self.get_capability("has_front_camera"),
            "has_light_sensor": self._device.has_light_sensor(),
            "sensors": self.get_sensor_names(),
            "audio": self.get_capability("audio"),
        }

    def get_capability(self, capability: str) -> Any:
        """Get a specific capability from the device."""
        if self._device.capabilities is None:
            return UNKNOWN
        return self._device.capabilities.get(capability, UNKNOWN)

    def get_sensor_names(self) -> list[str] | None:
        """Get the names of all sensors."""
        if self._device.capabilities and (
            sensors := self._device.capabilities.get("sensors")
        ):
            return [sensor.get("name") for sensor in sensors]
        return None


class WyomingSatellitePipelineMetricsSensor(VASatelliteEntity, SensorEntity):
    """Latest observed Assist turn on this connection, without restored state."""

    entity_description = SensorEntityDescription(
        key="last_pipeline_metrics",
        name="Last Assist run",
        icon="mdi:timer-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
    )

    async def async_added_to_hass(self) -> None:
        """Observe summaries for this satellite only."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                f"{DOMAIN}_{self._device.device_id}_pipeline_metrics",
                self._update,
            )
        )

    @callback
    def _update(self, summary: dict[str, Any]) -> None:
        """Keep the last terminal result even if no agent or TTS was reached."""
        attrs = summary.copy()
        self._attr_native_value = attrs.pop("outcome")
        attrs["recorded_at"] = now().isoformat()
        self._attr_extra_state_attributes = attrs
        self.async_write_ha_state()


class WyomingSatelliteLastWakeVoteSensor(VASatelliteEntity, RestoreSensor):
    """Who answered the last wake word this device took part in or saw, and why.

    The app sends a "wake_vote" custom event after each wake word vote: the
    winning device, this device's role (won, lost, near_miss or did_not_hear),
    the rule that chose and, when the deciding device gave them, the
    contenders with their mic level and wake word score. The state is the
    winner's name; the rest are attributes.
    """

    NO_WINNER = "none"

    entity_description = SensorEntityDescription(
        key="last_wake_vote",
        name="Last wake vote",
        icon="mdi:vote",
        entity_category=EntityCategory.DIAGNOSTIC,
    )
    _attr_native_value = UNKNOWN

    async def async_added_to_hass(self) -> None:
        """Call when entity about to be added to hass."""
        await super().async_added_to_hass()

        state = await self.async_get_last_state()
        if state is not None:
            self._attr_native_value = state.state
            self._attr_extra_state_attributes = dict(state.attributes)
            for attr in ("friendly_name", "icon"):
                self._attr_extra_state_attributes.pop(attr, None)
            self.async_write_ha_state()

        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                f"{DOMAIN}_{self._device.device_id}_wake_vote_update",
                self.status_update,
            )
        )

    def _device_name(self, uuid: str) -> str:
        """Return the Home Assistant name of the satellite with this app uuid."""
        if not uuid:
            return self.NO_WINNER
        dev_reg = dr.async_get(self.hass)
        for item in self.hass.data.get(DOMAIN, {}).values():
            device = getattr(item, "device", None)
            service = getattr(item, "service", None)
            satellite = getattr(getattr(service, "info", None), "satellite", None)
            if device is None or satellite is None:
                continue
            # The app names its satellite "VACA <uuid>".
            if str(satellite.name or "").endswith(uuid):
                if entry := dev_reg.async_get(device.device_id):
                    return entry.name_by_user or entry.name or uuid
        return uuid

    @callback
    def status_update(self, data: dict[str, Any]) -> None:
        """Update entity."""
        if not data or "winner" not in data:
            return
        winner = str(data.get("winner") or "")
        contenders = []
        for contender in data.get("contenders") or []:
            if not isinstance(contender, dict):
                continue
            uuid = str(contender.get("device") or "")
            contenders.append(
                {
                    "name": self._device_name(uuid),
                    "device": uuid,
                    "level_db": contender.get("level_db"),
                    "score": contender.get("score"),
                    "responding": bool(contender.get("responding")),
                    "near_miss": bool(contender.get("near_miss")),
                    "winner": bool(contender.get("winner")),
                }
            )
        self._attr_native_value = self._device_name(winner)[:254]
        self._attr_extra_state_attributes = {
            "role": data.get("role", UNKNOWN),
            "rule": data.get("rule", UNKNOWN),
            "time": data.get("time"),
            "wake_word": data.get("wake_word"),
            "winner_id": winner,
            "decided_here": bool(data.get("master")),
            "contenders": contenders,
        }
        self.async_write_ha_state()


class WyomingSatelliteWakeMicLevelSensor(VASatelliteEntity, RestoreSensor):
    """How loud the last wake word reached this device's wake word engine.

    The app sends a "wake_mic_level" custom event each time it hears its wake
    word. The state is the loudest 80 ms of the wake word after gain control
    and the Mic gain setting, in dBFS, so it moves dB for dB with Mic gain and
    an automation can nudge Mic gain toward a target. The attributes add the
    share of samples clipped, the raw (pre-processing) and calibrated levels
    used to pick which device answers, the Mic gain in force, the wake word
    score and threshold, and whether this device answered.
    """

    entity_description = SensorEntityDescription(
        key="wake_mic_level",
        name="Wake mic level",
        icon="mdi:microphone-settings",
        native_unit_of_measurement="dBFS",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        entity_category=EntityCategory.DIAGNOSTIC,
    )
    _attr_native_value = None

    _ATTRIBUTES = (
        "clipped_pct",
        "raw_dbfs",
        "calibrated_db",
        "mic_gain",
        "score",
        "threshold",
        "wake_word",
        "answered",
        "time",
    )

    async def async_added_to_hass(self) -> None:
        """Call when entity about to be added to hass."""
        await super().async_added_to_hass()

        if (last := await self.async_get_last_sensor_data()) is not None:
            self._attr_native_value = last.native_value
        if (state := await self.async_get_last_state()) is not None:
            self._attr_extra_state_attributes = {
                k: state.attributes[k] for k in self._ATTRIBUTES if k in state.attributes
            }
        self.async_write_ha_state()

        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                f"{DOMAIN}_{self._device.device_id}_wake_mic_level_update",
                self.status_update,
            )
        )

    @callback
    def status_update(self, data: dict[str, Any]) -> None:
        """Update entity."""
        if not data:
            return
        level = data.get("level_dbfs")
        if not isinstance(level, (int, float)):
            return
        self._attr_native_value = round(float(level), 1)
        self._attr_extra_state_attributes = {
            k: data.get(k) for k in self._ATTRIBUTES if k in data
        }
        self.async_write_ha_state()
