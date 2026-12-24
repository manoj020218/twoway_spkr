# Smart Two Way Speaker — Project Master Document

Owner: Jenix (Jenix One IoT product line)
Status: **Phase 0: plan ready, hardware not built** (2026-12-04)
Working name: **Jenix TalkBack**: a two-way announcement and intercom system on RS485.

Read this once from top to bottom. Section 9 is the work plan with check boxes.
Section 10 is the progress log. Update both as work moves.

---

## 1. Intent and final goal

A **wired two-way PA and intercom system** for schools. It is also sold for
hospitals, factories, hotels and other large sites.

```
 Principal's phone (app)
        │ Wi-Fi (BLE for setup)
        ▼
 ┌──────────────┐   RS485 daisy chain: A, B, G  (CAT5/CAT6 or shielded twisted pair)
 │ MASTER unit  │──────┬───────────┬───────────┬──────── ... up to 31 slaves / segment
 │ (Principal)  │      │           │           │
 └──────────────┘   SLAVE 1     SLAVE 2     SLAVE n      each slave: own 12 V 1.2 A adapter
                    Class 1A    Class 1B    Lab          speaker + mic + PTT button
```

Functions (v1):

| # | Function | Direction |
|---|---|---|
| F1 | **Announce to one room, a group of rooms, or all rooms (broadcast)** | Master to slaves |
| F2 | **Play music or recordings** (morning prayer, national anthem, bell tones), manually or on a schedule | Master to slaves |
| F3 | **Talk-back**: a room presses **PTT**, the principal gets a call alert, the room talks (walkie-talkie style) | Slave to master |
| F4 | **Listen-in**: the principal picks a room and hears that room's mic. The room's **red MIC-LIVE LED lights** (privacy) | Slave to master |
| F5 | **Status**: the app shows online/offline, supply voltage and errors for each room | Both ways |

**One board design for both roles.** The master is the same PCB as a slave.
Its role, address and bus termination/bias are set by configuration and
jumpers. That means one BOM, one firmware image and one test jig. The master
also gets Wi-Fi to talk to the app.

---

## 2. Key engineering decisions (and why)

| Topic | Decision | Reason |
|---|---|---|
| MCU | **ESP32-C3 SuperMini** | Cheap. Has Wi-Fi and BLE, 1 x I2S, an ADC with DMA, and 2 UARTs. You already use it in products |
| Bluetooth | **BLE only**. The C3 has **no Classic BT** (no A2DP, no SPP) | Phase-2 phone tests use **BLE GATT** (custom service), not a Bluetooth speaker profile |
| Speaker amp | **MAX98357A** I2S class-D, 5 V, about 3 W into 4 ohm | No DAC needed. Pins already proven on your C3 boards |
| Mic | **CCTV mic module** (12 V, preamp built in) through a level trimmer, DC bias and anti-alias filter into the **ADC1** pin | C3 ADC in continuous (DMA) mode at 16 kHz is enough for voice |
| Audio format on bus | **16 kHz mono, IMA-ADPCM 4:1, 64 kbit/s**, 20 ms frames | Voice-band PA quality, and it fits easily on RS485 |
| RS485 transceiver | **MAX485 (DIP-8 IC)** at 5 V, with a resistor divider on RO. Drop-in for later: MAX3485 at 3.3 V | MAX485 is a 5 V part and its RO output is 5 V. **C3 pins are NOT 5 V tolerant** |
| Bus speed | **250 kbit/s by default** (500 kbit/s option for short runs) | Good for about 400–600 m on proper twisted pair. Enough bandwidth for audio plus polling (section 6) |
| Bus access | **Master polls; a slave only transmits when asked or granted** | No collisions, and timing is deterministic |
| Talk mode | **Half duplex (PTT)** in v1 | No echo or feedback problems. Speaker amp is muted (SD low) while the room mic is live |
| Power | 12 V adapter, input protection, **buck to 5.1 V** (3 A module) | 12 V x 1.2 A = 14 W. The slave needs about 6 W peak |
| Nodes per bus | 32 unit loads (MAX485 = 1 UL): **1 master + 31 slaves** per segment | Production PCB: a 1/8-UL part (THVD1450 / MAX13487) allows 256 nodes, or add repeaters |

---

## 3. ESP32-C3 SuperMini pin plan (final, verified against strapping/boot rules)

Pins on the SuperMini header: `5V GND 3V3 GPIO4 3 2 1 0` on one side,
`GPIO5 6 7 8 9 10 20 21` on the other.

Rules this plan follows:
- **GPIO2, GPIO8, GPIO9 are strapping pins.** They must not be pulled low at
  reset. GPIO2 only drives an active-low LED with a pull-up. GPIO8 (onboard
  LED) and GPIO9 (onboard BOOT button) are left to the board.
- **ADC with DMA works only on ADC1 = GPIO0–4.** The mic goes there.
- **GPIO18/19 = USB** (flashing and log). Not used.
- **GPIO21 = UART0 TX.** The ROM prints a boot log on it, but the RS485 driver
  is held disabled at boot (DE pulled low), so nothing reaches the bus.
- **No pin is ever driven to 5 V.** RS485 RO goes through a divider.

| GPIO | Function | Dir | External parts on the pin | State at boot |
|---|---|---|---|---|
| **0** | `MIC_IN` (ADC1_CH0) | Analog in | Mic bias/filter network (section 4.3) | Analog, ~1.2 V |
| **1** | `RS485_DE_RE` (DE and /RE tied) | Out | **10 k to GND** | LOW = receive, driver OFF |
| **2** | `LED_MIC_LIVE` red, active-low | Out | 10 k to 3V3; 3V3 → 470 R → LED → pin | HIGH (strap safe, LED off) |
| **3** | `PTT_BTN` active-low | In | 10 k to 3V3, 100 nF to GND, 1 k series to button | HIGH |
| **4** | `STATUS_PIXEL` WS2812 data (your Jenix status-LED convention) | Out | 330 R series | – |
| **5** | `I2S_BCLK` → MAX98357A BCLK | Out | – | – |
| **6** | `I2S_LRC` (WS) → MAX98357A LRC | Out | – | – |
| **7** | `I2S_DOUT` → MAX98357A DIN | Out | – | – |
| **8** | Onboard blue LED (strap) | – | **leave free** | HIGH |
| **9** | Onboard BOOT button (strap). Firmware also uses it as the CONFIG/BLE-pair button (long press) | In | **leave free** | HIGH |
| **10** | `AMP_SD` (amp enable/mute) | Out | **10 k to GND** | LOW = amp off (no pop) |
| **20** | `RS485_RX` (UART1 RX) ← MAX485 RO | In | **RO → 2.2 k → pin, pin → 3.3 k → GND** (5 V becomes 3.0 V) | – |
| **21** | `RS485_TX` (UART1 TX) → MAX485 DI | Out | direct | ROM log (harmless, driver off) |

All usable pins are now taken. That is on purpose: no spare pin means no
spare-pin guessing later. Supply monitoring of the 12 V input is not in the
v1 slave. Add it on the production PCB if pins allow (see section 11).

Firmware constants (copy into `config.h`):

```c
#define PIN_MIC_ADC        0   // ADC1_CH0
#define PIN_RS485_DE       1   // HIGH = transmit
#define PIN_LED_MIC_LIVE   2   // active LOW
#define PIN_PTT            3   // active LOW
#define PIN_STATUS_PIXEL   4   // WS2812
#define PIN_I2S_BCLK       5
#define PIN_I2S_LRC        6
#define PIN_I2S_DOUT       7
#define PIN_BOOT_CFG       9   // onboard BOOT button
#define PIN_AMP_SD         10  // HIGH = amp on (left ch), LOW = shutdown
#define PIN_RS485_RX       20
#define PIN_RS485_TX       21
```

---

## 4. Circuit, block by block (for the zero PCB)

Build and test **one block at a time**, in the order of section 9 (P1).
Never power the next block until the previous one passes its test.

### 4.1 Power input and 5 V rail

```
12V DC jack/terminal (+) ── PTC 1A (or 1A fuse) ── 1N5822 (A→K) ┬── 470µF/25V ──┬── BUCK IN+
                                                                │   + 100nF     │
                                                          P6KE15A TVS to GND    └── to MIC supply filter (4.3)
12V (–) ─────────────────────────────────────────────────── GND (main ground)

BUCK OUT (set to 5.10 V BEFORE connecting any load) ──┬── 1000µF/10V + 100nF  (near MAX98357A VIN)
                                                      ├── MAX485 VCC (pin 8) + 100nF at the pin
                                                      ├── 1N5819 (A→K) ── C3 SuperMini "5V" pin + 100µF/10V   (see note)
                                                      └── 1N4148 (A→K) ── WS2812 VDD + 100nF   (≈4.4 V, see note)
```

- **Buck module**: MP1584EN (3 A) or LM2596 module. Turn its trimmer to
  **5.10 V with no load connected**, then glue the trimmer.
- **1N5819 into the C3's 5V pin**: with USB plugged in for flashing, this stops
  USB VBUS and the buck output from feeding into each other. The C3 still
  gets about 4.7 V, and its onboard LDO makes 3.3 V.
- **1N4148 into the WS2812**: the WS2812 then runs at about 4.3 V, so its
  input threshold (0.7 x VDD = 3.0 V) is met by the C3's 3.3 V data line.
  This is the standard fix for a 3.3 V MCU driving a 5 V LED. Limit
  brightness in firmware (about 20 mA).
- 3V3 for pull-ups and mic bias comes from the SuperMini **3V3 pin**.
  Load is under 5 mA.

### 4.2 Speaker amp: MAX98357A breakout

| Breakout pin | Connect to |
|---|---|
| VIN | 5V rail (1000 µF + 100 nF right at the pin) |
| GND | GND (short, thick wire back to the buck GND) |
| BCLK | GPIO5 |
| LRC | GPIO6 |
| DIN | GPIO7 |
| SD | GPIO10, **plus 10 k from SD to GND** |
| GAIN | **leave open = 9 dB** (100 k to GND = 15 dB if more volume is needed) |
| OUT+ / OUT– | Speaker, **4 ohm 3–5 W** (or 8 ohm). **Never connect either output to GND.** The outputs are bridged (BTL) |

Why the 10 k on SD: the breakout has a 1 M pull-up from SD to VIN. Without
the 10 k pull-down, the amp turns on while the C3 is still booting and you
hear a pop and hiss. With it, SD sits at about 0.05 V (shutdown) until
firmware drives it HIGH. When HIGH (3.3 V), the amp plays the **left**
channel. Firmware writes the same mono sample to both I2S slots.

### 4.3 CCTV mic input (bias + level + anti-alias)

```
12V (after 1N5822) ── 100R ──┬── CCTV mic "+12V"
                           └── 220µF/25V to GND             (RC filter: stops buck noise reaching the mic preamp)

CCTV mic "AUDIO" ── top of 10k trimmer (VR1) ── bottom of VR1 to GND
                    wiper of VR1 ── C1 100nF (X7R ceramic/film, ≥16 V) ┬── BIAS NODE
                                                                       │
3V3 ── 100R ──┬── 47µF to GND   (clean bias supply)                    │
              └── 47k ─────────────────────────────────────────────────┤
                                                    27k to GND ────────┘
BIAS NODE ── 4.7k ──┬── GPIO0 (MIC_IN)
                    └── 4.7nF to GND  (anti-alias, fc ≈ 7.2 kHz; also holds charge for the ADC sampler)
                    4.7k also limits current into the pin's clamp diodes if the mic is over-driven (< 0.7 mA worst case)

CCTV mic "GND" ── to the GND star point near the C3 GND pin (separate wire, not shared with speaker/amp current)
```

**Mic used: Jenix pencil-type CCTV pickup mic (SKU JNX-000086)**, preamp type
with its own volume knob, 12 V DC jack in, RCA audio out. The product page
lists no electrical specs. Measured by us: **RCA centre pin = 2.8 V DC
maximum** (2026-12-04).
- That 2.8 V is the preamp's **DC offset**, not audio. C1 blocks it, so the
  ADC only sees the AC voice signal riding on our own 1.2 V bias. 1.6 V DC
  sits across C1; use a ceramic/film part rated ≥16 V.
- Safety margin: even if C1 is left out or shorted by mistake, 2.8 V is below
  3.3 V, so GPIO0 cannot be damaged. The reading is just wrong (it clips
  above about 2.5 V).
- RCA wiring: **centre pin = AUDIO** (to VR1 top), **sleeve = GND** (mic GND
  star). The mic's DC jack is fed from the filtered 12 V (100 R + 220 µF)
  above.
- Leave the mic's own volume knob at the factory setting. Then set VR1 so loud
  speech does not clip (section 9, P1.4). Two level controls give enough
  range for both a small classroom and a large hall.
- **Level target.** The preamp is strong: shouting at 10 mm gave 3.8 V AC
  (about 10 Vpp). The ADC takes about 0.8 V AC (2.3 Vpp). Set the level for
  **real use, not for shouting at the mic**:
  1. Have someone speak at a normal loud voice 30 cm from the mic (PTT use).
  2. Turn VR1 until GPIO0 shows about **0.25–0.3 V AC** on the meter. Speech
     peaks are 3–4x the meter reading, so 0.3 V AC already uses most of the
     ±1.2 V ADC range. **Measured: 0.3 V AC at 30 cm with the factory knob, so
     VR1 sits at (or near) the top.** Leave the mic knob at the factory
     setting.
  3. Firmware AGC raises quiet signals (listen-in from 2 m away) and the
     limiter catches the occasional shout.
  4. If VR1 has to sit almost at the bottom to reach 0.5 V, turn the **mic's
     own knob** down instead and set VR1 again. Lowering the gain in the
     preamp gives less hiss than cutting it down afterwards.
  If someone shouts into the mic, the 4.7 k series resistor keeps the
  current into GPIO0 small. The audio clips for a moment, but nothing is
  damaged.

- Bias point = 3.3 V x 27 k / 74 k ≈ **1.2 V**. That is the middle of the
  C3 ADC range at 12 dB attenuation (0 to about 2.5 V). Usable swing is
  about 2.3 Vpp.
- **C1 = 100 nF with the 17 k bias resistance makes a hardware high-pass at
  about 94 Hz.** Measured: a motorbike 15 ft (4.5 m) away gave 1.2 V AC, more
  than normal speech at 30 cm. Most bike/traffic/fan/mains-hum energy is below
  about 150 Hz. Cutting it before the ADC stops it from using up the range and
  clipping speech. Voice intelligibility is unaffected (telephones cut at
  300 Hz).
- **VR1 sets the level once.** Speak at normal distance and turn VR1 until the
  firmware's peak meter (Phase 2 debug) shows peaks around 70 % of full
  scale. Firmware then adds:
  - a 2nd-order high-pass at 150 Hz
  - a **noise gate** (mic frames below a threshold are sent as silence, so road
    noise is not broadcast between words)
  - a **soft limiter** (loud bursts like horns and bikes are pulled down
    without hard clipping)
  - a slow AGC for listen-in mode
- **Mounting**: place the mic on the wall facing into the room, on the side
  away from road-facing windows and doors, and at least 1 m from the speaker.
- If you use a **bare 2-pin electret capsule** instead of a CCTV module, it
  needs a preamp stage (e.g. MAX9814 module, whose output then goes to C1).
  A bare capsule is far too weak to feed the ADC directly.
- Keep mic wires twisted and well away from the speaker wires and the buck
  module.

### 4.4 PTT (in the MIC box) and LEDs (on the main board)

```
3V3 ── 10k ──┬── 1k ── J5 pin 4 ──(cable)── PTT switch in MIC box ── J5 pin 2 (GND)
GPIO3 ───────┘   + 100nF from GPIO3 to GND (debounce, ESD)

3V3 ── 470R ── RED LED (A→K) ── GPIO2 ;  plus 10k GPIO2 → 3V3     "MIC LIVE" (privacy indicator, front panel)
GPIO4 ── 330R ── WS2812 DIN  (VDD from 1N4148 rail, GND)           status: boot/online/call/error colours
```

The PTT pull-up, 1 k series resistor and 100 nF are on the main board, so
the button can sit in the MIC box at the end of the cable. The MIC-LIVE LED
and the status pixel stay on the main unit.

### 4.4a MIC + PTT box (separate box near the user's hand)

The CCTV mic and the PTT button live in a small desk/hand box. **One 4-pin
connector (J5)** joins it to the main PCB:

| J5 pin | Signal | In the MIC box |
|---|---|---|
| 1 | +12V (filtered by R1 100 R + C50 220 µF on the main board) | mic DC jack centre (+) |
| 2 | GND / cable shield | mic DC jack sleeve, RCA sleeve, one side of the PTT switch |
| 3 | AUDIO | RCA centre pin |
| 4 | PTT | other side of the PTT switch (momentary, normally open) |

- **Cable**: 4-core **shielded**, up to 5 m. AUDIO and PTT on two cores, +12V
  on one core. GND goes on the fourth core *and* the shield, which is joined
  to pin 2 at the main-board end only.
- **Panel connector**: a GX16-4 aviation plug and socket (locking, cheap in
  India). On the main PCB, J5 is a 4-pin 5.08 mm screw terminal wired to the
  panel socket.
- **Unplugged cable is safe**: PTT reads "released" (board pull-up), so the
  mic can never be keyed by an open cable. Firmware also reports a missing mic
  box from the noise floor (the preamp always hisses a little; a bare bias
  point does not). It treats a PTT held over 60 s as a stuck button or a
  shorted cable and ignores it until released.
- **Later option (not in v1)**: a 6-pin connector adds the MIC-LIVE LED to the
  box as well.

### 4.5 RS485 (MAX485 DIP-8)

| MAX485 pin | Connect to |
|---|---|
| 1 RO | 2.2 k → GPIO20; GPIO20 → 3.3 k → GND |
| 2 /RE | tie to pin 3 |
| 3 DE | GPIO1, **plus 10 k to GND** |
| 4 DI | GPIO21 |
| 5 GND | GND |
| 6 A | Bus A (both terminals, see below) |
| 7 B | Bus B |
| 8 VCC | 5V, plus 100 nF from pin 8 to pin 5, right at the chip |

Bus terminals: **two 3-pin screw terminals, BUS-IN and BUS-OUT, wired in
parallel** (A–A, B–B, G–G). The cable comes in on one and leaves on the
other, so the chain is never broken.

```
A ──┬───────────────┬─────────── (JP1 TERM) ── 120R ── B       JP1: fit ONLY on the two END units of the chain
    │               │
    └ (JP2A BIAS) 560R to 5V      B ── (JP2B BIAS) 560R to GND JP2A+JP2B: fit ONLY on the MASTER
G (bus) ── 100R 1/2W ── local GND                              limits ground-loop current between sites
Optional (mandatory on production PCB): SM712 TVS from A and B to G
```

- **Termination**: 120 R at each end of the cable only. On middle units it
  must be **off**. The master is usually one end; the farthest slave is the
  other end.
- **Bias** (fail-safe idle) is fitted on the master only. With both
  terminations fitted, the idle differential is about +250 mV, which is
  above the receiver threshold of +200 mV.
- **G wire is required.** Every slave has its own adapter, so the grounds at
  each site float relative to each other. G holds them within the RS485
  common-mode range (–7 to +12 V).
- **If you use the blue MAX485 module instead of the bare IC**: it has its own
  120 R (R7) and pull-up resistors. Remove R7 on every middle unit, keep the
  RO divider, and **measure** DE/RE with the C3 unplugged: it must read below
  0.8 V. If a module pull-up fights our 10 k pull-down, remove that pull-up.
  The bare DIP-8 IC avoids all of this, which is why it is the recommendation.

Cable: CAT5e/CAT6. One twisted pair for **A/B**, one pair (both wires) for
**G**. Daisy chain only (no star). Keep stubs under 30 cm. Shield (if any)
goes to earth at the master only.

### 4.5a Zero-PCB testing with the TTL-RS485 breakout (U2 buffer removed)

The breakout ("TTL to RS485", header GND/RXD/TXD/VCC, terminal A+/B−/GND)
uses an 8-pin RS485 chip (U1) plus a 14-pin chip (U2) that switched the
direction automatically. **With U2 removed, the header RXD/TXD no longer
reach U1.** Wire straight to U1's legs and let our GPIO1 drive DE.

**Step 1: read the marking on U1 (8-pin chip):**

| Marking | Type | Use |
|---|---|---|
| MAX485, SP485, ADM485, 75176, "485" | 5 V part | **Case A** |
| MAX3485, SP3485, "3485", MAX3082 | 3.3 V part | **Case B** |
| MAX13487 / MAX13488 | auto-direction, pin 3 is SHDN, not DE | **stop and tell me** |

**Step 2: multimeter checks, power OFF (pin 1 = dot / notch corner):**
1. U1 pin 5 ↔ header GND = 0 Ω, and U1 pin 8 ↔ header VCC = 0 Ω. This
   confirms you have pin 1 in the right corner.
2. **U1 pin 4 (DI) ↔ GND.** If it reads 0 Ω, the board grounds DI on purpose
   (the classic auto-direction trick). **Lift pin 4 off its pad** before
   wiring it, otherwise GPIO21 is shorted to GND.
3. U1 pin 2 ↔ pin 3. They should read 0 Ω (tied). If not, bridge them with
   solder.
4. U1 pin 3 ↔ VCC. If you read a resistor below about 100 kΩ (a pull-up), remove
   it. It would fight our 10 k pull-down and could leave the driver ON at
   boot.
5. A+ ↔ B−. About 120 Ω means a termination resistor is fitted. That is fine
   for the 1-board + dongle test and the master + 1 slave test, but remove it
   on middle units later.

**Step 3: wiring.** Leave U4 (the DIP-8 socket) empty and push 0.5 mm solid
wires into its contacts. The board's divider, DE pull-down and bus terminals
stay in use:

| Breakout | Case A (5 V chip) | Case B (3.3 V chip) |
|---|---|---|
| U1 pin 1 RO | socket pin 1 (goes through the 2.2k/3.3k divider) | socket pin 1, **but fit a wire link in place of R30 and leave R31 out** (3.3 V must not be divided) |
| U1 pin 2+3 /RE+DE | socket pin 3 (GPIO1 + 10k pull-down) | same |
| U1 pin 4 DI | socket pin 4 (GPIO21) | same |
| header GND | socket pin 5 | same |
| header VCC | socket pin 8 (5 V) | **3V3** (e.g. UI 3V3 bus, hole (30,27)), **not** socket pin 8 |
| terminal A+ / B− / GND | socket pin 6 / pin 7 / bus G, or straight to the dongle | same |

The RXD/TXD LEDs on the breakout no longer light (they were driven by U2).
That is expected.

**Header rework (preferred, 2026-12-04):** reuse the breakout's own header so
it plugs in like a normal module.

| On the breakout, solder a thin wire from | to header pin | then to the C3 |
|---|---|---|
| U1 pin 1 (RO) | **RXD** | GPIO20. Case A: via 2.2k, with 3.3k from GPIO20 to GND. Case B: direct |
| U1 pin 4 (DI), lifted if it was grounded | **TXD** | GPIO21, direct |
| U1 pin 2 + pin 3 (/RE + DE, joined) | **RE** (new pin added to the header) | GPIO1, **plus 10k from RE to GND** |
| (existing) | GND | GND |
| (existing) | VCC | Case A: 5V. Case B: 3V3 |

Measured on our breakout (2026-12-04):
- U1 pin 4 (DI) reaches TXD through a small diode. **Bypass it**: solder a
  wire from pin 4 straight to TXD. A series diode passes only one logic
  level, and the other level then floats.
- U1 pin 1 (RO) has a pull-up (R3) to VCC and no other connection. Keep R3
  and wire pin 1 to RXD.
- U1 pins 2 and 3 are shorted and don't beep to GND. Still to do: in Ω mode,
  measure pin 3 to VCC and to GND (a resistor doesn't beep).

On the zero PCB, plug these header wires into the empty U4 socket: RXD → pin 1
(R30/R31 then do the divider), RE → pin 3 (R32 is the pull-down), TXD → pin 4,
GND → pin 5, VCC → pin 8 (Case A only).

**Update 2026-12-04: switching to the common MAX485 module (ordered).** This is the
blue 44×14 mm board with header RO/RE/DE/DI and VCC/B/A/GND plus a screw terminal.
It is the bare MAX485 (5 V) with no auto-direction circuit, so its header pins map
one-to-one onto the U4 socket:

| Module pin | U4 socket pin | Notes |
|---|---|---|
| RO | 1 | R30/R31 divider brings it down to 3.0 V for GPIO20 |
| RE | 2 | The socket already ties 2 and 3 together |
| DE | 3 | R32 10k pull-down → GPIO1 |
| DI | 4 | → GPIO21 |
| GND | 5 | |
| VCC | 8 | 5 V |
| A / B | screw terminal | To the PC USB-RS485 dongle |

Checks to do when it arrives (power off, meter on Ω):
- R1–R4 next to the header are usually 10k **pull-ups** on RO/RE/DE/DI. A 10k
  pull-up on RE/DE against our 10k R32 pull-down leaves DE at about 2.5 V at boot,
  so the driver may turn on. Measure DE to VCC; if it reads about 10k, **remove
  the RE and DE pull-ups** (R2/R3 on most boards). Keep the RO and DI pull-ups.
- R7 is usually 120 Ω termination across A/B. Keep it for the 1-slave test (end
  of line). On a mid-chain slave it must come off.
- R5/R6 are the A/B bias resistors. Keep them.

Final KiCad PCB (P5): add RS485 protection at J6. Use an SM712 (asymmetric
−7/+12 V TVS made for RS485, about 75 pF, fine at 250 kbit/s) plus a small PTC
or 10 Ω series resistor in each of A and B.

### 4.6 Ground layout on the zero PCB

Use one **star point** at the buck output GND. Run separate wires from it to:
(a) the amp, the heavy current path; (b) the C3 GND; (c) the mic GND, the
quietest. The RS485 G connects through 100 R to the star. Put the buck module
at one edge of the board and the mic network at the opposite edge.

---

## 5. Bill of materials (one slave = one master)

| Qty | Part | Note |
|---|---|---|
| 1 | ESP32-C3 SuperMini | |
| 1 | MAX98357A I2S amp breakout | |
| 1 | Speaker 4 ohm 3–5 W (ceiling/wall type for product) | |
| 1 | CCTV mic module (12 V, 3-wire) | |
| 1 | MAX485 DIP-8 + DIP-8 socket | Later: MAX3485 (3.3 V) / THVD1450 |
| 1 | Buck module MP1584EN or LM2596 (3 A) | Set to 5.10 V |
| 1 | 12 V 1.2 A (or 1.5 A) adapter, DC jack | |
| 1 | PTC 1 A (or fuse), **1N5822** (was SS34), **P6KE15A** (was SMBJ15A) | Input protection; through-hole parts for the zero PCB |
| 1 each | **1N5819** (was SS14), 1N4148 | 5 V feeds to the C3 and the WS2812 |
| 1 | WS2812B (single pixel or 8 mm through-hole) | Status |
| 1 | Red LED 5 mm | MIC LIVE |
| 1 | Push button (panel, NO) | PTT |
| 1 | 10 k trimmer | Mic level |
| – | R: 100R x2, 100R 1/2W, 120R, 330R, 470R, 560R x2, 1k, 2.2k, 3.3k, 4.7k, 10k x5, 27k, 47k | |
| – | C: 1000µF/10V, 470µF/25V, 220µF/25V, 100µF/10V, 47µF, 100nF X7R/film (≥16 V, mic C1), 4.7nF, 100nF x6 | |
| 2 | 3-pin screw terminal (BUS IN/OUT) | |
| 3 | 2-pin screw terminal (12 V, speaker, PTT); 1 x 3-pin (mic) | |
| 3 | 2-pin header + jumper (JP1 TERM, JP2A + JP2B BIAS) | |
| 1 | Zero PCB, at least 58 x 38 holes (15 x 10 cm); 2 x 8-pin + 1 x 7-pin female header; DIP-8 socket | |
| – | Optional: SM712 TVS | Production board |

---

## 6. RS485 protocol (v1 draft, final version is written in Phase 3)

**Link**: UART 250000 8N1, ESP-IDF `UART_MODE_RS485_HALF_DUPLEX`, DE on
GPIO1 (switched by the driver).

**Frame:**

```
| 0xA5 0x5A | LEN (2) | DST (1) | SRC (1) | TYPE (1) | SEQ (1) | PAYLOAD (0..240) | CRC16-CCITT (2) |
DST: 0x00 = master, 0x01..0xF7 = slave address, 0xFF = broadcast
Group/multi-room audio uses DST=0xFF + a 32-bit room mask in the AUDIO header (slaves not in the mask stay muted)
```

| TYPE | Name | Use |
|---|---|---|
| 0x01 | POLL | Master asks a slave: "anything to report?" |
| 0x02 | STATUS | Slave reply: PTT pressed, V-in, errors, firmware version |
| 0x10 | AUDIO_DOWN | Master sends an ADPCM frame (20 ms = 160 B) plus the room mask |
| 0x11 | AUDIO_UP | Granted slave sends its mic ADPCM frame to the master |
| 0x20 | CMD | Volume, mute, start/stop listen-in, grant talk, chime, reboot, set address |
| 0x21 | ACK | |
| 0x30 | DISCOVER / ASSIGN | Installer sets addresses (also possible over BLE) |

**Bus budget at 250 kbit/s** (10 bits per byte, so 25 kB/s):

- One audio frame (172 B) takes about 6.9 ms of every 20 ms, which is **35 %**.
- A poll plus its reply takes about 0.9 ms. The 13 ms left in each 20 ms
  window allows about 14 polls, so **31 slaves are each polled every ~45 ms**.
  PTT is felt within about 50 ms.
- Two-way at the same time (talk-back or listen-in while announcing) needs
  about 70 % of the bus. That works, but the full-duplex "conversation" mode
  in v2 uses 500 kbit/s.
- Jitter buffer in the slave is 60–80 ms. Mouth-to-speaker latency is about
  150 ms in total, which is fine for PA use.

**Audio on the slave**: an RS485 frame is ADPCM-decoded, put in the jitter
buffer, volume applied, then sent to I2S at 16 kHz (mono written to both L
and R). For the mic: ADC continuous at 16 kHz, DC removal, noise gate/AGC,
ADPCM encode, then sent as AUDIO_UP.

---

## 7. Phone app / test tool

- **Phase 2 (slave only, BLE)**: a **Web Bluetooth PWA** in Chrome on Android
  (same approach as your Smart Streamer PWA tool). The C3 runs a custom GATT
  service:
  - `CTRL` (write): volume, mute, chime, listen on/off
  - `AUDIO_IN` (write without response): phone mic → ADPCM frames
  - `AUDIO_OUT` (notify): slave mic → phone
  - `EVENT` (notify): PTT, status

  Needs 2M PHY, MTU 247. 64 kbit/s is well within what BLE can do. No app
  store build is needed for testing.
- **Phase 4 (master)**: the master joins school Wi-Fi (your existing Jenix
  provisioning flow). The Jenix One app gets an **Intercom** screen with
  these controls:
  - room list (online/offline)
  - TALK to one, a group or all rooms
  - LISTEN to a room
  - incoming PTT call alerts
  - music/prayer library and schedule (reuse the Smart School Bell
    scheduling logic)

---

## 8. Test setups

| Setup | Purpose |
|---|---|
| T1 Bench: 1 slave + phone over BLE | Audio quality, mic level, PTT, LEDs, volume, no pops |
| T2 Bench: master + 1 slave, 2 m cable | Protocol, PTT call, listen-in, broadcast |
| T3 Long cable: master + 1 slave over a **305 m CAT6 reel** | Signal margin at 250 k, ground offset with 2 different adapters |
| T4 Master + 3–5 slaves, mixed cable lengths | Group/broadcast, polling under load |
| T5 Soak: 72 h, scheduled music every 30 min | Stability, heat in the buck/amp, memory leaks |

---

## 9. Work plan and progress (tick as done)

### P0: Decisions and parts
- [x] P0.1 Confirm this plan (pins, MAX485 bare IC, 250 kbit/s, 16 kHz ADPCM)
- [ ] P0.2 Buy BOM x 3 sets (2 for building, 1 spare)
- [x] P0.3a Mic chosen: Jenix pencil CCTV pickup mic (preamp, RCA out). Measured 2.8 V DC offset at RCA
- [x] P0.3b AC at RCA, factory knob setting, shouting 10 mm from the mic: **3.8 V AC** (about 10 Vpp). That is 4–5x the ADC range, so the level must be reduced (section 4.3)
- [x] P0.3d Factory knob: normal speech at 30 cm = **0.3 V AC** (right level, VR1 at top). Motorbike 15 ft away = **1.2 V AC** (noise; handled by the 94 Hz hardware HPF, noise gate and limiter)
- [ ] P0.3c Measure the mic current at 12 V
- [ ] P0.4 Choose the firmware base: **ESP-IDF 5.x** (recommended: adc_continuous, RS485 UART mode, NimBLE) or Arduino-ESP32 3.x on PlatformIO

### P1: Slave hardware on zero PCB (bring up block by block)

Layout, wire list, bridges and per-block tests: `hardware/zero_pcb/zero_pcb_layout.html`.
It is generated by `gen_zero_pcb.py`, which also checks the netlist (0 shorts, 0 opens). To change
the layout, edit the script and run it again; don't edit the HTML.

- [ ] P1.1 Power: 12 V in, buck set to 5.10 V with no load, then check 5 V under a 1 A dummy load
- [ ] P1.2 C3 fitted: flashes over USB, 3V3 OK, onboard LED blinks
- [ ] P1.3 Amp: 1 kHz test tone from I2S, SD control works, no pop at power on/off
- [ ] P1.4 Mic: ADC reads about 1.2 V at idle; speaking gives a clean waveform (dump over USB and look at it in Audacity); VR1 set
- [ ] P1.5 PTT (in the MIC box, via J5) + MIC-LIVE LED + WS2812 work
- [ ] P1.6 RS485: loopback with a USB-RS485 dongle on the PC at 250 kbit/s, both directions, 10 k frames, 0 errors
- [ ] P1.7 Boot check: power-cycle 20 times. Always boots, no pop, no bus traffic at boot (check with the scope/dongle)

**P1 test firmware**: `firmware/slave_bringup/` (ESP-IDF 5.3, PlatformIO; builds clean). Flash it,
open the monitor and type `help`. Commands map to the tasks below:
- P1.3: `tone 1000 30`, `stop`
- P1.4: `mic` (level meter for VR1), `rec 3` with `tools/capture_wav.py` for Audacity, `loop 15`
- P1.5: PTT events print by themselves; `led on`, `pix 0 40 0`
- P1.6: `485 echo` / `485 send 10000` with `tools/rs485_test.py` on the PC

### P2: Slave firmware, standalone test over BLE
- [ ] P2.1 Audio pipeline: I2S out + ADPCM decoder + jitter buffer
- [ ] P2.2 Mic pipeline: ADC continuous 16 kHz, DC removal, AGC/gate, ADPCM encoder
- [ ] P2.3 BLE GATT service (CTRL / AUDIO_IN / AUDIO_OUT / EVENT)
- [ ] P2.4 Web Bluetooth PWA test tool: talk, listen, PTT event, volume
- [ ] P2.4a Remote PTT rules from P1 firmware kept: 30 ms debounce, stuck > 60 s ignored and reported, mic-box-missing status reported to the master/app
- [ ] P2.5 Settings in NVS: address, volume, mic gain, role (set over BLE + BOOT long press)
- [ ] P2.6 Pass T1

### P3: RS485 protocol, master + 1 slave
- [ ] P3.1 Freeze the frame format and protocol doc (`docs/RS485_PROTOCOL.md`)
- [ ] P3.2 Master role: poller, audio scheduler, grant logic
- [ ] P3.3 Slave role: address filter, room mask, PTT request, listen-in on grant
- [ ] P3.4 Pass T2, then T3

### P4: Master ↔ app
- [ ] P4.1 Master Wi-Fi provisioning (reuse the Jenix flow) + cloud/LAN link
- [ ] P4.2 App Intercom screen: rooms, talk, listen, call alerts
- [ ] P4.3 Music/prayer: upload to the master (LittleFS holds about 5 min of ADPCM) or stream from the app; scheduler
- [ ] P4.4 Pass T4

### P5: Reliability
- [ ] P5.1 Pass T5 (72 h soak)
- [ ] P5.2 Watchdog, bus error recovery, slave auto-rejoin, OTA update of slaves through the master

### P6: Productization
- [ ] P6.1 KiCad PCB (same flow as LiteBox): SM712, 1/8-UL transceiver, 12 V sense pin, PTC, pluggable terminals
- [ ] P6.2 Enclosure: wall box with speaker grille, mic hole away from the speaker, PTT button, LEDs
- [ ] P6.3 Installer manual (cabling, termination/bias jumpers, addressing) and user manual
- [ ] P6.4 Pilot install in 1 school (5–10 rooms)

---

## 10. Progress log

| Date | Phase | What was done | Result / next |
|---|---|---|---|
| 2026-12-04 | P0 | Plan, pin map, circuit and protocol draft written | Waiting for plan confirmation and parts |
| 2026-12-04 | P0 | Mic = Jenix pencil CCTV mic; RCA out has a 2.8 V DC offset. Section 4.3 updated: C1 blocks it, no circuit change | Measure the AC swing while speaking (P0.3b) |
| 2026-12-04 | P0 | Shouting at 10 mm gives 3.8 V AC (about 10 Vpp). Mic series resistor 2.2k → 4.7k, anti-alias cap 10nF → 4.7nF (same 7.2 kHz cut-off, better pin protection). Level target and setting procedure added to section 4.3 | P0.3d: measure at 30 cm and 2 m |
| 2026-12-04 | P0 | 30 cm speech = 0.3 V AC (good). Motorbike 15 ft away = 1.2 V AC. C1 1 µF → 100 nF (94 Hz high-pass cuts traffic rumble). Level target corrected to 0.25–0.3 V AC (speech peaks are 3–4x the meter reading). Noise gate and limiter added to firmware plan | Mic level done. Next: P0.1 confirm plan, P0.2 buy parts |
| 2026-12-04 | P0→P1 | Plan confirmed. Zero PCB layout made (58 x 38 holes, 51 parts, 31 wires, 75 bridges; net check passed). THT swaps: 1N5822, P6KE15A, 1N5819. BIAS jumper split into JP2A/JP2B | Buy parts, build P1.1 (power block) first |
| 2026-12-04 | P1 | MIC + PTT moved to a separate hand box on one 4-pin connector J5 (+12V, GND, AUDIO, PTT); J3 removed; layout regenerated (net check passed). RS485 breakout test wiring written (section 4.5a). P1 bring-up firmware written and compiled (ESP-IDF 5.3): tone, mic meter/rec/loop, PTT/LED/pixel, RS485 echo/send + PC tools | Read U1 marking on the breakout; build P1.1 |
| 2026-12-04 | P1 | Dropped the reworked breakout. Ordered the standard MAX485 module (RO/RE/DE/DI header), which plugs into the U4 socket pin-for-pin (section 4.5a). Final PCB will add SM712 + PTC on A/B | When the module arrives: check its RE/DE pull-ups, then P1.6 |

---

## 11. Open points and later upgrades

1. **Master MCU**: the C3 is fine for v1 (same board). If the master needs a
   large music library (SD card) or more simultaneous streams, move the
   master to **ESP32-S3** (more pins, PSRAM, SD). Slaves stay on the C3.
2. **Loudness**: MAX98357A gives about 3 W, which is fine for a classroom.
   Halls, factories and lobbies need a 10–20 W class-D stage (e.g. an I2S DAC
   + TPA3118 at 12 V) on the production PCB.
3. **More than 31 slaves**: use a 1/8-UL transceiver (up to 256 nodes) or
   add RS485 repeaters / a second bus port on the master.
4. **12 V supply monitoring**: no free ADC pin on the SuperMini. The
   production PCB uses the bare ESP32-C3 module, which frees pins.
5. **Privacy/legal**: listen-in always lights MIC-LIVE in the room. This
   cannot be turned off in firmware. It may also play a short chime at the
   start (configurable). Mention it in the user manual.
