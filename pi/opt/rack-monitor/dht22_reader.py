#!/usr/bin/env python3
"""Read the DHT22 sensor and publish temperature and humidity to the data dir.

This is the only program that talks to the sensor. The OLED display and the
Check_MK agent plugin just read the files it writes. A value is only written
when the reading is valid, so a file that stops being updated means the sensor
has stopped working (the Check_MK check alerts on that).
"""

import time

import Adafruit_DHT

from rack_common import (HUMIDITY_FILE, TEMPERATURE_FILE, env_int, get_logger,
                         install_signal_handlers, write_atomic)

log = get_logger("dht22")

SENSOR = Adafruit_DHT.DHT22
GPIO_PIN = env_int("DHT_GPIO_PIN", 4)
READ_INTERVAL = max(2, env_int("DHT_INTERVAL", 10))   # DHT22 needs >= 2 s

# Datasheet limits; anything outside is treated as a failed reading.
TEMPERATURE_RANGE = (-40.0, 80.0)
HUMIDITY_RANGE = (0.0, 100.0)

LOG_EVERY_N_FAILURES = 30


def valid(value, limits):
    return value is not None and limits[0] <= value <= limits[1]


def main():
    install_signal_handlers()
    log.info("starting: GPIO %d, every %d s", GPIO_PIN, READ_INTERVAL)
    failures = 0

    while True:
        try:
            humidity, temperature = Adafruit_DHT.read_retry(SENSOR, GPIO_PIN)
        except RuntimeError as e:
            humidity = temperature = None
            log.debug("read error: %s", e)

        temperature_ok = valid(temperature, TEMPERATURE_RANGE)
        humidity_ok = valid(humidity, HUMIDITY_RANGE)
        if temperature_ok:
            write_atomic(TEMPERATURE_FILE, "%.1f\n" % temperature)
        if humidity_ok:
            write_atomic(HUMIDITY_FILE, "%.1f\n" % humidity)

        # Log problems once, then every Nth time, so the journal is not flooded.
        if temperature_ok and humidity_ok:
            if failures:
                log.info("sensor readings recovered after %d failed attempts", failures)
            failures = 0
        else:
            failures += 1
            if failures == 1 or failures % LOG_EVERY_N_FAILURES == 0:
                log.warning("no valid reading from DHT22 (%d failed attempts in a row)", failures)

        time.sleep(READ_INTERVAL)


if __name__ == "__main__":
    main()
