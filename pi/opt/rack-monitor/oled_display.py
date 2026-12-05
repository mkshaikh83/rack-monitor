#!/usr/bin/env python3
"""Show power, temperature and humidity on an SSD1306 OLED (I2C).

This program only reads the data files written by dht22_reader.py and
energenie_receiver.py, so it needs no root access and never touches the
sensors. Any reading older than MAX_DATA_AGE seconds is shown as "--".

Layout (128x64): three rows, each with a small label on the left and a large
value on the right, and a small date/time footer. Text is drawn with a
TrueType font and then thresholded to pure black/white, which keeps the
characters crisp on a 1-bit display.
"""

import os
import time

import Adafruit_SSD1306
from PIL import Image, ImageDraw, ImageFont

from rack_common import (HUMIDITY_FILE, TEMPERATURE_FILE, energenie_file, env_int, file_age,
                         get_logger, install_signal_handlers, read_first_line)

log = get_logger("display")

DISPLAY_HEIGHT = env_int("OLED_HEIGHT", 64)
REFRESH = max(1, env_int("OLED_REFRESH", 1))
MAX_AGE = env_int("MAX_DATA_AGE", 120)
POWER_FILE = energenie_file(os.environ.get("ENERGENIE_SENSOR_ID", "0x354"))
POWER_PARAM = "REAL_POWER"

# First font that exists wins. Set OLED_FONT in the config to use your own.
# On Raspberry Pi OS:  sudo apt install fonts-dejavu-core
BOLD_FONTS = [
    os.environ.get("OLED_FONT", ""),
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeMonoBold.ttf",
]
# Small text is clearer in a regular weight; bold clogs up at 10 pixels.
REGULAR_FONTS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
    "/usr/share/fonts/truetype/freefont/FreeMono.ttf",
]


def load_font(size, bold=True):
    """A TrueType font of the given pixel size, or None if none is installed."""
    for path in (BOLD_FONTS if bold else REGULAR_FONTS + BOLD_FONTS):
        if path and os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except IOError:
                continue
    return None


def text_width(draw, text, font):
    if hasattr(draw, "textbbox"):                  # Pillow 8+
        left, _, right, _ = draw.textbbox((0, 0), text, font=font)
        return right - left
    return draw.textsize(text, font=font)[0]       # older Pillow


def read_number(path):
    text = read_first_line(path, MAX_AGE)
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def read_power():
    """Wattage from the Energenie sensor file, or None if missing or stale."""
    age = file_age(POWER_FILE)
    if age is None or age > MAX_AGE:
        return None
    try:
        with open(POWER_FILE) as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 2 and parts[0] == POWER_PARAM:
                    return float(parts[1])
    except (IOError, ValueError):
        pass
    return None


def fmt(value, template):
    return u"--" if value is None else template.format(value)


class Screen(object):
    """Draws the rows and footer, sized to fit the whole display."""

    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.canvas = Image.new("L", (width, height))   # grey canvas, thresholded on output
        self.draw = ImageDraw.Draw(self.canvas)

        footer_h = 12 if height >= 64 else 0
        self.footer_h = footer_h
        self.row_h = (height - footer_h) // 3
        value_font = load_font(max(8, self.row_h - 2))
        self.truetype = value_font is not None
        self.value_font = value_font or ImageFont.load_default()
        self.label_font = load_font(max(8, int(self.row_h * 0.6)), bold=False) or ImageFont.load_default()
        self.footer_font = load_font(10, bold=False) or ImageFont.load_default()
        self.degree = u"\u00b0" if self.truetype else u""

    def render(self, rows, footer):
        """rows: [(label, value)] x3; footer: (left_text, right_text) or None."""
        d = self.draw
        d.rectangle((0, 0, self.width, self.height), outline=0, fill=0)

        for i, (label, value) in enumerate(rows):
            top = i * self.row_h
            value_size = self.value_font.size if hasattr(self.value_font, "size") else self.row_h
            label_size = self.label_font.size if hasattr(self.label_font, "size") else 8
            d.text((0, top + (self.row_h - label_size) // 2 + 1), label,
                   font=self.label_font, fill=255)
            x = self.width - text_width(d, value, self.value_font) - 1
            d.text((x, top + (self.row_h - value_size) // 2 - 1), value,
                   font=self.value_font, fill=255)

        if footer and self.footer_h:
            line_y = self.height - self.footer_h - 1
            d.line((0, line_y, self.width, line_y), fill=255)
            y = self.height - 11
            d.text((0, y), footer[0], font=self.footer_font, fill=255)
            x = self.width - text_width(d, footer[1], self.footer_font) - 1
            d.text((x, y), footer[1], font=self.footer_font, fill=255)

        # Threshold to pure black/white instead of dithering, then 1-bit mode.
        return self.canvas.point(lambda p: 255 if p >= 128 else 0).convert("1")


def main():
    install_signal_handlers()
    if DISPLAY_HEIGHT == 64:
        disp = Adafruit_SSD1306.SSD1306_128_64(rst=None)
    else:
        disp = Adafruit_SSD1306.SSD1306_128_32(rst=None)
    disp.begin()
    disp.clear()
    disp.display()
    log.info("starting: 128x%d display", DISPLAY_HEIGHT)

    screen = Screen(disp.width, disp.height)
    if not screen.truetype:
        log.warning("no TrueType font found, using the small built-in font "
                    "(sudo apt install fonts-dejavu-core)")

    last_frame = None
    try:
        while True:
            now = time.localtime()
            rows = [
                (u"POWER", fmt(read_power(), u"{0:.0f} W")),
                (u"TEMP", fmt(read_number(TEMPERATURE_FILE), u"{0:.1f} " + screen.degree + u"C")),
                (u"HUMIDITY", fmt(read_number(HUMIDITY_FILE), u"{0:.1f} %")),
            ]
            footer = (time.strftime("%a %d %b", now), time.strftime("%H:%M", now))

            # Sending a frame over I2C is slow and CPU-heavy on an old Pi, so
            # only redraw when something on screen has actually changed.
            frame = (tuple(rows), footer)
            if frame != last_frame:
                disp.image(screen.render(rows, footer))
                disp.display()
                last_frame = frame
            time.sleep(REFRESH)
    finally:
        disp.clear()
        disp.display()


if __name__ == "__main__":
    main()
