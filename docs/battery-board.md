# Osmo Pocket OT110 battery board

## What the evidence shows

- DJI specifies a 7.7 V nominal, 875 mAh, 6.738 Wh LiPo battery with an 8.8 V charge limit. This is consistent with two high-voltage cells in series. A standard 4.20 V-per-cell pack requires its own charging limit. [DJI OT110 manual](https://dl.djicdn.com/downloads/Osmo%20Pocket/20190919/Osmo_Pocket_User_Manual_v1.2_en.pdf#page=14)
- The battery assembly is sold as **HB3-875mAh-7.7V**. Teardowns and owner reports show a separate circuit at the battery, and a Pocket 1 repair retained the original board when replacing only the cells. An SGS report identifies the same HB3 model and Springpower as its manufacturer for the Pocket 2. Confirm connector and flex fit when sourcing a replacement for the OT110. [Original-model battery replacement](https://www.youtube.com/watch?v=ZuERjXhTJJU) · [Pocket 1 owner repair](https://www.reddit.com/r/osmopocket/comments/114vudx/pocket_1_battery_died_and_im_trying_to_fit/) · [SGS Pocket 2 report](https://m.media-amazon.com/images/I/91wHx5%2BFMfL.pdf#page=6) · [Complete HB3 assembly photos](https://djioemparts.com/products/875mah-1300mah-battery-assembly-for-dji-osmo-pocket-1-2-pocket-3)
- This camera's flex reads `BMTHP86-2 REV.01 20190430 ASF-1 P+ P+ SDA SCL ID TH P- P-`. The markings come from the physical flex. Searches for the flex identifier did not yield a public schematic or chip identification for this revision.

## Plausible circuit

A compact 2S design could combine a cell monitor and fuel gauge with a low-ohm current shunt, charge/discharge MOSFETs and a thermistor. A separate protector and fuel gauge is another plausible design. `TH` suggests a temperature input and `ID` suggests a pack identification or presence input. The factory resistance, thermistor curve, and `ID` behavior are unknown. There is no labeled cell midpoint on the camera flex, so a per-cell monitor would need access to the midpoint on the pack side. [TI integrated 2S pack reference design](https://www.ti.com/tool/TIDA-00895) · [Analog Devices multicell gauge circuit](https://www.analog.com/media/en/technical-documentation/data-sheets/max17201-max17215.pdf#page=28)

| Plausible gauge or protocol | Bus clues to look for on a working pack |
| --- | --- |
| TI BQ28Z610 class, integrated 1S or 2S I²C gauge and protector | 7-bit address `0x55` with temperature beginning at `0x06` and voltage at `0x08`. [TI command map](https://www.ti.com/lit/ug/sluua65e/sluua65e.pdf#page=67) |
| Smart Battery System over SMBus, such as TI BQ40Z50 class | 7-bit address `0x0B` with word commands such as voltage `0x09`, relative state of charge `0x0D`, and battery status `0x16`. [Smart Battery Data specification](https://sbs-forum.org/specs/sbdat110.pdf) · [TI pack manager](https://www.ti.com/product/BQ40Z50) |
| Analog Devices MAX17205 class, multicell I²C gauge with external protection circuit | 7-bit addresses `0x36` and `0x0B`, shown as write-address bytes `0x6C` and `0x16` in the datasheet. An address by itself cannot distinguish this from SBS. [Analog Devices datasheet](https://www.analog.com/media/en/technical-documentation/data-sheets/max17201-max17215.pdf#page=100) |

These are comparison parts. A Pocket 2 repair report identifies a BQ25881 2S boost charger on that camera's mainboard. A contemporary TI reference design pairs the related BQ25883 charger with a BQ28Z610 pack gauge. This makes the BQ28Z610 a concrete comparison for an original pack capture. A donor board photograph with readable markings would help identify the actual silicon. [Pocket 2 mainboard repair](https://ramzezka.wordpress.com/2023/02/17/%D1%80%D0%B5%D0%BC%D0%BE%D0%BD%D1%82-dji-pocket-2/) · [TI BQ25881 datasheet mirror](https://www.alldatasheet.com/datasheet-pdf/pdf/1098325/TI1/BQ25881.html) · [TI charger and pack gauge reference design](https://www.ti.com/tool/PMP40496)

## Original-model repair evidence

- A Japanese OT110 teardown exposed one face of the original HB3 pack board. In the last battery photo, rotate the photo 180 degrees to read `NTC` by the flex pads and `B−` by the cell-side terminal. The `NTC` marking supports a pack temperature-sense connection and makes it likely that it mates to the flex's `TH` net. Continuity, the thermistor value and the pack IC markings remain unverified. [Japanese OT110 teardown and HB3 board photo](https://www.lehman-miler.com/2024/01/osmo-pocket.html)
- One Pocket 1 owner reported a working external two-cell 18650 conversion using the original battery control board. A second owner in the thread reported a working cell replacement. These reports provide a precedent for reusing an intact donor board without buying a new battery assembly. The OT110 factory charge limit is 8.8 V. Keep the camera USB-C disconnected when testing a substitute pack with an unverified charging limit. [Pocket 1 owner repair thread](https://www.reddit.com/r/osmopocket/comments/114vudx/pocket_1_battery_died_and_im_trying_to_fit/) · [DJI battery specifications](https://dl.djicdn.com/downloads/Osmo%20Pocket/20190919/Osmo_Pocket_User_Manual_v1.2_en.pdf#page=14)
- PKBIOSFIX shows public previews of both faces of the original OT110 mainboard. The reverse shows `PP000389.10`. The high-resolution archive requires a forum account. The photos are a reference for locating connector pads and reading component markings from the camera in hand. [OT110 mainboard photo thread](https://pkbiosfix.com/threads/dji-osmo-pocket-ot110-camera-motherboard-hd-photos.5481/)
- Another Pocket 1 owner reported recording on USB power with a failing battery still installed. DJI documents a 5 V USB input. Batteryless boot remains unverified. A USB-only test with the substitute pack and Pico signal harness physically disconnected can check for an LED, display or gimbal response and for USB enumeration. [Pocket 1 owner report](https://www.reddit.com/r/osmopocket/comments/1qpnpxf/what_should_i_do_osmo_pocket_1/) · [DJI USB input](https://dl.djicdn.com/downloads/Osmo%20Pocket/20190919/Osmo_Pocket_User_Manual_v1.2_en.pdf#page=5)

### HB3 board identifiers from a cell replacement

A second Japanese Pocket 1 rebuild documents opening the HB3, replacing both cells, reusing the original board and eventually booting the camera. The full-size photographs appear to show `IES_BG18316B1_PCB_R01` on the green board and `IES_BG18316B2_PCB_R00` on its black flex. These are photographed markings from that assembly. The bench flex is marked `BMTHP86-2 REV.01`, so verify the connector and pin mapping across assemblies. [Firsthand rebuild](https://yasuragiman.com/osmo-pocket-%E3%83%8F%E3%82%99%E3%83%83%E3%83%86%E3%83%AA%E3%83%BC%E4%BA%A4%E6%8F%9B/) · [Board close-up](https://yasuragiman.com/wp-content/uploads/2023/03/2aa03248854ec8bf2021969e14b6845c.png) · [Flex close-up](https://yasuragiman.com/wp-content/uploads/2023/03/b9529fec026e201422652f58438a3910.png)

- The board has four cell-tab pads marked `B+`, `B−`, `BM`, and `BM1`. This accounts for the four tabs reported by the other owner. The internal connection between `BM` and `BM1` is unverified.
- The flex shows separate labels for `D`, `C`, `ID`, and the temperature connection, with duplicated `P+` and `P−`. Together with the `NTC` marking on the other teardown's pack board, this supports the correspondence `D` / `SDA`, `C` / `SCL`, and `NTC` / `TH`. The bus commands, boot order, and ID behavior remain unknown. [Exposed HB3 board](https://www.lehman-miler.com/2024/01/osmo-pocket.html)
- The rebuild also shows where the flex unplugs near the USB-C end of the camera mainboard. Use that view to orient the public OT110 board photos before tracing the four signal pins. [Battery connector photo](https://yasuragiman.com/wp-content/uploads/2023/03/0793170d295e586067a64b7676414385.png) · [OT110 board photos](https://pkbiosfix.com/threads/dji-osmo-pocket-ot110-camera-motherboard-hd-photos.5481/)

### Manufacturer and supplier leads

The retailer's rear-label photo gives Korean safety registration `YU10298-18008`. The public Safety Korea record matches `HB3-875mAh-7.7V`, names Springpower Technology (Shenzhen) as the manufacturer and KTR as the testing organization, and gives an original certification date of 2018-06-11. Its A, B and C entries retain the same pack model and manufacturer. The public records do not show a circuit diagram or IC identification. [Retailer label photos](https://www.batterywholesalemall.com/products/new-original-875mah-battery-hb3-875mah-7-7v-for-dji-osmo-pocket-osmo-pocket-2) · [Safety Korea registration](https://www.safetykorea.kr/release/certDetail?certNum=YU10298-18008&certUid=3437360)

Highpower identifies Springpower and Icon Energy System as subsidiaries and describes Icon's pack engineering work. Icon uses `IES` as a trademark, which makes it a plausible lead for the board prefix. The photographs do not identify the board designer. Highpower's public contact is a route to the HB3 engineering team. Ultra Green Battery in Shenzhen also lists an HB3-compatible pack and is a separate source to ask for PCB photos or a connector drawing. [Highpower group announcement](https://www.highpowertech.com/events/blogart208) · [IES trademark](https://trademarks.justia.com/888/14/ies-88814424.html) · [Highpower contact](https://www.highpowertech.com/contact) · [Shenzhen supplier and HB3 listing](https://www.ultragreenbattery.com/about-us) · [HB3 product page](https://www.ultragreenbattery.com/product/ugb-new-battery-for-dji-osmo-pocket-1-2-hb3-hb3-875mah-7-7v-2icp5-22-67-battery)

Searches for the exact PCB and flex identifiers did not surface a schematic or chip-level write-up. GitHub repository and issue searches did not turn up an independent HB3 battery project. The first-generation Chinese teardown and battery-repair posts are visual leads. Their video streams were unavailable during this search, so their footage did not contribute component identifications. [2019 Bilibili teardown](https://www.bilibili.com/video/BV1mb411i7Ae/) · [Bilibili repair post](https://www.bilibili.com/video/BV1ir421E7v9/)

## Live bench results

The Pico ran the sampler on its existing MicroPython v1.29.0 installation. The two relay captures each recorded `0, 1, 3`, meaning both lines started low, then SDA rose followed by SCL. Both lines stayed high for the rest of the 10-second relay-only window and the 30-second window that included a Power/Function button press. The owner saw red blinking and no camera startup during the latter window. There were zero I²C START conditions, so the capture contains no gauge address or commands. DJI documents three fast red flashes before low-battery shutdown. The reported sequence of two flashes followed by continuous flashing does not establish that diagnosis. [DJI status LED table](https://dl.djicdn.com/downloads/Osmo%20Pocket/20190919/Osmo_Pocket_User_Manual_v1.2_en.pdf#page=9)

The owner measured 7.4 V across `P+` and `P−` with the relay closed. The startup minimum and powered `TH`/`ID` voltages remain unknown. A steady reading cannot rule out a brief voltage drop. A drop between the protected output and the camera would point to the relay, wiring or connector. If the source also drops, check whether the 2S protection or current limit tripped. A working HB3 pack can serve as both a repair part and a reference for the `TH`/`ID` bias and bus startup. Measure the donor intact, with a high-impedance tap and its original pack protection in circuit.

### ID pull-down disconnected

The owner disconnected the 10 kΩ `ID` pull-down and left the `TH` connection in place. The first 30-second capture recorded 22 samples, including repeated drops of SDA and SCL in the same sample and two START/STOP pairs with no complete address. The second 30-second capture recorded three samples. SDA rose at 276.459 ms and SCL at 276.467 ms after the first sample. Both signals stayed high for the rest of that window. The transient activity did not repeat, and neither capture identified a gauge address. Simultaneous digital transitions alone cannot tell whether the camera reset, the bus pull-up rail dropped, or the signal connection moved.

In a later powered measurement with `ID` open, the meter showed a steady 7.4 V across `P+` and `P−` and alternated between `OL` and about 1.2 V from `ID` to `P−`. The meter range and the waveform remain unknown. The 7.4 V reading establishes the steady rail voltage within the meter's response time. `OL` is a meter indication; it does not establish the voltage or state of `ID` when it appears. [Fluke meter range guidance](https://manualzz.com/doc/23045961/fluke-8060-a-digital-multimeter-instruction-manual)

In a separate power window, the owner reported 0.2–1.5 V from `ID` to `P−` and a magnitude of 0.2–2 V relative to `P+`. These sequential readings cannot describe one steady node on a 7.4 V rail. For a steady 0.2–1.5 V above `P−`, the magnitude to `P+` would be 5.9–7.2 V. A weakly biased or intermittently floating input can move when the meter reference moves. Use `P−` as the reference for the next capture and record the waveform before assigning any logic levels to `ID`.

### ID waveform through the Pico ADC

With the original 10 kΩ pull-down disconnected and the 100 kΩ / 47 kΩ divider on GP26, two captures recorded 100 ms before GP2 relay enable and about 3.9 s or 9.9 s afterward. The median was 0.222 V both before and after enable in both runs. The first capture ranged from 0.116 to 0.305 V at 12,000 samples/s. The second ranged from 0.121 to 0.315 V at 6,000 samples/s. Neither captured a repeatable pulse train or a sustained level change at startup. The 147 kΩ divider loads `ID`, so the unloaded waveform still needs a high-impedance probe. [Waveform plot](captures/id-waveform.png) · [4-second raw capture](captures/id-startup-live.csv.gz) · [10-second raw capture](captures/id-extended-live.csv.gz)

### Two power-ups in one bus capture

The owner reported seeing I²C output on a second power-up in a previous manual test. A continuous passive capture with the current `ID` divider and `TH` connection compared paired power-ups with 60 ms, 250 ms, 1 s, 1.5 s, and 3 s of relay-off time. GPIO2 command markers were recorded alongside the bus edges. In all five runs, the apparent START occurred 24.7–25.4 ms after the first relay-off command as the lines fell to zero. The second power-ups returned the bus to idle without a complete I²C address. The timing places the apparent START during shutdown. [1-second interval trace](captures/double-1000ms.trace) · [1.5-second interval trace](captures/double-1500ms-button-window.trace)

With `ID` tied to `P−` during an earlier manual test, the owner's PIO sniffer printed two bursts: `7E(NACK) 60(ACK) 06(ACK)` and `59(NACK)`. That sniffer aligns on an initial SCL-high observation followed by SDA low, then groups every nine SCL clocks. It continues across STOP and repeated START boundaries, and the host groups output by idle time. A byte such as `0x59` would be an address phase for a read at `0x2C` if it immediately followed a START. Without the frame boundaries, those bytes remain observations rather than identified commands or addresses.

Running that same PIO decoder alongside the edge sampler with the ADC divider still connected to `ID` produced zero words. The sequence was 4 s on, 1.25 s off, and 9 s on. The edge sampler recorded a START-like fall at the first shutdown and a return to idle after the second enable. [Side-by-side capture with the ID divider](captures/manual-sniffer-compare.trace)

The owner then confirmed the 10 kΩ pull-down from `ID` to `P−`. The original decoder printed zero words with the 4 s / 1.25 s / 9 s sequence and again with 6.5 s on, 1.5 s off, and 12 s on. Each edge trace recorded seven states and no complete I²C address. [1.25-second interval capture](captures/manual-sniffer-id-10k.trace) · [1.5-second interval capture](captures/manual-sniffer-id-10k-button.trace)

### Pico-initiated I²C probes

The owner clarified that the earlier byte bursts coincided with sparks during manual wiring. Contact transients are a plausible source, so the bursts were excluded when selecting probe addresses. The Pico sent address-only write phases to the three documented comparison addresses, `0x0B`, `0x36`, and `0x55`, about 300 ms into each of two relay power-ups. The simultaneous edge capture decoded all six attempted addresses and their STOPs. All six attempts received NACK. The test establishes that the Pico can drive and observe the bus at the camera connector and that those addresses did not respond in these startup windows. [Address probe trace](captures/address-first.trace)

### Startup supply dips

The original ADC connection read about 7 V with the relay off. After the owner corrected the tap to camera-side `P+`, it dropped to about 0.2–0.3 V between power-ups and settled near 7.0 V when powered. Voltages are Pico estimates using the nominal divider ratio and ADC reference. The corrected 48 kS/s capture saw the input rise at about 8.6 ms after the relay command, dip to 6.42 V at 8.81 ms, and return above 6.9 V after about 0.15 ms below that level. The corrected paired captures show comparable dips on both power-ups. [Supply waveform](captures/rail-waveform.png) · [10-second paired samples](captures/rail-camera-paired.csv.gz) · [48 kS/s startup samples](captures/rail-camera-startup-fast.csv.gz)

A simultaneous 24 kS/s supply and SDA/SCL capture recorded a second pair of dips to 6.56 and 6.68 V, each about 7.25 ms after both bus lines reached idle high. SDA and SCL stayed high through those dips and returned no complete address during either power-up. The supply recovered in each case. The trace establishes a short startup transient; whether it resets an internal rail or affects camera boot remains unverified. [Synchronized voltage samples](captures/rail-and-bus-camera.csv.gz) · [Synchronized I²C trace](captures/rail-and-bus-camera.trace)

### TH bias

With the Osmo USB-C unplugged and the Pico connected through its 100 kΩ / 47 kΩ divider, `TH` settled near 3.21 V with only the divider attached. Adding 10 kΩ from `TH` to `P−` lowered the powered median to about 2.31 V. Both configurations showed short drops below 1 V. Correcting for the divider's 147 kΩ load, the two steady readings fit an approximately 3.30 V source through 4.0 kΩ. The fit predicts about 1.75 V with 4.7 kΩ, 1.80 V with 5 kΩ, and 2.73 V with 22 kΩ, with the ADC divider attached. The estimate describes the high-state bias. The factory thermistor curve and the role of TH in boot remain unknown. [Waveform](captures/th-waveform.png) · [Divider-only samples](captures/th-open-live.csv.gz) · [10 kΩ samples](captures/th-10k-live.csv.gz)

Two 8.2 kΩ resistors in parallel gave a 4.1 kΩ pull-down. The powered TH median was 1.66–1.67 V, close to the 1.64 V predicted by the two-point bias estimate. At this setting the 12 kS/s and 48 kS/s captures showed zero samples below 1 V after the first 50 ms. A synchronized TH and I²C capture across two relay power-ups still showed no complete address. Both lines returned to idle high when power was applied. [4.1 kΩ samples](captures/th-4k1-live.csv.gz) · [Synchronized TH samples](captures/th-4k1-and-bus.csv.gz) · [I²C trace](captures/th-4k1-and-bus.trace)

A 100 kΩ pull-down gave powered medians of 3.089 V and 3.092 V in a synchronized two-power-up test at 6 kS/s. The captures again showed brief drops below 1 V, 42 during the first powered interval and 66 during the second after excluding the first 50 ms of each interval. SDA and SCL reached idle high on both starts, and the trace contained no complete address. [100 kΩ TH samples](captures/th-100k-and-bus.csv.gz) · [I²C trace](captures/th-100k-and-bus.trace)

### Four signals on one timeline

With all four signal taps connected, the Pico recorded two relay power-ups at 3 kS/s per analog input and a separate startup at 24 kS/s per input. SDA and SCL rose together about 13–26 ms after relay enable and stayed idle high during the powered periods. The only START-like edge was during the first shutdown, with no complete address. TH settled at about 3.22 V and dropped low repeatedly. Its high level matched the prior divider-only reading within a few millivolts. The exact TH pull-down present for this capture was not independently verified. ID stayed near 0.22 V through the divider, including during the TH pulse clusters. [Four-channel waveform](captures/four-pin-waveform.png) · [Paired raw trace](captures/four-pin-paired-live.trace) · [Faster startup trace](captures/four-pin-fast-live.trace)

A separate 100 kS/s-per-channel window covering 200–440 ms after relay enable resolved clusters of low-going TH pulses. In that run the first three clusters started near 257, 262, and 267 ms. Continuous sampled runs below 1 V spanned about 10–100 µs. SDA and SCL stayed high throughout the pulse window. ID showed smaller disturbances around the TH clusters and stayed below about 0.43 V. Similar clusters persisted in two single-channel GP27 captures. The source of those disturbances and the function of the TH pulse train remain unverified. [TH pulse detail](captures/four-pin-th-pulses.png) · [Pulse-window raw trace](captures/four-pin-pulse-detail.trace) · [ID-only samples](captures/four-pin-id-only-1.csv.gz)

### Filtered PWM trial

The owner connected the GP16 RC branch to TH and reported a 10 kΩ pull-up from ID to Pico-provided 3.3 V. Paired captures compared a high-impedance GP16 during the first boot with 0% or 50% PWM duty during the second. Both TH and ID ADC estimates stayed near 0.23 V even on the baseline boots. A direct ADC read reproduced the low readings. A pad-level check saw both logic levels on GP16 at 50% duty, so the Pico generated PWM. The filter output and actual TH-pad voltage remain unverified. SDA and SCL rose at each boot with no complete camera-initiated I²C address. [0% duty trace](captures/th-pwm-0-live.trace) · [50% duty trace](captures/th-pwm-50-live.trace)

During a separate powered check with PWM disabled, the owner measured about 0.9–3.0 V directly at TH and 0.84–3.0 V at a midpoint. The midpoint still needs to be identified. The PWM filter node may follow TH while GP16 is high-impedance. The GP26 divider midpoint should instead read 47/147 of the TH voltage, about 0.29–0.96 V over that range. The Pico reported about 0.08 V at GP26 in that same measurement window. Confirm continuity to the physical GP26 pin and both divider resistors before interpreting a PWM comparison.

With separate dividers connected to the filter junction on GP26 and `TH` on GP27, the Pico measured both voltages simultaneously. Each row is the median of the corresponding powered window after the first 50 ms.

| GP16 setting | PWM filter junction | Camera TH |
| --- | --- | --- |
| High impedance | 2.75 V | 3.17 V |
| 0% PWM | 0.66 V | 2.82 V |
| 50% PWM | 1.90 V | 3.03 V |

The TH pull-up and the series resistor affect the loaded filter voltage. At 50% duty, TH sat around 0.65 V before the second relay enable, so that trial pre-biased TH while camera power was off. The short low-going TH pulses persisted at both tested duties. SDA and SCL returned to idle on both boots, and neither PWM setting elicited a complete camera-initiated I²C address. [Voltage comparison](captures/th-and-filter-waveform.png) · [0% duty capture](captures/th-and-filter-0-live.trace) · [50% duty capture](captures/th-and-filter-50-live.trace)

### TH at 400 kS/s

Two relay startups used GP27 alone at 400 kS/s, with the existing 100 kΩ / 47 kΩ TH divider and the PWM filter branch still attached. GP16 was an input with no pull. Each CSV contains 48,000 samples at 2.5 µs intervals. The `OSMO_TH_WINDOW_V1` value in each trace is the ADC start offset in microseconds from relay enable. The TH median in both windows was approximately 3.16 V.

| Timing from relay enable | Boot 1 | Boot 2 |
| --- | ---: | ---: |
| SDA and SCL both high | 25.433 ms | 12.795 ms |
| First long TH burst | 256.747 ms | 243.952 ms |
| Second long TH burst | 261.962 ms | 249.167 ms |
| Third long TH burst | 267.210 ms | 254.414 ms |

The three bursts spanned approximately 1.19 ms, 1.60 ms and 1.20 ms in both captures. Their first onsets came about 231 ms after the bus reached idle. Several short pulse groups preceded the bursts at about 3.34 ms intervals. Individual runs below 1 V in the bursts spanned about 5–45 µs at this sample rate, counting runs with at least two samples. The simultaneous edge captures showed zero I²C START conditions. The timing shows repeatable startup activity on TH. The signal source and its role in startup remain unknown.

The next pack-powered measurement can disconnect the PWM branch and use the GP26 divider on camera-side `P+` while GP27 measures `TH`. Capturing both through the burst window would check for coincident input-rail dips. With camera and pack disconnected from all power, tracing `TH` and `ID` from the flex connector to their first components would help identify their circuitry.

[Aligned waveform](captures/th-400ks-waveform.png) · [Boot 1 TH samples](captures/th-400ks-window-1.csv.gz) · [Boot 1 bus trace](captures/th-400ks-window-1.trace) · [Boot 2 TH samples](captures/th-400ks-window-2.csv.gz) · [Boot 2 bus trace](captures/th-400ks-window-2.trace)

### Camera P+ and TH together

After the owner remade the GP26 connection, a direct ADC check read approximately 0.07 V with the relay open and 2.24 V with it closed. With the 100 kΩ / 47 kΩ divider, those readings correspond to about 0.22 V and 7.00 V at camera-side `P+`. GP27 kept its divider on `TH`. The Pico left GP16 in high impedance and sampled both ADC inputs in round-robin order while the PIO monitored SDA and SCL.

In the 60 kS/s-per-channel startup trace, `P+` first crossed 6.8 V at 8.55 ms from relay enable. It briefly fell to 6.45 V at 8.78 ms and 6.61 V at 25.93 ms. `TH` rose through an approximately 1.55 V plateau before settling near 3.24 V. The first long TH burst started at 249.80 ms, more than 220 ms after both input-rail dips.

In two repeat windows at 200 kS/s per channel, the three long TH bursts started at approximately 246.5, 251.7 and 257.0 ms from relay enable. The two `P+` medians were 7.00 V. Samples nearest TH lows below 1 V ranged from 6.90 to 7.07 V across both windows. The plot shows increased ripple during the TH bursts, with no drop comparable to the earlier startup dips. The sample interval was 5 µs per channel, with a 2.5 µs offset between `P+` and `TH`. The measurements cover the external input rail. Internal rails and faster transients remain unmeasured. SDA and SCL showed zero STARTs on all three boots.

[Synchronized waveform](captures/rail-th-wired-waveform.png) · [Startup samples](captures/rail-th-startup-wired.csv.gz) · [Startup bus trace](captures/rail-th-startup-wired.trace) · [Fast window 1 samples](captures/rail-th-window-1-wired.csv.gz) · [Fast window 1 bus trace](captures/rail-th-window-1-wired.trace) · [Fast window 2 samples](captures/rail-th-window-2-wired.csv.gz) · [Fast window 2 bus trace](captures/rail-th-window-2-wired.trace)

### Manual-power baseline with the Pico disconnected

The owner powered the camera manually with TH and ID open and the Pico disconnected. With the supply lead secured, the meter read about 7.2 V at camera-side P+ and 3.3 V each at SDA, SCL and TH, relative to P−. An earlier meter check with the Pico powered off read 0 V at ID and 3.3 V at TH. These readings describe DC levels within the meter's response time.

One open-pin run showed isolated red flashes separated by pauses. A loose supply wire opened during that run. After power was restored, the owner observed the earlier sequence of two red flashes followed by continuous blinking, still with TH and ID open and the Pico disconnected. The interrupted run leaves the reason for the brief change in blink cadence unresolved. The repeatable pattern is present without the Pico wiring.

With the same manual supply and ID left open, the owner connected 10 kΩ from TH to P−. TH measured about 2.3 V, close to the 2.36 V predicted by the earlier bias estimate with the ADC tap removed. The red blink pattern stayed the same. The button response was not recorded for this comparison.

The owner then kept the 10 kΩ TH resistor and biased ID with 100 kΩ from switched camera-side P+ to ID and 47 kΩ from ID to P−. With the Pico still disconnected, ID measured about 2.3 V, matching the nominal unloaded divider voltage from 7.2 V. There was no substantial DC loading evident at that bias within the meter's resolution. The red blink sequence stayed the same. The functional role and valid range of ID remain unverified.
