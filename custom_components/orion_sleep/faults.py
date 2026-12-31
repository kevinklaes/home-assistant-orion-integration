"""Plain-language names and advice for the hub's safety codes.

The identifiers come from the hub firmware's *local* protocol. It is not
live-verified that the cloud's ``status.safety.error_codes`` uses them; any
code not listed here is shown raw, so nothing is hidden if it does not.

Standard library only, with no relative imports: the tests load this file by
path, without Home Assistant. Every function here is pure and never raises.
"""

from __future__ import annotations

from typing import Any

# Hub identifier -> (name, advice). "Left" and "right" are the hub's own sides,
# not mapped to zone_a/zone_b.
FAULTS: dict[str, tuple[str, str]] = {
    "PUMP_OFF_TEC_ON": (
        "Heating/cooling on without the pump",
        "Switch the bed off, so that it doesn't heat or cool while the water stands "
        "still. Then look at the water and the hoses.",
    ),
    "FAN_OFF_TEC_ON": (
        "Heating/cooling on without the fan",
        "Switch the bed off and clear anything that covers the hub's vents before you "
        "use it again.",
    ),
    "PUMP_CURRENT": (
        "Unexpected pump current",
        "Top up the water if it is low and straighten any bent hose. Ask Orion for help "
        "if the pump keeps reporting this.",
    ),
    "FAN_RPM_OUT_OF_RANGE": (
        "Fan too fast or too slow",
        "Take bedding and dust away from the vents, then restart the hub.",
    ),
    "NTC_MIN_TEMP_CUTOFF": (
        "Low temperature cut-off",
        "Leave the bed alone for a while, then restart the hub. Contact Orion if this "
        "happens repeatedly.",
    ),
    "NTC_MAX_TEMP_CUTOFF": (
        "High temperature cut-off",
        "Switch the bed off and let it cool down. Look at the water before the next use, "
        "and contact Orion if it happens again.",
    ),
    "CB_MAX_TEMP_CUTOFF": (
        "Control board too hot",
        "Switch the bed off until the hub has cooled down. Bedding or furniture against "
        "the vents keeps the heat in.",
    ),
    "ANGLE_Z_OUT_OF_RANGE": (
        "Hub is tilted",
        "Move the hub to a level spot where it doesn't lean to any side.",
    ),
    "NO_IB_VERSION": (
        "Panel board version unreadable",
        "Restart the hub, and contact Orion if the version still can't be read.",
    ),
    "IB_COMM_NOT_OK": (
        "No contact with the panel board",
        "Restart the hub, and contact Orion if its two boards still don't talk to each other.",
    ),
    "FLASH_NOT_OK": (
        "Flash storage fault",
        "Restart the hub once. If the storage fault stays, only Orion can help.",
    ),
    "ACCEL_NOT_OK": (
        "Tilt sensor fault",
        "Restart the hub, and contact Orion if the tilt sensor still reports a fault.",
    ),
    "ADC_NOT_OK": (
        "Temperature converter fault",
        "Don't rely on the temperatures shown. Switch the bed off and restart the hub; "
        "if the code stays, leave the bed off and contact Orion.",
    ),
    "AMBIENT_SENSOR_NOT_OK": (
        "Room sensor fault",
        "Restart the hub, and contact Orion if the room sensor still reports a fault.",
    ),
    "MANUAL_ERROR_COMMAND": (
        "Error raised by a command",
        "A command told the hub to report an error, so nothing needs to be broken. A "
        "restart ends it.",
    ),
    "PTC_FAULT_DETECTED": (
        "PTC protection fault",
        "Switch the bed off, pull the hub's plug and ask Orion before you use it again.",
    ),
    "RTEC_FAULT_DETECTED": (
        "Right heating/cooling module faulty",
        "Switch the bed off and restart the hub. If the fault is still there, tell Orion "
        "that it is the right module.",
    ),
    "LTEC_FAULT_DETECTED": (
        "Left heating/cooling module faulty",
        "Switch the bed off and restart the hub. If the fault is still there, tell Orion "
        "that it is the left module.",
    ),
}
UNKNOWN_FAULT_ADVICE = (
    "This integration doesn't know this code. Restart the hub, and give the code to "
    "Orion if it shows up again."
)

MAX_TEXT_LENGTH = 255


def describe(code: Any) -> tuple[str, str] | None:
    """``(name, advice)`` for a hub identifier; ``None`` for anything else.

    Matching ignores letter case and surrounding whitespace.
    """
    if not isinstance(code, str):
        return None
    return FAULTS.get(code.strip().upper())


def fault_names(codes: Any) -> list[str] | None:
    """One name per code, in order; an unknown code stays as ``str(code)``."""
    if not isinstance(codes, list):
        return None
    names = []
    for code in codes:
        found = describe(code)
        names.append(found[0] if found else str(code))
    return names


def fault_advice(codes: Any) -> list[str] | None:
    """One piece of advice per code, in order; unknown codes get the general advice."""
    if not isinstance(codes, list):
        return None
    advice = []
    for code in codes:
        found = describe(code)
        advice.append(found[1] if found else UNKNOWN_FAULT_ADVICE)
    return advice


def with_fault_names(attrs: dict | None, codes: Any) -> dict | None:
    """``attrs`` plus ``names`` and ``advice`` when ``codes`` is a list; else ``attrs`` as given."""
    if not isinstance(codes, list):
        return attrs
    return {
        **(attrs if isinstance(attrs, dict) else {}),
        "names": fault_names(codes),
        "advice": fault_advice(codes),
    }


def problem_state(problem_text: str | None, codes: Any) -> str | None:
    """The first known fault name among ``codes`` (cut to 255); else ``problem_text``.

    A non-empty code list always means a problem is present, so
    ``problem_text`` is then Orion's descriptions, the raw codes or the
    no-details text; ``OK`` and ``None`` only pass through with no known code.
    """
    if isinstance(codes, list):
        for code in codes:
            found = describe(code)
            if found:
                return found[0][:MAX_TEXT_LENGTH]
    return problem_text


def with_error_names(attrs: dict | None) -> dict | None:
    """``device_problem`` attributes plus ``error_names`` when ``error_codes`` is a list."""
    if not isinstance(attrs, dict):
        return attrs
    codes = attrs.get("error_codes")
    if not isinstance(codes, list):
        return attrs
    return {**attrs, "error_names": fault_names(codes)}
