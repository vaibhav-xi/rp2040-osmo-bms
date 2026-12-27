# rp2040-osmo-bms

Battery-board diagnostics for the first-generation DJI Osmo Pocket (OT110). The Raspberry Pi Pico captures SDA/SCL during power-on without driving either line. The optional relay control matches the active-high GP2 circuit on this bench. See [battery-board research and bench results](docs/battery-board.md).

## Wiring

| Osmo flex legend | Bench connection |
| --- | --- |
| `P+ P+` | Protected 2S source through the normally open relay contact. Verify the two power contacts and connector orientation against the original flex. |
| `SDA` | Pico GP0, configured as a high-impedance input |
| `SCL` | Pico GP1, configured as a high-impedance input |
| `ID` | Existing 10 kΩ to `P−` for the bench test. The factory value is unknown. |
| `TH` | Existing 10 kΩ to `P−` for the bench test. Use a matched thermistor for a battery installation. |
| `P− P−` | Protected source return and Pico GND |

In the reported setup, Pico GP2 drives a BC547 relay driver with a flyback diode. The camera's SDA and SCL measured 3.3 V at idle relative to `P−`. Use the Pico's USB for power and leave the **Osmo's USB-C disconnected** with the substitute pack. DJI specifies an 8.8 V charge limit for the original pack. Charge the substitute separately with a charger rated for its cells. [DJI battery specifications](https://dl.djicdn.com/downloads/Osmo%20Pocket/20190919/Osmo_Pocket_User_Manual_v1.2_en.pdf#page=14) · [Pico electrical specifications](https://datasheets.raspberrypi.org/pico/pico_datasheet.pdf#page=19)

## Capture from the Mac

Use MicroPython with `rp2.DMA` on the non-Wi-Fi Pico. Tested on v1.29.0. `mpremote` executes the sampler in RAM. Close any serial terminal holding the device before running the capture.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install mpremote
.venv/bin/python -m mpremote connect list
.venv/bin/python tools/osmo_bus.py capture \
  --port /dev/cu.usbmodem21101 --seconds 15 --relay --output boot.trace
```

The sampler starts before the relay closes. After it clicks, hold the Osmo Power/Function button for about one second. The relay opens at the end of the capture. Save any recordings and remove the microSD card before routine relay tests. Omit `--relay` for a passive capture with independently controlled camera power. [DJI power-button instructions](https://www.dji.com/support/product/osmo-pocket) · [MicroPython DMA](https://docs.micropython.org/en/latest/library/rp2.DMA.html)

```sh
python3 tools/osmo_bus.py decode boot.trace --edges
```

The trace stores the initial bus state and up to 32,767 subsequent changes. The decoder reports 7-bit addresses, direction, data, ACK/NACK, and transaction boundaries. `--edges` adds the SDA/SCL state and the time since the first sample. Use an oscilloscope to check analog levels and rise times.
