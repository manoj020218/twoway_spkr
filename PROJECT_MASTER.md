# Smart Two Way Speaker — Project Master Document (v2)

Owner: Jenix (Jenix One IoT product line)
Status: **v2 plan agreed (2026-12-24). Node PCB rev 1 designed (`hardware/node_pcb/`). Not built yet.**
Repo: https://github.com/manoj020218/twoway_spkr
Working name: **Jenix TalkBack**: a wired two-way announcement and intercom system on RS485.

v2 replaces the v1 plan (kept unchanged in `PROJECT_MASTER_v1.md`). v2 merges our v1 plan
with a client enquiry spec (section 1.1) and fixes the problems found in both.

Read this once from top to bottom. Section 10 is the work plan with check boxes.
Section 11 is the progress log. Update both as work moves.

---

## 1. Intent and final goal

A **wired two-way PA and intercom system** for schools, also for hospitals, factories,
hotels and other large sites. It competes with two-way IP cameras and IP intercoms, so it
must win on **total installed cost** (cable, switches, units, labour) and offer what
cameras cannot: **audio only**, which is allowed in classrooms and wards, with a
hardware-linked red MIC-LIVE LED.

```
 Reception / Principal: Jenix app (paging mic, talk, listen, alerts) + web UI (setup, schedules)
        │ Wi-Fi (LAN)
        ▼
 ┌──────────────┐   ONE 2-pair cable, daisy chain: pair 1 = RS485 A/B, pair 2 = +V / GND
 │ MASTER       │──────┬───────────┬───────────┬──────── ... up to 32 nodes / bus
 │ ESP32-S3     │      │           │           │
 │ + bus supply │   NODE 1      NODE 2      NODE n      every node: bus power OR its own adapter
 └──────────────┘   Class 1A    Class 1B    Lab         speaker + onboard mic + PTT + LED
                                                         (Wi-Fi-only node where no cable can go)
```

Functions (v1 product):

| # | Function | Direction |
|---|---|---|
| F1 | **Announce to one room, a group or all rooms (all-call)**; emergency all-call button on the master | Master to nodes |
| F2 | **Play music or recordings** (prayer, anthem, bell tones), by hand or on a schedule | Master to nodes |
| F3 | **Room call**: a room presses **PTT**, reception gets an alert (< 100 ms), then talks with the room | Node to master |
| F4 | **Listen-in**: reception picks a room and hears its mic. The room's **red MIC-LIVE LED is lit** (privacy, cannot be turned off in firmware) | Node to master |
| F5 | **Status**: online/offline, supply voltage, errors for each room | Both ways |
| F6 | **Wi-Fi node**: a room with no cable uses a local adapter and joins the master over Wi-Fi with the same PCB and firmware | Both ways |

### 1.1 Where v2 comes from

| Source | Taken into v2 |
|---|---|
| Our v1 plan (2026-12-04) | 16 kHz audio for PA quality, 250 kbit/s bus, half duplex PTT, master polling, mic level/filter findings (94 Hz high-pass, noise gate, limiter), privacy rules |
| Client enquiry `Intercom_PA_32Node_Master_Engineering_Spec_v3` (2026-12-24, enquiry only) | 2-pair cable with power on pair 2, ESP32-C3-WROOM-02 nodes, ESP32-S3 master, onboard electret mic + op-amp preamp, 3.3 V transceiver, SM712 + PTC bus protection, bus-loss watchdog, Wi-Fi fallback node, PTT-hold ID learning |

Problems found in the client spec and fixed in v2 (tell the client these when we reply):

| # | Client spec | Problem | v2 fix |
|---|---|---|---|
| C1 | Central 24 V on 0.5 mm² over 400 m for 32 nodes | Loop resistance ~27.5 Ω: only ~15 W reaches the nodes (~0.5 W each). A loud all-call browns out the far nodes | Node takes **bus power or a local adapter**; power can be split into segments; sizing table (section 5.2) |
| C2 | MP1584EN buck on a 24 V bus | 28 V rated input: too close to 24 V plus cable surges | Buck rated **≥ 60 V input**, TVS clamp below it (section 4.1) |
| C3 | RS485 on GPIO20/21 | These are the C3's UART0 flashing pins; the transceiver fights the USB-TTL adapter | RS485 on GPIO18/19/4; GPIO20/21 kept for the PROG header |
| C4 | Green LED on GPIO8 (strap pin) wired to GND | Pulls GPIO8 low: UART flashing fails | LEDs active-low (to 3V3) on GPIO2/GPIO8 with pull-ups |
| C5 | 8 kHz audio both ways | Telephone quality; poor for anthem, prayer, bells | **16 kHz downlink**, 8 kHz uplink |
| C6 | Speaker from PWM/PDM + RC filter into PAM8403 | Hiss, low quality, extra parts | **I2S class-D amp** (digital in, SOP-8) |
| C7 | "Full duplex" two-way on C3 nodes | Room speaker comes back through the room mic: reception hears its own echo. The C3 cannot run echo cancellation | v1 product = **half duplex, auto-switched by the master** (walkie-talkie). Full duplex later with S3 nodes + AEC |
| C8 | Paging from a browser mic on `http://intercom.local` | Browsers only allow the mic on HTTPS pages | Paging from the **Jenix app** (native mic); web UI only for setup and schedules |
| C9 | 500 kbit/s over 400 m of cheap shielded cable | Beyond the usual RS485 speed × length rule on cable that is not impedance-controlled | **250 kbit/s default**, 500 kbit/s option for short buses |

---

## 2. Key engineering decisions (and why)

| Topic | Decision | Reason |
|---|---|---|
| Node MCU | **ESP32-C3-WROOM-02** module | Cheaper than SuperMini + extras, good PCB antenna, hand-solderable. Same module as SmartCall receiver rev 2 (proven footprint, flashing header, strap resistors) |
| Master MCU | **ESP32-S3-WROOM-1-N8R2** | One per site: web UI, MP3 bell files, scheduling, PSRAM for buffers, enough pins for codec + HMI |
| Bluetooth | BLE only (installer setup: address, role, Wi-Fi) | The C3 has no Classic BT |
| Node speaker amp | **NS4168** I2S class-D mono amp (eSOP-8), 5 V, 2.5 W into 4 Ω, **fed through a 74HCT125 / 74AHCT125** (either: same pinout, TTL inputs; HCT is the easy-to-buy one) | Digital input (no DAC, no hiss), cheap, hand-solderable. Its logic inputs need 0.7 × VDD = 3.5 V at 5 V (datasheet V1.2), so the C3's 3.3 V I2S lines go through a 5 V AHCT buffer |
| Node mic | **6 mm electret (-42 dB) + rail-to-rail dual op-amp on 3.3 V** (TLV9002 / MCP6002 class): stage 1 preamp + band-pass, stage 2 buffered bias | About ₹35 against a CCTV mic module + 12 V feed + hand box. Output can never exceed 3.3 V |
| Audio format | **Downlink 16 kHz ADPCM (64 kbit/s)**, **uplink 8 kHz ADPCM (32 kbit/s)**, 20 ms frames. Optional **music mode 24 kHz down (96 kbit/s)** for songs | 16 kHz = 8 kHz audio band, good for speech and fine for songs on a 3 W speaker; 24 kHz still fits 250 kbit/s (fewer polls per cycle). Firmware only, no hardware change |
| RS485 transceiver | **3.3 V part, SOIC-8** (SP3485/MAX3485 class; THVD1400 if the client insists) | No 5 V divider. 32 nodes = 32 unit loads: a 1-UL part is enough |
| Bus speed | **250 kbit/s default**, 500 kbit/s option | Margin on cheap cable up to 400 m |
| Bus access | Master polls; a node transmits only when polled or granted | No collisions, deterministic timing |
| Talk mode | **Half duplex**, switched by the master (room PTT or reception TALK/LISTEN). Speaker muted while the room mic is live | No echo, no howl. Full duplex needs no extra bus parts (the polled bus already carries both directions in one 20 ms cycle); it needs echo cancellation, i.e. an S3 node (section 12) |
| Power | **Each node: 9–28 V from the bus pair OR a local 12 V adapter** (diode-OR, 12 V is the CCTV norm, 24 V bus allowed), LM2596S-5.0 buck (40 V part), LDO to 3.3 V | Central supply for compact sites, local adapters or a second injection point for big ones (section 5.2). Owner 2026-12-24: 28 V max in service is enough |
| Cable | 2-pair, 0.5 mm² or thicker, twisted pair for A/B. CAT5e/CAT6 also fine (one pair A/B, other pairs doubled for power) | ~₹10/m instead of CAT6 + switches |
| Assembly | Modules, SOIC/SOP, SOT-223, 1206, THT terminals | Hand-solderable in small batches (no SMT charges); SMT-ready for volume |

---

## 3. Node pin plan (ESP32-C3-WROOM-02, verified against strapping rules)

Rules:
- **GPIO2, GPIO8, GPIO9 are strapping pins**: 10 k pull-ups, nothing may pull them low at
  reset. GPIO2 and GPIO8 drive LEDs **active-low** (LED to 3V3). GPIO9 = BOOT jumper only.
- **GPIO20/21 = UART0** (ROM boot log, flashing): only on the PROG header, nothing else.
- **ADC with DMA works only on ADC1 = GPIO0–4.** Mic and supply sense go there.
- **GPIO18/19 = USB pins**: used as plain GPIO (firmware resets the pins at start). GPIO19
  has a pull-up at boot, so it is an **input** (RS485 RX), never DE.
- No pin ever sees more than 3.3 V.

| GPIO | WROOM-02 pin | Function | Dir | External parts | State at boot |
|---|---|---|---|---|---|
| 0 | 18 | `MIC_ADC` (ADC1_CH0) | Analog in | Op-amp stage 1 output via 1 k + 4.7 nF | ~1.25 V |
| 1 | 17 | `VIN_SENSE` (ADC1_CH1) | Analog in | 150 k / 10 k divider from the node input (36 V → 2.25 V) + 100 nF | – |
| 2 | 16 | `LED_GREEN` status, active-low (strap) | Out | 10 k to 3V3; 3V3 → 470 R → LED → pin | HIGH, off |
| 3 | 15 | `PTT_BTN`, active-low | In | 10 k to 3V3, 1 k series, 100 nF to GND; onboard button + 2-pin header in parallel | HIGH |
| 4 | 3 | `RS485_DE` (DE + /RE tied) | Out | **10 k to GND** | LOW = receive |
| 5 | 4 | `I2S_BCLK` | Out | – | – |
| 6 | 5 | `I2S_LRCK` | Out | – | – |
| 7 | 6 | `I2S_DOUT` → amp DIN | Out | – | – |
| 8 | 7 | `LED_RED_MIC_LIVE`, active-low (strap) | Out | 10 k to 3V3; 3V3 → 470 R → LED → pin | HIGH, off |
| 9 | 8 | `BOOT` (strap) | In | 10 k to 3V3; BOOT pair header (IO9 + GND) | HIGH |
| 10 | 10 | `AMP_EN` (amp CTRL / shutdown) | Out | **10 k to GND** | LOW = amp off (no pop) |
| 18 | 13 | `RS485_TX` → DI | Out | – | driver off at boot |
| 19 | 14 | `RS485_RX` ← RO | In | – (3.3 V transceiver) | – |
| 20 | 11 | `U0RXD`: PROG header only | – | – | – |
| 21 | 12 | `U0TXD`: PROG header only | – | – | boot log |
| EN | 2 | reset | – | 10 k to 3V3 + 1 µF; EN pair header (EN + GND) | – |

Every GPIO is used, on purpose. The I2S pins 5/6/7 are the ones proven on our P10/token
boards.

```c
// firmware config.h, node v2
#define PIN_MIC_ADC        0   // ADC1_CH0
#define PIN_VIN_SENSE      1   // ADC1_CH1, 150k/10k divider
#define PIN_LED_GREEN      2   // active LOW (strap)
#define PIN_PTT            3   // active LOW
#define PIN_RS485_DE       4   // HIGH = transmit, 10k pull-down
#define PIN_I2S_BCLK       5
#define PIN_I2S_LRCK       6
#define PIN_I2S_DOUT       7
#define PIN_LED_MIC_LIVE   8   // active LOW (strap)
#define PIN_BOOT           9   // strap, BOOT jumper
#define PIN_AMP_EN         10  // HIGH = amp on, 10k pull-down
#define PIN_RS485_TX       18  // UART1 TX
#define PIN_RS485_RX       19  // UART1 RX
```

**Flashing** (same as SmartCall receiver rev 2): PROG header GND/TX/RX/5V for a USB-TTL
adapter, plus two separate 2-pin pairs **EN+GND** and **IO9+GND**. Jumper cap on IO9+GND,
short EN+GND once, flash, remove the cap, short EN+GND again. Do not power from the bus /
adapter and the USB-TTL 5 V at the same time.

---

## 4. Node circuit, block by block

### 4.1 Power input (bus or local)

```
BUS IN +V ──┬── (power link JP3) ── BUS OUT +V        JP3 open = this node starts a new power segment
            └── D1 Schottky ──┐
LOCAL DC jack (12 V) ── D2 Schottky ──┴── PTC 0.75 A ─┬── TVS (to GND) ──┬── 470 µF / 50 V, 105 °C long life ── BUCK IN
                                                     └── VIN_SENSE divider (150 k / 10 k) → GPIO1
BUCK OUT 5.0 V ── 470 µF / 10 V + 100 nF ──┬── amp VDD (+ 100 µF at the pin)
                                           └── AMS1117-3.3 ── 22 µF ── 3V3 (C3, transceiver, op-amp)
```

- **Diode-OR (D1, D2)**: the node runs from whichever is present; a local adapter never
  feeds the bus. The Schottky drop does not matter in front of a buck.
- **Buck**: **LM2596S-5.0** (TO-263-5, 40 V max, 3 A, fixed 5 V, ON/OFF tied low), 33 µH
  12×12 mm inductor, SS34 catch diode, 220 µF low-ESR out. Owner 2026-12-24: 12 V normal,
  24 V allowed, 28 V max in service. SMBJ26A TVS on VIN (clamps below the 40 V rating).
  PTC 0.75 A (60 V radial) after the diode-OR.
- **Local supply option cost**: DC jack + one Schottky ≈ ₹10 per node.
- 105 °C long-life electrolytics only (3-year life).

### 4.2 Speaker amp (I2S class-D, SOP-8)

| Amp pin | Connect to |
|---|---|
| BCLK / LRCK / DIN | GPIO5 / GPIO6 / GPIO7 |
| CTRL | GPIO10 + 10 k to GND → 74HCT125 → 100 R → CTRL. 0 V = off (boot), 5 V = right channel |
| BCLK / LRCK / DIN (5 V) | each through the 74HCT125 / 74AHCT125 and a 100 R series resistor (datasheet circuit) |
| VDD | 5 V, 100 µF + 100 nF at the pin |
| OUT+ / OUT– | 2-pin terminal → speaker 4–8 Ω, 3 W (bridged: never tie an output to GND) |

Firmware writes the mono sample to both I2S slots. Volume limited in firmware when the node
runs on bus power and the master reports a long bus (section 5.2).

### 4.3 Mic (onboard electret + op-amp)

```
3V3 ── 100 R ──┬── 47 µF            (clean mic supply)
               └── 2.2 k ──┬── J10 pin 1 → electret lead (+)  J10 pin 2 = GND (1.25 mm plug, IP-camera mic)
                           └── 1 µF ── stage 1 input
Stage 1: non-inverting preamp, gain ~100 (40 dB), band-pass ~150 Hz – 3.8 kHz,
         biased at VREF; output → 1 k → GPIO0, 4.7 nF to GND
Stage 2: VREF buffer: divider 3.3 V → ~1.25 V (middle of the C3 ADC range at 12 dB
         attenuation), unity-gain buffer, 10 µF
```

- ADC samples at 16 kHz; firmware decimates to 8 kHz for the uplink (better anti-alias),
  then high-pass, noise gate, soft limiter, slow AGC for listen-in (all from v1 section 4.3).
- One gain-setting resistor position (or a small trimmer footprint) for large halls.
- Mounting: wall box at hand height (~1.2 m), speaker high (~2.5 m) on a 2-core wire, mic
  hole facing the room, away from windows and the speaker.

### 4.4 PTT and LEDs

```
3V3 ── 10 k ──┬── 1 k ── onboard 12 mm PTT button + 2-pin header (remote PTT) ── GND
GPIO3 ────────┘   100 nF GPIO3 to GND
3V3 ── 470 R ── GREEN LED ── GPIO2      (10 k GPIO2 → 3V3)
3V3 ── 470 R ── RED LED   ── GPIO8      (10 k GPIO8 → 3V3)   MIC LIVE: lit whenever the mic is streaming
```

A bi-colour LED (common anode to 3V3) fits the same two pins.

### 4.5 RS485 bus (3.3 V transceiver)

| Transceiver pin | Connect to |
|---|---|
| RO | GPIO19 (direct, 3.3 V part) |
| /RE + DE | GPIO4 + 10 k to GND |
| DI | GPIO18 |
| VCC | 3V3 + 100 nF at the pin |
| A / B | PTC 1206 50 mA each → bus A / B; SM712 on the transceiver side of the PTCs |

- **Bus terminals**: J1 BUS IN and J2 BUS OUT, 4-pin 5.08 mm pluggable (1 A, 2 B, 3 +V,
  4 GND), A/B/GND straight through, +V through JP3 (power link).
- **JP1 TERM**: 120 Ω across A/B, fitted only on the last node (the master is the other
  end and has 120 Ω fixed).
- **Bias**: fitted on the master only (fail-safe idle). Nodes have none.
- GND is the power return, so all nodes share one ground; no separate G wire needed.
- **Link LEDs (site diagnosis, owner 2026-12-24)**, no GPIO used, next to BUS OUT:
  D8 RX green (3V3 - R26 1k - LED - RO) and D9 TX red (DE - R27 1k - LED - GND).
  Silk: "RX+TX blink = OK". Green part with Vf about 2 V (570 nm), not 525 nm InGaN.

  | RX green | TX red | Meaning |
  |---|---|---|
  | off | off | no bus / master off / A or B open |
  | blinking | blinking | **link OK**: polled and answering |
  | blinking | off | data arrives, node never answers: address not set, baud, firmware |
  | mostly solid | any | **A and B swapped** (idle bus reads inverted; bias is on the master) |

  Firmware adds the detail on the STATUS LED (to do in P2): slow blink = no poll for 2 s,
  fast blink = frames arrive with CRC errors (noise, termination, swapped pair), solid = polled OK.
- The reusable KiCad block `Smart Nurse Calling system/PCB/lib/Jenix_Blocks.kicad_blocks/RS485_MAX485`
  is the 5 V MAX485 version. The 3.3 V version with PTCs, SM712 and the RX/TX LEDs is block
  `RS485_3V3_STRIP` (SmartCall receiver rev 2.1, one terminal); the node has IN/OUT terminals.

---

## 5. Master and bus power

### 5.1 Master (ESP32-S3)

| Block | Choice |
|---|---|
| MCU | ESP32-S3-WROOM-1-N8R2, antenna over the board edge, USB-C (native USB) + BOOT/EN buttons |
| Audio I/O (fit when needed) | ES8388 codec: **3.5 mm TRS mic jack** for a desk gooseneck mic (section 5.1.1), aux in (bell player), aux out + RCA (external PA amp), optional PAM8403 monitor speaker |
| RS485 | Same 3.3 V transceiver, **fixed 120 Ω + bias**, PTCs + SM712 |
| Bus power | 24 V SMPS in (2-pin), reverse diode, **PTC 3 A** + TVS on the bus +V, 470 µF / 50 V |
| HMI | Optional 4-pin header (5 V, GND, TX, RX) for a 5" UART touchscreen |
| Buttons | Emergency all-call PTT |
| Paging | Jenix app (native mic over Wi-Fi LAN), local aux mic, scheduled MP3 bells |
| Web UI | Setup, room names, zones, bell schedule, PIN login. Not used for live mic (HTTPS rule) |

#### 5.1.1 Master paging mic (owner 2026-12-24: gooseneck mic on the master instead of a browser mic)

- **Use**: a ready-made **desktop gooseneck condenser (electret) mic with a 3.5 mm plug**, the
  kind sold for PCs / conference desks (~₹400–900). They need "plug-in power" (2–5 V bias),
  which the master gives.
- **Master jack**: 3.5 mm TRS socket. Tip and ring joined = mic input, sleeve = GND. Bias:
  2.2 k from a filtered 3.3 V (100 R + 47 µF) to the tip, 1 µF to the ES8388 mic input
  (PGA up to +24 dB, plus digital gain). Jumper removes the bias for a dynamic mic or a line
  source.
- **PTT**: the master's TALK button (or the app) opens the mic. A gooseneck with its own
  on/off switch just mutes.
- **Dynamic PA paging mics** (XLR, no bias, low output) also work with the bias jumper
  removed and more gain, through an XLR-to-3.5 mm cable. Electret is the default.
- The ES8388 does it all, so no extra preamp chip.

Pins for the S3 master are fixed at its schematic stage (S3 has enough GPIO; keep
GPIO0/3/45/46 strap rules and the USB pins 19/20 free).

### 5.2 Central power or local power (installer table)

The far node needs ≥ 9–12 V. Copper 0.5 mm² ≈ 34 Ω/km, so the loop (out + back) of a
400 m bus is ≈ 27.5 Ω. With nodes spread along the cable, the usable power at 24 V is:

| Power pair | Bus length | Power for all nodes | Per node (32 nodes) | Use |
|---|---|---|---|---|
| 0.5 mm² | 400 m | ~15 W | ~0.5 W | Too little for a loud all-call: split power or local adapters |
| 0.5 mm² | 200 m | ~31 W | ~1 W | OK for normal PA volume |
| 1.0 mm² | 400 m | ~31 W | ~1 W | OK |
| 1.5 mm² | 400 m | ~47 W | ~1.5 W | OK, loud |

Each node takes about 0.2 W idle (Wi-Fi off). Speech/music at normal PA volume averages
0.5–1 W per 3 W speaker.

Options when the table says "too little" (no hardware change, same PCB):
1. **Split the power**: open JP3 at a middle node and connect a second 24 V supply there.
   Data runs straight through.
2. **Local adapters** for the far rooms (12 V into the DC jack); they still use bus data.
3. Thicker power pair.

The master reports every node's `VIN_SENSE`, so the installer sees a weak segment in the
app before the customer does.

---

## 6. RS485 protocol (v2 draft; final in `docs/RS485_PROTOCOL.md`, phase P3)

**Link**: UART1 250000 8N1 (500000 option), ESP-IDF `UART_MODE_RS485_HALF_DUPLEX`, DE on
GPIO4 driven by the UART.

**Frame**:
```
| 0xA5 0x5A | LEN (2) | DST (1) | SRC (1) | TYPE (1) | SEQ (1) | PAYLOAD (0..240) | CRC16-CCITT (2) |
DST: 0x00 master, 0x01..0x20 nodes, 0xFF broadcast (+ 32-bit room mask in AUDIO_DOWN)
```

| TYPE | Name | Use |
|---|---|---|
| 0x01 | POLL | Master: "anything to report?" |
| 0x02 | STATUS | Node: PTT, VIN, errors, firmware version, mic-box/mic OK |
| 0x10 | AUDIO_DOWN | 20 ms of 16 kHz ADPCM (160 B) + room mask + granted uplink ID |
| 0x11 | AUDIO_UP | 20 ms of 8 kHz ADPCM (80 B) from the granted node |
| 0x20 | CMD | Volume, mute, listen on/off, talk grant, chime, reboot, OTA trigger, set address |
| 0x21 | ACK | |
| 0x30 | DISCOVER / ASSIGN | Address setting (PTT hold 5 s at power-up, or BLE from the app) |

**Bus budget, 20 ms cycle at 250 kbit/s (25 bytes/ms = 500 bytes per cycle):**
- AUDIO_DOWN 172 B ≈ 6.9 ms; AUDIO_UP 92 B ≈ 3.7 ms (only when a room is live).
- Left ≈ 8 ms ≈ 8 polls per cycle: **32 nodes polled every ~80 ms** even during a call.
  PTT alert reaches reception in < 100 ms.
- At 500 kbit/s every number halves (short buses).

**Node rules**:
- Boot with Wi-Fi off. Valid RS485 frames within 3 s → wired mode. No bus → Wi-Fi mode
  (same packets over UDP/WebSocket to the master). Wi-Fi turns on in wired mode only for
  OTA (CMD).
- **Bus-loss watchdog**: no valid frame for 1.5 s → mic off, MIC-LIVE LED off, amp off.
- MIC-LIVE LED is switched by the same code path that starts the mic stream; there is no
  command that streams with the LED off.
- PTT: 30 ms debounce; held > 60 s = stuck/shorted, ignored and reported.
- Jitter buffer 40–60 ms. Mouth-to-speaker latency ~120–150 ms (fine for PA).

**Wi-Fi nodes**: all-call to Wi-Fi nodes is unicast per node. Recommend ≤ 8 Wi-Fi nodes
per master.

---

## 7. Apps

- **Jenix app (Jenix One)**: Intercom screen: room grid (online/offline/VIN), TALK to one,
  a group or all, LISTEN to a room, PTT call alerts with sound, music/prayer library and
  schedule (reuse Smart School Bell scheduling).
- **Web UI on the master**: setup, room names, zones, schedules, PIN login (reception vs
  principal). No live mic in the browser.
- **BLE (installer)**: node address, role, Wi-Fi for Wi-Fi nodes.

---

## 8. Node BOM (target, hand assembly, verify with real quotes)

| Qty | Part | Note |
|---|---|---|
| 1 | ESP32-C3-WROOM-02 | |
| 1 | NS4168 I2S amp (eSOP-8) + 74HCT125 or 74AHCT125 (SOIC-14) level shifter; NOT HC / AHC / LVC / x126 | |
| 1 | Dual rail-to-rail op-amp SOIC-8 (TLV9002 / MCP6002 class) | Mic preamp + VREF |
| 1 | Electret mic on a lead with 1.25 mm 2-pin plug (IP-camera type), plugs into J10 (PicoBlade 53047 / MX1.25 socket) | |
| 1 | 3.3 V RS485 transceiver SOIC-8 (SP3485 class) | |
| 1 | SM712 TVS (SOT-23) + 2 × PTC 1206 50 mA | Bus A/B protection |
| 1 | LM2596S-5.0 (TO-263-5) + 33 µH 12×12 inductor + SS34 + 220 µF | 40 V part |
| 1 | AMS1117-3.3 (SOT-223) | |
| 2 | SS34 (diode-OR), 1 × PTC 0.75 A radial, 1 × SMBJ26A | Input |
| 2 | 4-pin 5.08 mm pluggable terminals (BUS IN / OUT), 1 × 2-pin (speaker), 1 × DC jack | |
| 4 | Headers: PROG 1x4, EN+GND, IO9+GND, remote PTT; jumpers JP1 TERM, JP3 power link | |
| 1 | 12 mm PTT button, 2 × 5 mm LEDs (green status, red MIC LIVE) | |
| – | 1206 passives, 105 °C long-life electrolytics | |
| 1 | PCB 94 × 72 mm (+ antenna overhang), 2 layers | |

Box, 2-core speaker wire and a 4 Ω 3 W speaker per room are extra. The client's estimate for
a similar node was ~₹600 PCB-assembled + ~₹145 box/speaker; v2 should land in the same
range. Get real quotes at P0.2.

---

## 9. Test setups

| Setup | Purpose |
|---|---|
| T1 Bench: 1 node + phone over BLE | Audio quality, mic level, PTT, LEDs, volume, no pops |
| T2 Bench: master + 1 node, 2 m cable | Protocol, PTT call, listen-in, broadcast |
| T3 Long cable: master + 1 node over a **305 m reel** | Signal margin at 250 k / 500 k, VIN at the far end with central power |
| T4 Master + 3–5 nodes, mixed cable, mixed power (bus + local) | Group/broadcast, polling under load, power segments |
| T5 Power: all-call at full volume, measure VIN at the last node for 0.5 / 1.0 mm² | Confirm the section 5.2 table |
| T6 Soak: 72 h, music every 30 min | Stability, heat, memory leaks |

---

## 10. Work plan and progress (tick as done)

### P0: Decisions and parts
- [x] P0.1 v1 plan confirmed (2026-12-04)
- [x] P0.1a v2 direction agreed after the client enquiry (2026-12-24): WROOM-02 node, S3 master, 2-pair bus with bus-or-local power, 16/8 kHz audio, half duplex
- [ ] P0.2 Real quotes for the v2 node BOM (buck part, I2S amp, transceiver, op-amp)
- [x] P0.3 Mic level work (v1, still valid for the filter/gate/limiter design)
- [x] P0.4 Firmware base: **ESP-IDF 5.x** (bring-up firmware already on IDF 5.3)
- [x] P0.5 ~~Reply to the client~~: not needed (owner 2026-12-24: an enquiry, not an order; we use it to improve our own product)

### P1: Node PCB rev 1 (replaces the v1 zero PCB)
The v1 zero PCB (SuperMini, MAX98357A module, CCTV mic) is dropped. The v2 parts are SMD
modules/ICs, so go straight to a KiCad node PCB (same script flow as the SmartCall receiver).
- [x] P1.1 Schematic (sections 3–4), ERC clean (2026-12-24, `hardware/node_pcb/make_schematic.py`)
- [ ] P1.2 RS485 3.3 V bus block (`RS485_3V3_BUS`) in `Jenix_Blocks.kicad_blocks`
- [x] P1.3 PCB layout 94 × 72 mm, antenna over the edge, routed, DRC clean, fab files: `hardware/node_pcb/node_rev1/fab/JNX-2WS-N_rev1_gerber.zip` (2026-12-24); BOM + CPL for the SMT assembler in the same folder (`python hardware/node_pcb/make_bom.py`,
  column "Part rule": EXACT PART / SPEC MUST MATCH / GENERIC; edit notes in make_bom.py)
- [ ] P1.4 Build 3 boards by hand
- [ ] P1.5 Bring-up: power (bus and local), flash, tone, mic meter, PTT/LEDs, RS485 echo at 250 k and 500 k
- [ ] P1.6 Boot check: 20 power cycles, no pop, no bus traffic at boot

**Bring-up firmware**: `firmware/slave_bringup/` (IDF 5.3). Update `main/board.h` to the
section 3 pins (I2S stays 5/6/7; RS485 moves to 18/19/4; LEDs to 2/8 active-low; amp
enable to 10; add VIN sense on 1). Commands stay: `tone`, `mic`, `rec`, `loop`, `led`,
`485 echo`, `485 send`.

### P2: Node firmware, standalone (BLE)
- [ ] P2.1 Audio out: I2S + ADPCM decoder + jitter buffer (16 kHz)
- [ ] P2.2 Mic: ADC continuous 16 kHz → decimate to 8 kHz, HPF, gate, limiter, AGC, ADPCM
- [ ] P2.3 BLE GATT (CTRL / AUDIO_IN / AUDIO_OUT / EVENT) + test PWA
- [ ] P2.4 Settings in NVS: address, volume, mic gain, role
- [ ] P2.5 Pass T1

### P3: RS485 protocol, master + 1 node
- [ ] P3.1 Freeze `docs/RS485_PROTOCOL.md`
- [ ] P3.2 Master (S3) PCB rev 1 or dev-board bench master
- [ ] P3.3 Master: poller, audio scheduler, grant logic, VIN report
- [ ] P3.4 Node: address filter, room mask, PTT, listen-in, bus-loss watchdog
- [ ] P3.5 Pass T2, T3, T5

### P4: Master ↔ app
- [ ] P4.1 Master Wi-Fi provisioning (Jenix flow) + LAN link
- [ ] P4.2 Jenix app Intercom screen
- [ ] P4.3 Music/prayer library + scheduler (School Bell logic)
- [ ] P4.4 Wi-Fi node mode
- [ ] P4.5 Pass T4

### P5: Reliability
- [ ] P5.1 Pass T6 (72 h soak)
- [ ] P5.2 Watchdogs, bus error recovery, auto-rejoin, OTA of nodes through the master

### P6: Productization
- [ ] P6.1 Enclosure: wall box (mic, PTT, LEDs), speaker bracket
- [ ] P6.2 Installer manual (cable, power table 5.2, termination, addressing) + user manual
- [ ] P6.3 Pilot install in 1 school (5–10 rooms)

---

## 11. Progress log

| Date | Phase | What was done | Result / next |
|---|---|---|---|
| 2026-12-04 | P0–P1 | v1 plan, zero-PCB layout, bring-up firmware (see `PROJECT_MASTER_v1.md` log) | – |
| 2026-12-24 | P0 | Client enquiry spec v3 reviewed (2-pair, central 24 V, S3 master, C3-WROOM-02 nodes). 9 problems found (section 1.1). **v2 plan written**: WROOM-02 node, 9–36 V bus-or-local power, I2S SOP-8 amp, onboard electret + op-amp, 3.3 V transceiver, 250 kbit/s, 16 kHz down / 8 kHz up, half duplex, Jenix app paging. Zero PCB dropped in favour of a node PCB | P0.2 quotes, P0.5 client reply, P1.1 schematic |
| 2026-12-24 | P1 | Owner: 28 V buck OK (12 V normal), easy flashing, 16 kHz OK (songs too), half duplex, app paging + gooseneck mic on the master, bus-or-local power by jumper. Node schematic (ERC clean) + PCB 94 × 72 mm: LM2596S-5.0, NS4168 + 74AHCT125 (datasheet: inputs need 3.5 V), MCP6002 mic, SP3485, flashing as SmartCall rx rev 2 | Routed + DRC clean, gerbers JNX-2WS-N_rev1. Next: P1.4 build 2 nodes, bring-up fw to v2 pins (board.h) |

---

## 12. Open points and later upgrades

1. **Full duplex** (owner asked 2026-12-24 what hardware it needs): **no extra bus parts**.
   The 2-wire bus is half duplex electrically, but the master polls, so one 20 ms cycle
   carries 16 kHz down + 8 kHz up (96 kbit/s of 250). What full duplex really needs is
   **acoustic echo cancellation** at the node (speaker and mic share one box), which the C3
   cannot run. A "premium node" = ESP32-S3-WROOM-1 instead of the C3 (+~₹150), same amp,
   mic and RS485 parts, ESP-SR AEC in firmware, and the mic mounted away from the speaker.
   The reception side then also needs a headset or AEC. Half duplex stays the default.
2. **Loudness**: 2.5–3 W is fine for a classroom. Halls/factories need a 10–20 W stage
   (I2S DAC + TPA3118 at 24 V) on a "hall node" variant.
3. **More than 32 nodes**: 1/8-UL transceiver (up to 256 nodes) or a second bus port on the
   master.
4. **Privacy/legal**: listen-in always lights MIC-LIVE (hardware-linked in firmware path),
   optional chime at start. State it in the user manual.
5. **Bring-up firmware**: `firmware/slave_bringup` still drives the v1 hardware (RGB pixel
   on IO4, MAX98357A SD, RS485 on 20/21). Move it to the section 3 pins before P1.5.
