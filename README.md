# rack-monitor

Monitor a home lab rack with a Raspberry Pi and Checkmk: temperature and humidity from a DHT22, power draw from an Energenie Mi|Home Monitor adapter, a live OLED display, and Checkmk services with warning and critical alerts, including an alert when the data stops updating.

Full build guide, with photos: **[Home Lab Monitoring with a Raspberry Pi and Check_MK](https://www.scsibro.com/home-lab-monitoring-with-a-raspberry-pi-and-check_mk/)**

## What you get

- Rack **temperature and humidity** (DHT22)
- Rack **power draw in watts** (Energenie Mi|Home Monitor adapter, received through an Energenie Pi-mote), with a **monthly cost estimate** from your tariff
- A 128x64 **OLED display** showing the live values
- Checkmk **services** (Room Temperature, Room Humidity, Power Consumption) with high and low limits and a **stale-data alert**
- Three **systemd services** that start on boot and restart themselves if they fail

## How it works

```
 DHT22 ───────────► rack-dht22.service ───────┐
                                              ├─► /run/rack-monitor/   ──► rack-display.service ──► OLED
 Mi|Home adapter ─► rack-energenie.service ───┘     (files, in RAM)   └─► Checkmk agent plugin ──► Checkmk
   (radio, via Pi-mote)                                                      (value + age of each reading)
```

Only the two reader services touch hardware. Each writes its latest reading to a small text file in `/run/rack-monitor/`, which is RAM-backed so the SD card isn't worn by constant writes. The display and the Checkmk agent plugin only read those files. The agent plugin sends each value together with its age in seconds, so Checkmk can alert when a reading goes stale.

## Hardware

- Raspberry Pi 2 or 3 (see [Compatibility](#compatibility))
- DHT22 temperature and humidity sensor
- Energenie two-way Pi-mote (ENER314-RT) and Energenie Mi|Home Monitor plug-in adapter
- 0.96 inch I2C OLED display, 128x64 (SSD1306)

Wiring (BCM numbering, standard 40-pin header positions; check them against a pinout for your board):

| Device | Pin | Connect to |
|---|---|---|
| DHT22 | VCC / + | 3.3V (pin 1) |
| DHT22 | OUT / data | GPIO 4 (pin 7) |
| DHT22 | GND / - | GND (pin 9) |
| OLED | VDD | 3.3V (pin 17) |
| OLED | GND | GND (pin 14) |
| OLED | SDA | GPIO 2 / SDA (pin 3) |
| OLED | SCK | GPIO 3 / SCL (pin 5) |

Power the DHT22 from 3.3V, not 5V. The Pi-mote covers pins 1 to 26 of the header, so in my build the wires are soldered to the Pi-mote; the guide has photos. **Do not mount the DHT22 on the Pi or its case:** the Pi's own heat adds several degrees to the reading. Put it on a cable, at the intake side of the rack.

## Install on the Raspberry Pi

1. Enable I2C and SPI (`sudo raspi-config`, Interface Options) and reboot.
2. Install the prerequisites:

   ```bash
   sudo apt update
   sudo apt install -y git i2c-tools python3-pip python3-pil fonts-dejavu-core
   sudo pip3 install Adafruit_DHT Adafruit-SSD1306
   ```

   `Adafruit_DHT` and `Adafruit-SSD1306` are Adafruit's older, deprecated libraries. Newer Raspberry Pi OS releases may refuse a system-wide `pip` install; see Adafruit's current instructions for the legacy libraries if so.

3. Get the code and run the installer:

   ```bash
   git clone https://github.com/mkshaikh83/rack-monitor.git
   cd rack-monitor
   sudo sh install.sh
   ```

   The installer picks the Python that has `Adafruit_DHT`, creates an unprivileged `rackmon` user for the display, copies the programs to `/opt/rack-monitor`, the config to `/etc/rack-monitor`, downloads [pyenergenie](https://github.com/whaleygeek/pyenergenie) to `/opt/pyenergenie` if it is missing, installs and starts the three services, and installs the Checkmk agent plugin. It is safe to run again to upgrade, and never overwrites an existing config file.

4. Check it:

   ```bash
   systemctl status rack-dht22 rack-energenie rack-display
   ls -l /run/rack-monitor/
   sudo /usr/lib/check_mk_agent/plugins/rack_monitor
   ```

   Within a minute `/run/rack-monitor/` should contain `temperature`, `humidity` and an `energenie_<sensor id>` file. The agent plugin prints a `<<<room_temp>>>`, `<<<room_humidity>>>` and `<<<power_usage>>>` section, each holding a value and its age in seconds.

5. Set your Energenie sensor ID. The default is `0x354`. If your adapter's ID is different, set `RACK_LOG_LEVEL=DEBUG` in `/etc/rack-monitor/rack-monitor.conf`, run `sudo systemctl restart rack-energenie`, read the ID from `journalctl -u rack-energenie -f`, put it in `ENERGENIE_SENSOR_ID`, restart the service and set the log level back to `INFO`.

## Install on the Checkmk server

There are two versions of the server plugin. Pick the one for your Checkmk version:

| Your Checkmk version | Use | Check API |
|---|---|---|
| 2.4 or later, **including 2.5** | `server/v2/rack_monitor.py` | v2 |
| 2.3 | either; v2 is recommended | v1 or v2 |
| 2.0 to 2.2 | `server/v1/rack_monitor.py` | v1 |

Both create the same services (Room Temperature, Room Humidity, Power Consumption) with the same metrics, limits and alerts. Checkmk 2.4 stopped loading Check API v1 plugins, so on 2.4 and 2.5 the v1 file is ignored and the services show as "Unimplemented check".

### Checkmk 2.4 and 2.5 (v2)

As the site user (`omd su <site>`):

```bash
mkdir -p ~/local/lib/python3/cmk_addons/plugins/rack_monitor/agent_based
cp server/v2/rack_monitor.py ~/local/lib/python3/cmk_addons/plugins/rack_monitor/agent_based/
omd restart
cmk -nv <your-host>        # dry check; plugin errors show up here
cmk -II <your-host>        # discover the three services
cmk -R
```

`omd restart` matters: from 2.4 the web UI runs service discovery through a background helper that only loads plugins when the site starts. Without the restart, `cmk -nv` on the command line works but the web UI still lists the services as "Unimplemented check". If you are upgrading from the v1 plugin, delete the old copy from `~/local/lib/check_mk/base/plugins/agent_based/`, and if the old services are listed as vanished, accept the changes on the host's service discovery page.

### Checkmk 2.0 to 2.3 (v1)

As the site user:

```bash
cp server/v1/rack_monitor.py ~/local/lib/check_mk/base/plugins/agent_based/
cmk -R
cmk -nv <your-host>        # dry check; plugin errors show up here
```

If the services don't appear, run `cmk -II <your-host>`.

### Limits and tariff

The default limits are at the top of the file:

| Reading | Warning | Critical |
|---|---|---|
| Temperature, high | 30 °C | 35 °C |
| Temperature, low | 10 °C | 5 °C |
| Humidity, high | 75 % | 80 % |
| Humidity, low | 25 % | 15 % |
| Power | 480 W | 500 W |
| Data not updated for | 2 minutes | 5 minutes |

Set your own tariff there too (`DAY_PENCE_PER_KWH`, `NIGHT_PENCE_PER_KWH`, `NIGHT_START_HOUR`, `NIGHT_END_HOUR`). The `Cost` metric uses a blended daily rate so it doesn't jump when the tariff changes over, and assumes the rack draws roughly the same power all day. Its levels only draw lines on the graph; they do not alert.

Test the alerts: `sudo systemctl stop rack-dht22` on the Pi. Room Temperature goes WARN after about two minutes and CRIT after five. Start the service again afterwards.

## Configuration

Settings live in `/etc/rack-monitor/rack-monitor.conf` (plain `KEY=value` lines, read by systemd and by the agent plugin). After editing, run `sudo systemctl restart rack-dht22 rack-energenie rack-display`.

| Setting | Default | Meaning |
|---|---|---|
| `RACK_DATA_DIR` | `/run/rack-monitor` | Where live readings are kept (RAM disk) |
| `DHT_GPIO_PIN` | `4` | DHT22 data pin, BCM numbering |
| `DHT_INTERVAL` | `10` | Seconds between sensor reads (minimum 2) |
| `PYENERGENIE_SRC` | `/opt/pyenergenie/src` | Folder containing the `energenie` Python package |
| `ENERGENIE_SENSOR_ID` | `0x354` | Sensor ID of your Mi\|Home Monitor adapter |
| `OLED_HEIGHT` | `64` | `64` for a 128x64 panel, `32` for 128x32 |
| `OLED_REFRESH` | `1` | Seconds between display checks (it only redraws on change) |
| `OLED_FONT` | unset | Optional path to a bold TrueType font |
| `MAX_DATA_AGE` | `120` | Display shows `--` for readings older than this (seconds) |
| `RACK_LOG_LEVEL` | `INFO` | `DEBUG` also logs every radio message |

## Repository layout

```
install.sh                        installer (run as root)
uninstall.sh                      remover (--purge also removes the config and the rackmon user)
pi/opt/rack-monitor/              dht22_reader.py, energenie_receiver.py, oled_display.py, rack_common.py
pi/etc/rack-monitor/              rack-monitor.conf
pi/etc/tmpfiles.d/                creates the RAM data folder at boot
pi/etc/systemd/system/            the three services (@PYTHON@ is filled in by install.sh)
pi/usr/lib/check_mk_agent/plugins/rack_monitor    Checkmk agent plugin
server/v2/rack_monitor.py         Checkmk server plugin, Check API v2 (Checkmk 2.4 and later, including 2.5)
server/v1/rack_monitor.py         Checkmk server plugin, Check API v1 (Checkmk 2.0 to 2.3)
```

The Python programs run on Python 2.7 and 3. `rack-dht22` and `rack-energenie` run as root, because the libraries need direct hardware access, with `NoNewPrivileges` and a read-only system. `rack-display` runs as the unprivileged `rackmon` user.

## Troubleshooting

- **`bad CRC` warnings from `rack-energenie`:** an occasional one is normal; the 433 MHz band is shared with other devices. What matters is that `/run/rack-monitor/energenie_*` exists and keeps updating.
- **`ImportError` for `energenie`:** `PYENERGENIE_SRC` must point at the `src` folder that contains the `energenie` directory (by default `/opt/pyenergenie/src`).
- **Missing `spidev` or `RPi.GPIO` module in the receiver's journal:** install `python3-spidev` and `python3-rpi.gpio`.
- **`no valid reading from DHT22`:** check the wiring and cable length. Occasional failures are normal; the reader retries.
- **Display shows `--`:** a reading is missing or older than `MAX_DATA_AGE`. Check the reader services and the files in `/run/rack-monitor/`.
- **Display font is tiny:** no TrueType font was found. `sudo apt install fonts-dejavu-core`, then restart `rack-display`.
- **Logs:** `journalctl -u rack-dht22 -u rack-energenie -u rack-display -f`

## Uninstall

```bash
sudo sh uninstall.sh            # keeps your config and /opt/pyenergenie
sudo sh uninstall.sh --purge    # also removes the config and the rackmon user
```

The server-side plugin must be removed from the Checkmk server by hand.

## Compatibility

- Tested on a Raspberry Pi 2 with an Energenie Pi-mote. The v1 server plugin has run on Checkmk 2.1.0p49 and the v2 plugin on Checkmk 2.5.0p23. <!-- add the Raspberry Pi OS release you tested on -->
- The pyenergenie README lists the Pi B, B+, 2B, 3 and Zero as tested. Newer boards and Raspberry Pi OS releases are untested here, and the legacy Adafruit libraries may not support them.

## Credits and licence

Radio reception uses [pyenergenie](https://github.com/whaleygeek/pyenergenie) by David Whale (MIT licence), which is downloaded separately. This project is released under the [MIT licence](LICENSE).
