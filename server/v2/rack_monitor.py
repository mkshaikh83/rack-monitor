#!/usr/bin/env python3
"""Checkmk checks for room temperature, humidity and rack power.

Check API v2 version: use this on Checkmk 2.4 and later, including 2.5.
(It also works on 2.3. For 2.0 to 2.2 use server/v1/rack_monitor.py.)

Install on the Checkmk server, as the site user, at
    ~/local/lib/python3/cmk_addons/plugins/rack_monitor/agent_based/rack_monitor.py
then run:  omd restart; cmk -II <host>; cmk -R
(the restart makes the web UI's discovery helper load the new plugin).

The agent plugin sends one line per section: "<value> <age in seconds>".
The age is optional; without it the stale-data check is skipped.
"""

from cmk.agent_based.v2 import (
    AgentSection,
    CheckPlugin,
    Metric,
    Result,
    Service,
    State,
    check_levels,
    render,
)

# ---- CONFIGURATION ----------------------------------------------------------
# Levels are (warn, crit). Upper levels alert when the value rises to them,
# lower levels when it falls to them.
TEMPERATURE_UPPER = (30.0, 35.0)     # degrees C
TEMPERATURE_LOWER = (10.0, 5.0)      # cold-weather alert (suggested values)
HUMIDITY_UPPER = (75.0, 80.0)        # percent
HUMIDITY_LOWER = (25.0, 15.0)        # suggested values
POWER_UPPER = (480, 500)             # watts

# Time-of-day tariff, pence per kWh. The cheap rate applies from NIGHT_START
# up to (not including) NIGHT_END, in hours of the day (0 = midnight).
DAY_PENCE_PER_KWH = 28.12
NIGHT_PENCE_PER_KWH = 8.57
NIGHT_START_HOUR = 0
NIGHT_END_HOUR = 5
COST_LEVELS = (80, 100)              # per month; drawn on the graph only, no alert

# No fresh data for this long -> WARN / CRIT (seconds).
STALE_AFTER = (120, 300)
# -----------------------------------------------------------------------------


def _fixed(levels):
    """API v2 expects levels as ("fixed", (warn, crit))."""
    return ("fixed", levels)


def _average_pence_per_kwh():
    """Blended price over a full day, so the estimate does not jump at the
    tariff changeover. It assumes the rack draws the same power all day."""
    night_hours = (NIGHT_END_HOUR - NIGHT_START_HOUR) % 24
    day_hours = 24 - night_hours
    return (night_hours * NIGHT_PENCE_PER_KWH + day_hours * DAY_PENCE_PER_KWH) / 24.0


def _to_float(text):
    try:
        return float(text)
    except ValueError:
        return None


def parse_reading(string_table):
    """[['24.3', '5']] -> {'value': 24.3, 'age': 5.0}; [['-']] -> value None."""
    if not string_table or not string_table[0]:
        return None
    row = string_table[0]
    return {
        "value": _to_float(row[0]),
        "age": _to_float(row[1]) if len(row) > 1 else None,
    }


def _no_reading():
    return Result(
        state=State.CRIT,
        summary="No reading available (sensor or data file missing)",
    )


def _freshness(reading):
    """Alert when the Pi is up but the sensor or receiver has stopped updating."""
    age = reading["age"]
    if age is None or age < STALE_AFTER[0]:
        return
    yield Result(
        state=State.CRIT if age >= STALE_AFTER[1] else State.WARN,
        summary="Data is stale, last update %s ago" % render.timespan(age),
    )


def discover_reading(section):
    yield Service()


# ---- Room temperature -------------------------------------------------------
def check_room_temp(section):
    if section["value"] is None:
        yield _no_reading()
        return
    yield from check_levels(
        section["value"],
        levels_upper=_fixed(TEMPERATURE_UPPER),
        levels_lower=_fixed(TEMPERATURE_LOWER),
        metric_name="Temperature",
        render_func=lambda v: "%.1f \N{DEGREE SIGN}C" % v,
    )
    yield from _freshness(section)


# ---- Room humidity ----------------------------------------------------------
def check_room_humidity(section):
    if section["value"] is None:
        yield _no_reading()
        return
    yield from check_levels(
        section["value"],
        levels_upper=_fixed(HUMIDITY_UPPER),
        levels_lower=_fixed(HUMIDITY_LOWER),
        metric_name="Humidity",
        render_func=lambda v: "%.1f%%" % v,
    )
    yield from _freshness(section)


# ---- Rack power and running cost --------------------------------------------
def check_power_usage(section):
    watts = section["value"]
    if watts is None:
        yield _no_reading()
        return
    yield from check_levels(
        watts,
        levels_upper=_fixed(POWER_UPPER),
        metric_name="Wattage",
        render_func=lambda v: "%.0f Watts" % v,
    )
    average = _average_pence_per_kwh()
    cost = round((watts / 1000.0) * 24 * 30 * average / 100.0, 2)
    yield Metric("Cost", cost, levels=COST_LEVELS)
    yield Result(
        state=State.OK,
        summary="\N{POUND SIGN}%.2f p/m (avg %.2f p/kWh: %.2f day, %.2f night)" % (
            cost, average, DAY_PENCE_PER_KWH, NIGHT_PENCE_PER_KWH),
    )
    yield from _freshness(section)


# ---- Registration -----------------------------------------------------------
# API v2 finds plugins by these module-level variable name prefixes.
agent_section_room_temp = AgentSection(
    name="room_temp",
    parse_function=parse_reading,
)
agent_section_room_humidity = AgentSection(
    name="room_humidity",
    parse_function=parse_reading,
)
agent_section_power_usage = AgentSection(
    name="power_usage",
    parse_function=parse_reading,
)

check_plugin_room_temp = CheckPlugin(
    name="room_temp",
    service_name="Room Temperature",
    discovery_function=discover_reading,
    check_function=check_room_temp,
)
check_plugin_room_humidity = CheckPlugin(
    name="room_humidity",
    service_name="Room Humidity",
    discovery_function=discover_reading,
    check_function=check_room_humidity,
)
check_plugin_power_usage = CheckPlugin(
    name="power_usage",
    service_name="Power Consumption",
    discovery_function=discover_reading,
    check_function=check_power_usage,
)