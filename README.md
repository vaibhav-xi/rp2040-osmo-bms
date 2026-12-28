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

Use two relay cycles to reproduce traffic that appears on the second power-up. This example leaves the camera powered for four seconds per cycle and switches it off for one second in between. The trace records relay commands and bus edges against the same capture start.

```sh
.venv/bin/python tools/osmo_bus.py capture \
  --port /dev/cu.usbmodem21101 --relay --cycles 2 --seconds 4 \
  --off-ms 1000 --edges --output second-boot.trace
```

Add `--probe` to try the comparison addresses `0x0B`, `0x36`, and `0x55` about 300 ms after each power-on. The Pico waits for an idle bus and sends the address followed by STOP. The capture records the resulting ACK or NACK and the corresponding wire activity.

## Capture the ID voltage

With the relay open, wire a divider from the disconnected `ID` pad to the Pico. Keep the Pico USB-powered and its ground connected to `P−`. Leave the old 10 kΩ `ID` pull-down disconnected for this measurement.

```text
Osmo ID ── 100 kΩ ──┬── Pico GP26 / ADC0 (physical pin 31)
                     │
                   47 kΩ
                     │
Osmo P− ─────────────┴── Pico GND
```

The divider scales 8.8 V at `ID` to about 2.81 V at GP26. The 147 kΩ divider also loads the pin, so a weakly biased ID line may look different with it connected. A high-impedance scope probe offers a less intrusive comparison. [Pico pinout and ADC limits](https://datasheets.raspberrypi.org/pico/pico_datasheet.pdf)

```sh
.venv/bin/python tools/osmo_bus.py id \
  --port /dev/cu.usbmodem21101 --relay --output id-startup.csv
```

The default capture takes four seconds at 12,000 samples/s and starts before GP2 closes the relay. Plot `id_volts_estimate` against `seconds` in the CSV. Time zero is the GP2 enable signal. The output also includes the raw ADC counts, since voltages are estimates based on nominal resistor values and ADC reference voltage. For a closer look at the first half-second, select a faster rate such as `--seconds 1 --rate 48000`.

## Capture the camera supply

With the relay open, move the upper end of the 100 kΩ resistor from `ID` to the camera-side `P+` after the relay. GP26 remains connected to the divider midpoint, with 47 kΩ from that point to `P−`. Use `rail` to capture two power-ups in a 10-second window. The CSV records `rail_volts_estimate` and the GP2 relay command for each sample.

```sh
.venv/bin/python tools/osmo_bus.py rail \
  --port /dev/cu.usbmodem21101 --relay --output rail-startup.csv
```

## Measure the TH input

With the relay open, move the upper end of the 100 kΩ resistor to `TH`. Keep GP26 at the divider midpoint and the 47 kΩ resistor to `P−`. Capture the existing 10 kΩ `TH` pull-down first. For a second capture, switch off the relay and lift the 10 kΩ resistor. The Pico divider still presents a 147 kΩ load in the second test. A high-impedance meter can give a closer steady-state open-circuit reading.

```sh
.venv/bin/python tools/osmo_bus.py th \
  --port /dev/cu.usbmodem21101 --relay --output th-startup.csv
```

Keep the Osmo USB-C unplugged for fixed-resistor bench tests. Use the Osmo's own bias and change the resistance from `TH` to `P−` with power off. Fixing the resistance removes the response to real battery temperature. A battery installation needs a matched thermistor. [Example charger thermistor circuit](https://www.ti.com/lit/ds/symlink/bq25883.pdf#page=25)

## Capture all four signals together

Power the Pico from USB and keep its ground tied to Osmo `P−`. Wire with the relay off.

| Osmo signal | Pico connection |
| --- | --- |
| `SDA` | GP0 directly after confirming the 3.3 V bus |
| `SCL` | GP1 directly after confirming the 3.3 V bus |
| `TH` | 100 kΩ from `TH` to GP26 (physical pin 31), then 47 kΩ from GP26 to `P−` |
| `ID` | 100 kΩ from `ID` to GP27 (physical pin 32), then 47 kΩ from GP27 to `P−` |

Leave existing pull-downs in place to compare with the earlier startup captures. Each divider presents a 147 kΩ load. A weakly biased signal can change when connected, especially on `ID`. If you use a different divider ratio, pass its actual values with the corresponding `--gp26-top-ohms`, `--gp26-bottom-ohms`, `--gp27-top-ohms`, and `--gp27-bottom-ohms` options. Verify the divider keeps the Pico input within 0–3.3 V. [Pico electrical limits and pinout](https://datasheets.raspberrypi.org/pico/pico_datasheet.pdf)

```sh
.venv/bin/python tools/osmo_bus.py logic \
  --port /dev/cu.usbmodem21101 --relay --output four-pin.trace
python3 tools/osmo_bus.py decode four-pin.trace --edges
```

The `.trace` keeps the exact digital edges and relay timestamps. The matching `.analog.csv` adds TH and ID voltage estimates alongside the sampled SDA/SCL levels. The ADC alternates between TH and ID, so the CSV includes a timestamp for each analog value. The command uses a MicroPython soft reset to make room for both buffers, then runs in RAM. The default captures four seconds at 6,000 samples/s per analog channel. For a two-boot capture use `--cycles 2 --seconds 8 --rate 3000`. Faster analog captures trade recording time for resolution. [RP2040 ADC round-robin behavior](https://www.raspberrypi.com/documentation/pico-sdk/hardware.html#hardware_adc)

### Compare a generated TH bias

Wire this additional branch with the relay off and the Osmo USB-C unplugged. Keep the TH and ID ADC dividers connected.

```text
Pico GP16 (pin 21) ── 4.7 kΩ ──●── 22 kΩ ── Osmo TH
                               │
                             100 nF
                               │
Osmo P− / Pico GND ────────────┘
```

GP16 supplies 50 kHz PWM. The 4.7 kΩ resistor and capacitor smooth it, and the 22 kΩ resistor limits current into the already biased TH line. The Pico measures the resulting TH voltage through GP26. This setup is for brief startup tests with the protected pack and the camera's charging port unplugged.

The PWM filter junction is at the capacitor. The separate measurement junction is at GP26 (physical pin 31), with 100 kΩ from `TH` to GP26 and 47 kΩ from GP26 to `P−`. With that divider, a 3.0 V reading at `TH` corresponds to about 0.96 V at GP26.

```sh
.venv/bin/python tools/osmo_bus.py logic \
  --port /dev/cu.usbmodem21101 --relay --cycles 2 --seconds 8 --rate 3000 \
  --th-pwm 50 --output th-bias.trace
```

GP16 starts as an input for the first boot. The PWM starts during the off interval and runs at the selected duty for the second boot. The trace records the duty and enable time. `--th-pwm` selects duty in percent, so use the measured TH voltage to compare boots. The Pico releases GP16 and switches off the relay at the end.

To measure both sides of the 22 kΩ resistor, use one divider on `TH` and the other on the PWM filter junction at the capacitor. Each divider keeps its own 47 kΩ to `P−`. Use `--gp27-signal pwm-filter` if GP27 senses the filter, or `--gp27-signal th` if GP27 senses TH and GP26 senses the filter. The raw trace records the assignment and the CSV labels the voltages accordingly.
