# Ford Focus Mk3.5 (C1MCA) → Focus Mk4 (FF4 / CGEA 1.3) ADAS Retrofit Architecture & Bridge Design

> **Status of this page.** Written before the shim existed. The wiring (section 2) and both CAN overviews are still useful; the old plan for an external CAN bridge has been removed.
> Corrections:
> - `Cfg_49 = 0` below means "undefined" and sets `U2101-64`. See [configuration.md](../configuration.md).
> - The shim now sends the car's VIN on private `0x005` to `0x007`, so the radar must hold the car's own VIN. The table in 2.5 shows what a mismatch does.
> - The dynamic calibration drive is routine `0x204F`; `0x2062` uses a target. Read [camera_alignment_and_image.md](../camera_alignment_and_image.md) before starting either.
> - Check every pin against your own wiring diagram and with a meter before connecting power.

**Target:** Running **FF4 IPMA** (Forward Camera + ADAS Fusion Master) and **FF4 CCM** (77 GHz Front Radar) inside a **Ford Focus Mk3.5 (C1MCA / CGEA 1.2)** vehicle.  
**Evidence Sources:**
- `Wiring Diagrams FF4.pdf` (pp. 26, 34, 100, 112–120, 241, 242, 476, 573, 587) — visually verified schematics `[B]`
- `Wiring_FOCUS_2017.pdf` (pp. 88–89, 315–316, 472–473, 925) `[B]`
- Mk3.5 Firmware RE: IPMA (`F1FT-14F397-AG`, `IPMA_BIBLE.md`, `m32r_uds_did_dtc_can.md`), CCM (`F1FT-14D049-AC`, `MASTER_RE_INDEX.md`, `SLICE_4_RE.md`), ABS (`F1FC-14C036-AM`, `01_ADAS_ACC_CMBB_ACS.md`, `ABS_Mk4_vs_Mk35.md`), PSCM (`CV6T-14C217-AR` + `14C386-AB`, `PSCM_can_id_handling.md`, `PSCM_openpilot_lateral_interface.md`) `[B]`
- Mk3.5 Live Drive Logs & DBC: `FF35_C1MCA_ADAS_LIGHTING_EXTENDED.dbc`, `ADAS_ES_OKOS_VILAGITAS_DBC_PID_KATALOGUS.md`, `ELEMZES_2026-11-29_ACC_ACS.md`, `ELEMZES_2026-11-29_IPMA_savtarto.md` `[B]`
- FF4 / CGEA 1.3 Network & DBC: `KUGA3_GWM_ROUTING.md`, `MK4_HCM_LIN_CAN_uzenetek.md`, `ford_lincoln_base_pt.dbc` (opendbc CGEA 1.3) `[B]`

**Tags:** `[B]` = Binary / schematic / live-log proven · `[V]` = High-confidence / verified on sibling CGEA 1.3 build · `[H]` = Hypothesis / requires bench verification.

---

## 1. Executive Summary & Architectural Paradigm Shift

The fundamental difference between **Mk3.5 (C1MCA)** and **FF4 (CGEA 1.3)** is **where ADAS sensor fusion and decision-making live**:

| Dimension | Focus Mk3.5 (C1MCA / CGEA 1.2) | Focus Mk4 (FF4 / CGEA 1.3) |
|---|---|---|
| **System Topology** | **Decentralized / Siloed:** IPMA, CCM, and FDSM (lidar) are 3 independent ECUs sitting directly on **HS-CAN (500 kbps)**. They do **not** fuse data with each other. | **Centralized Fusion:** **FF4 IPMA** is the sole ADAS Master on **HS2-CAN (500 kbps)**. **FF4 CCM** is a slave radar connected **exclusively** to IPMA via a **point-to-point Private CAN bus** (`VMF04`/`VMF05`). |
| **ACC & AEB Ownership** | **CCM** (`0x764`) runs radar-only ACC (`0x040`, `0x1A8`, `0x250`) and CMbB/AEB (`-5.0 m/s²`, moving vehicles only). **FDSM** (`0x793`) runs lidar ACS (`0x269`, `<54 km/h`, `-10.0 m/s²`). | **IPMA** (`0x706`) fuses camera + CCM radar tracks and transmits **all** longitudinal & lateral commands on HS2-CAN: ACC/CMbB (`0x186`, `0x187`, `0x18A`), LKA (`0x3CA`), LCA (`0x3D3`), TSR (`0x3CD`), AHB/ADB (`0x3D4/3C1/3C2/3D5`), HMI (`0x3D8/3D9`). |
| **Gateway Architecture** | **BCM** is the dual-bus gateway (HS-CAN ↔ MS-CAN) + I-CAN (HS3). | Dedicated **GWM (`C2803`)** bridges **5 CAN buses**: HS1 (PT), HS2 (Chassis/ADAS), HS3 (Infotainment/IPC), HS4 (TCU), MS (Body). |
| **Retrofit Implication** | — | **Stock FF4 IPMA + FF4 CCM cannot be wired directly to Mk3.5 HS-CAN unmodified** (ID collisions + CGEA 1.3 protocol mismatch). Translation is required via either a **Dual-CAN ADAS Translation Bridge** (stock FF4 firmware) or the **RH850 in-firmware translation shim** (`IPMA_MK35_FIRMWARE_MOD`, VBF 3.0 CRC32 — no RSA on RH850 app/cal), keeping the **FF4 IPMA ↔ FF4 CCM Private CAN 100% stock & strictly isolated**. |

```mermaid
flowchart LR
    subgraph MK35["Focus Mk3.5 Vehicle (C1MCA HS-CAN, 500 kbps)"]
        PCM["PCM (0x7E0)<br/>Rx: 0x250<br/>Tx: 0x080, 0x130, 0x1A0, 0x200"]
        ABS["ABS MK100 (0x760)<br/>Rx: 0x1A8, 0x269<br/>Tx: 0x160, 0x180, 0x190, 0x1C0, 0x1E0, 0x252, 0x2D0"]
        PSCM["PSCM (0x730, LCA-patched)<br/>Rx: 0x0A5<br/>Tx: 0x0B0, 0x140"]
        BCM["BCM (0x726) → MS-CAN → IPC/HCM<br/>Rx: 0x0A5, 0x1B5, 0x298, 0x040<br/>Tx: 0x030, 0x0C8, 0x290, 0x310, 0x360"]
        SASM["SASM / RCM<br/>Tx: 0x010, 0x208"]
    end

    subgraph BRIDGE["Custom Dual-CAN ADAS Bridge (MCU)<br/>(or RH850 In-Firmware Shim)"]
        GW["C1MCA ↔ CGEA 1.3<br/>Signal & State Translator<br/>+ UDS Proxy (0x706/0x764)"]
    end

    subgraph FF4["Retrofitted FF4 ADAS Cluster"]
        IPMA["FF4 IPMA (C9224)<br/>Fusion Master<br/>HS2-CAN (Pins 9/10)<br/>Private CAN (Pins 3/11)<br/>Heater Pins 1/8: UNCONNECTED"]
        CCM["FF4 CCM (C1582)<br/>77 GHz Radar<br/>Private CAN ONLY (Pins 2/3)"]
    end

    MK35 <-->|"C1MCA HS-CAN (500 kbps)"| GW
    GW <-->|"Virtual FF4 HS2-CAN (500 kbps)<br/>120Ω terminated"| IPMA
    IPMA <-->|"Stock FF4 Private CAN<br/>VMF04/VMF05 (Point-to-Point)"| CCM
```

---

## 2. Wiring & Hardware Comparison (IPMA & CCM)

### 2.1 IPMA Connector Pinout Comparison

#### Mk3.5 IPMA — Connector `C9039` (10-pin, `Wiring_FOCUS_2017.pdf` pp. 88, 315, 925) `[B]`
- **Hardware:** Continental `CSF2F0` (`F1FT-19H406-xx`, Renesas M32192 + TI DM6437 DSP + Aptina MT9V024 mono CMOS).
- **Camera Heater:** **External/separate** — `C1531A`/`C1531B` element driven by BJB Front Window Defrost Relay (F23/F24 5A) controlled by BCM `C2280A-30` (`CRD22`). IPMA has no heater pins.

| Pin | Circuit | Wire Color | Gauge | Function | Source / Destination | Power Rail |
|---:|---|---|---|---|---|---|
| **1** | `CMF23` | WH-BU | 22 | `VBAT` | BCM `C2280F-17` (Fuse **F85, 7.5A**) via `C211-2`, `C291-7` | **KL30 (Hot at all times)** |
| 2 | — | — | — | Not Used | — | — |
| **3** | `VDB08` | WH-BU | 22 | `HS CAN +` | `C291-8` → `S207` → Mk3.5 HS-CAN backbone | 500 kbps |
| **4** | `VDB09` | WH | 22 | `HS CAN -` | `C265-6` → `S206` → Mk3.5 HS-CAN backbone | 500 kbps |
| **5** | `GD123` | BK | 22 | `GND` | `S900` → `GD138` (BK-WH) → Ground `G202` | GND |
| 6–10 | — | — | — | Not Used | — | — |

#### FF4 IPMA — Connector `C9224` (12-pin, `Wiring Diagrams FF4.pdf` pp. 34, 100, 115, 241, 476) `[B]`
- **Hardware:** FF4 CGEA 1.3 IPMA (Mobileye EyeQ-based camera + fusion ECU, in headliner front center).
- **Camera Heater (OEM FF4 only):** On an OEM Focus Mk4, IPMA drives the single small `C9048` camera-window heater via Pins 8 (`HTR +`) and 1 (`HTR -`). **On a Focus Mk3.5 retrofit, leave `C9224` Pins 1 & 8 UNCONNECTED — NEVER connect Mk3.5 `C1531A/B` (2×5 A dual-zone) to IPMA!** See §2.3 & §2.4.
- **No Ethernet / No LIN** on `C9224` in Focus Mk4.

| Pin | Circuit | Wire Color | Function | Source / Destination (FF4 OEM) | Power Rail / Bus |
|---:|---|---|---|---|---|
| **1** | `RRB08` | BN-VT *(late: BU-WH)* | `HTR -` | Windshield Camera Defrost Heater `C9048` Pin 2 | IPMA-switched heater return |
| 2 | — | — | Not Used | — | — |
| **3** | `VMF04` | BN-BU *(late: BK)* | **`PRIVATE CAN +`** | `C900-3` → `C3241-10` → `C263-15` → `C1026-18` *(late `C1028-11`)* → **FF4 CCM `C1582` Pin 3** | Dedicated Private Radar CAN |
| **4** | `CBP09` | VT-GY | `VPWR` | `C900-7` *(late `6`)* → `C3241-16` *(late `11`)* → `S230` → BCM `C2280D-68` (Fuse **F9, 5A**) | **KL30 (Hot at all times)** |
| **5** | `GD216` | BK-VT | `GND` | `C900-10` → `S900` → `C3241-20` → `S228` → Ground `G207` | GND |
| 6–7 | — | — | Not Used | — | — |
| **8** | `CRB08` | BU-GY | `HTR +` | Windshield Camera Defrost Heater `C9048` Pin 1 | IPMA-switched heater supply |
| **9** | `VDB26` | GY-BU | **`HS2 CAN -`** | `C900-12` → `C315-15` → `S312` *(late `S364`)* → FF4 HS2-CAN | 500 kbps (→ **Bridge Side A**) |
| **10** | `VDB25` | GN-OG | **`HS2 CAN +`** | `C900-11` → `C315-14` → `S311` *(late `S363`)* → FF4 HS2-CAN | 500 kbps (→ **Bridge Side A**) |
| **11** | `VMF05` | GY-BU *(late: BK-GY/BK)* | **`PRIVATE CAN -`** | `C900-4` → `C3241-9` → `C263-14` → `C1026-17` *(late `C1028-10`)* → **FF4 CCM `C1582` Pin 2** | Dedicated Private Radar CAN |
| 12 | — | — | Not Used | — | — |

---

### 2.2 CCM (Radar) Connector Pinout Comparison

#### Mk3.5 CCM — Delphi ESR 2.5 (`F1FT-9G768-xx`, EU C346mca) `[B firmware / H connector]`
- Note: US `Wiring_FOCUS_2017.pdf` omits EU ACC; hardware verified from `MASTER_RE_INDEX.md` (Renesas V850ES + TI DRA416 DSP, 2× AFCAN).
- **Connections:** 8-pin Delphi WeatherPack/MetriPack-style connector behind front grille:
  - **KL15 Switched 12V (`VPWR`)** (BJB fused, Hot in Start/Run)
  - **Ground (`GND`)**
  - **Mk3.5 HS-CAN + / HS-CAN -** (`VDB04` / `VDB05`, 500 kbps, `AFCAN0` — directly on vehicle HS-CAN!)
  - **Delphi Private/Diag CAN1 + / -** (`AFCAN1`, `0x7E1/0x7E3/0x7E9` CCP — unconnected in vehicle harness).

#### FF4 CCM — Connector `C1582` (4-pin, `Wiring Diagrams FF4.pdf` pp. 26, 115, 241, 476) `[B]`
- **Hardware:** FF4 Front Radar (`JX7T-14D049-AD` / `H1BT-14D051-AB` SBL), mounted front of engine compartment.
- **CRITICAL:** Only **4 wires total** — **NO HS1-CAN and NO HS2-CAN!**

| Pin | Circuit | Wire Color | Function | Source / Destination (FF4 OEM) | Power Rail / Bus |
|---:|---|---|---|---|---|
| **1** | `CBB25` | WH-OG *(late: BK)* | `VPWR` | `C1026-15` *(late `C1028-12`)* → `S126` → BJB `C1035A-34` (Fuse **F33, 10A**) | **KL15 (Hot in Start or Run)** |
| **2** | `VMF05` | BK-GY *(late: BK)* | **`PRIVATE CAN -`** | `C1026-17` *(late `C1028-10`)* → `C263-14` → `C3241-9` → `C900-4` → **FF4 IPMA `C9224` Pin 11** | Dedicated Private Radar CAN |
| **3** | `VMF04` | BN-BU *(late: BK)* | **`PRIVATE CAN +`** | `C1026-18` *(late `C1028-11`)* → `C263-15` → `C3241-10` → `C900-3` → **FF4 IPMA `C9224` Pin 3** | Dedicated Private Radar CAN |
| **4** | `GD123` | BK-GY *(late: BK)* | `GND` | `C1026-19` *(late `C1028-13`)* → `S138` → Ground `G108` | GND |

---

### 2.3 Verified Pin-to-Pin Adapter Table (`C9039` Mk3.5 ↔ `C9224` FF4 IPMA ↔ `C1582` FF4 CCM) `[B]`

> [!CAUTION]
> **DESTRUCTIVE 1:1 RE-PINNING HAZARD — NEVER MAP `C9039` → `C9224` PIN-FOR-PIN BY NUMBER!**
> - `C9039` Pin 1 (**KL30 VBAT**) → `C9224` Pin 1 (**`HTR -` Heater Return**) **shorts constant 12 V KL30 directly into the IPMA internal heater driver return!**
> - `C9039` Pin 3 (**Mk3.5 HS-CAN +**) → `C9224` Pin 3 (**`PRIVATE CAN +`**) bridges vehicle HS-CAN onto Private Radar CAN (causing immediate bus/ID collisions including `0x010` SASM and `0x140` PSCM)!
> - `C9039` Pin 4 (**Mk3.5 HS-CAN -**) → `C9224` Pin 4 (**KL30 `VPWR`**) **shorts vehicle HS-CAN- directly to constant 12 V KL30!**

| Signal / Net | Mk3.5 Harness Source | FF4 IPMA `C9224` | FF4 CCM `C1582` | Wire Spec & Mandatory Notes |
|---|---|---|---|---|
| **IPMA KL30 +12 V** | `C9039` **Pin 1** (`CMF23`, WH-BU, 22 AWG, F85 7.5 A) | **Pin 4** (`CBP09`, `VPWR`) | — | KL30 hot-at-all-times. OEM FF4 fuse is 5 A (F9); a **5 A inline fuse** in the adapter harness is recommended. |
| **IPMA Ground** | `C9039` **Pin 5** (`GD123`, BK, 22 AWG, `G202`) | **Pin 5** (`GD216`, `GND`) | — | Direct pin-5 to pin-5 ground. |
| **Vehicle / Host CAN +** | `C9039` **Pin 3** (`VDB08`, WH-BU, 22 AWG, HS-CAN+) | **Pin 10** (`VDB25`, `HS2 CAN +`) | — | **External Bridge topology:** `C9039-3 ↔ Bridge Side B+`, `Bridge Side A+ ↔ C9224-10`. **In-firmware shim topology:** direct `C9039-3 → C9224-10` (check unpowered termination first). |
| **Vehicle / Host CAN -** | `C9039` **Pin 4** (`VDB09`, WH, 22 AWG, HS-CAN-) | **Pin 9** (`VDB26`, `HS2 CAN -`) | — | **External Bridge topology:** `C9039-4 ↔ Bridge Side B-`, `Bridge Side A- ↔ C9224-9`. **In-firmware shim topology:** direct `C9039-4 → C9224-9`. |
| **Private Radar CAN +** | *(NEW isolated twisted pair — NOT connected to `C9039`!)* | **Pin 3** (`VMF04`) | **Pin 3** (`VMF04`) | Point-to-point twisted pair (0.35–0.5 mm²) from roof to front grille. Continuity-test for **∞ Ω isolation** from HS-CAN! |
| **Private Radar CAN -** | *(NEW isolated twisted pair — NOT connected to `C9039`!)* | **Pin 11** (`VMF05`) | **Pin 2** (`VMF05`) | Point-to-point twisted pair (0.35–0.5 mm²). Note pin order on `C1582`: **Pin 3 = CAN+, Pin 2 = CAN-**. |
| **CCM KL15 +12 V** | Mk3.5 CCM 8-pin harness KL15 (BJB fused 10 A, Run/Start) | — | **Pin 1** (`CBB25`, `VPWR`) | Switched KL15 (matches OEM FF4 F33 10 A). Leave legacy Mk3.5 CCM HS-CAN wires (`VDB04`/`VDB05`) taped/open! |
| **CCM Ground** | Mk3.5 CCM 8-pin harness GND | — | **Pin 4** (`GD123`, `GND`) | Chassis ground (`G108` equivalent). |
| **IPMA Heater (`HTR-`/`HTR+`)** | **DO NOT CONNECT `C1531A/B`!** | **Pin 1** (`RRB08`) & **Pin 8** (`CRB08`) | — | **LEAVE OPEN / INSULATED.** Keep Mk3.5 `C1531A/B` on factory BCM defrost relay. Requires `DE00 Cfg_49 = 0` + `JX7T-14F398-AL_MK35_GEOM_NOHEATER.VBF`. |
| **Unused Pins** | `C9039` Pins 2, 6–10 | `C9224` Pins 2, 6, 7, 12 | — | Leave open / capped. |

---

### 2.4 Physical & Electrical Incompatibilities (Retrofit Checklist)

1. **Connector Swap (IPMA & CCM):** `C9039` (10-pin) vs `C9224` (12-pin) for IPMA; 8-pin Delphi vs 4-pin `C1582` for CCM. Build an explicit adapter harness strictly following the verified net list in **§2.3** (never 1:1 pin-number re-pinning).
2. **New Dedicated Twisted Pair Required (Cabin Roof → Front Grille):** Mk3.5 has **no** wire pair running from the windshield IPMA to the front grille CCM. You **must** run a new twisted pair (`VMF04`/`VMF05`, 0.35–0.5 mm², strictly isolated from HS-CAN) from `C9224` Pins 3/11 to `C1582` Pins 3/2.
3. **CAN Termination:**
   - The **Private CAN** (`VMF04`/`VMF05`) is internally terminated at both ends (120 Ω inside FF4 IPMA and 120 Ω inside FF4 CCM → 60 Ω total) `[H — verify with multimeter on bench]`.
   - **External Dual-CAN Bridge topology:** The **Virtual FF4 HS2-CAN** (`C9224` Pins 9/10 ↔ Bridge Side A) has only two nodes (IPMA + Bridge). Because FF4 IPMA is a stub node on OEM HS2-CAN (not an end-of-bus terminator; GWM and PSCM/ABS terminate OEM HS2-CAN), the **Bridge Side A MUST provide a 120 Ω termination resistor** (or 60 Ω if IPMA is high-Z; verify resistance across `C9224` pins 9–10 unpowered).
   - **Direct / In-firmware shim topology:** Measure unpowered resistance across `C9224` Pins 9–10 before connecting to Mk3.5 HS-CAN — if internally 120 Ω terminated, paralleling onto the 60 Ω vehicle bus drops bus impedance to ~40 Ω.
4. **Power Supply Polarity & Fusing:**
   - **FF4 IPMA (`C9224` Pin 4):** **KL30 (Hot at all times)**, OEM 5 A fused (F9) — fed from Mk3.5 IPMA `C9039` Pin 1 (`CMF23`, 22 AWG, F85 7.5 A, KL30; add a 5 A inline fuse in the adapter). Because FF4 IPMA is KL30, it sleeps/wakes via **HS2-CAN Network Management / PowerMode (`0x3B3` `b0[7:4]`: `0x40`=Run, `0x20`=Acc, `0x10`=Off)** — the Bridge/shim **must** send valid Off status and go quiet when Mk3.5 ignition is OFF so FF4 IPMA enters deep sleep (otherwise parasitic battery drain!).
   - **FF4 CCM (`C1582` Pin 1):** **KL15 (Hot in Start or Run)**, 10 A fused — compatible with Mk3.5 CCM KL15 feed.
5. **Windshield Heater — NO HEATER WIRED TO FF4 IPMA (CRITICAL `[B]`):**
   - **NEVER wire Mk3.5 `C1531A`/`C1531B` to FF4 IPMA `C9224` Pins 8/1!** Mk3.5 `C1531A/B` is a **dual-zone 2×5 A (~10 A total, F23 + F24)** heater driven via the BJB Front Window Defrost Relay (`BCM C2280A-30`), whereas FF4 IPMA `C9224` Pins 8/1 (`CRB08`/`RRB08`) are an **un-fused internal KL30 driver** designed only for the single small FF4 `C9048` camera-window element. Connecting `C1531A/B` to `C9224-8/1` creates a **~2× current overload**, risking burning the IPMA's internal KL30 driver (causing permanent battery drain or fire hazard).
   - **Mandatory Mk3.5 configuration (NO heater wired to IPMA):**
     1. Leave **`C9224` Pins 1 (`HTR-`) and 8 (`HTR+`) completely open / insulated**.
     2. Keep Mk3.5's factory `C1531A/B` connected to the stock BCM Front Window Defrost Relay (preserves windshield camera defrosting and helps prevent unmasked `C1001-97` lens obstruction inhibits).
     3. Set IPMA As-Built **`DE00 Cfg_49 = 0`** (disables heater IOC/RID equipment flag; also note `DE00` byte 1 `VehicleType = 0x07` for Focus).
     4. Flash **`JX7T-14F398-AL_MK35_GEOM_NOHEATER.VBF`**, which suppresses heater open/short DTCs (`B120C-11`, `B120C-13`, `B13A6-14`) cleanly in `SWP1` `M5`.
6. **Windshield Mounting Bracket & Optical Geometry:** FF4 IPMA camera housing and windshield frit/bracket differ from Mk3.5 `CSF2F0`. Requires a custom/FF4 bracket + Mk3.5 geometry calibration (`JX7T-14F398-AL_MK35_GEOM_NOHEATER.VBF` row `VT=7`, active ONLY when `DE00` byte 1 = `0x07`) + dynamic calibration drive (`RID 0x2062` via UDS `0x706`).

---

### 2.5 Verified FF4 CCM VIN Rule (`0x005`/`0x006`/`0x007`) & Legacy Mk3.5 Module Conflict Rules `[B]`

#### A. FF4 CCM VIN Synchronization Rule (`U3002-62` / `U2300-55` / `U2100-00`)
- **How IPMA sources Private CAN Ch1 VIN (`FUN_0004e74c`, `ipma_all.c:21409-21424`):** FF4 IPMA has **no `0xF190` VIN DID** and does **not** copy VIN from Ch0 CAN (`0x40A` is central-config mux data, not VIN). Instead, IPMA reads 128-byte **KAM record 1 bytes `[29..45]`** and transmits those exact 17 bytes verbatim on Private CAN Ch1:
  - `0x005` = KAM rec 1 `[29..36]` (8 bytes)
  - `0x006` = KAM rec 1 `[37..44]` (8 bytes)
  - `0x007` = KAM rec 1 `[45]` (1 byte)
- **Mandatory CCM `DE00` Rule:** CCM `DE00[1..17]` (with `CfgByte != 0`, valid `1..0x2F`) **MUST match the exact 17 bytes stored in IPMA KAM record 1 `[29..45]` (transmitted on `0x005`/`0x006`/`0x007`) byte-for-byte.**
- **WARNING — Do NOT blindly write the Mk3.5 vehicle VIN into CCM `DE00[1..17]`!** If IPMA KAM `[29..45]` holds a donor FF4 VIN (non-zero) and CCM `DE00[1..17]` holds the Mk3.5 VIN (non-zero and unequal), CCM immediately sets **`U3002-62` (VIN mismatch)**, reports it on Ch1 `0x101` bit 4, and triggers **IPMA master radar inhibit** (`DAT_febd2db5 |= 0x02`), disabling radar/ACC/FCW/AEB!

| Private CAN Ch1 `0x005/0x006/0x007` vs CCM `DE00[1..17]` (`FUN_0100DB9C`) | `U2300-55` | `U2100-00` | `U3002-62` | `C1001-08` | IPMA Radar Inhibit |
|---|---|---|---|---|---|
| Ch1 `0x005/0x006/0x007` absent or all-zero | **FAIL** | Depends on `DE00` | PASS | **FAIL** (on `0x005/6` timeout) | **INHIBITED** (`2DB4 |= 0x08`) |
| Live `0x005/6/7` non-zero; CCM `DE00` unprogrammed or `CfgByte == 0` | PASS | **FAIL** | PASS | PASS | Unconfigured (`U2100-00`) |
| Live `0x005/6/7` non-zero; CCM `DE00[1..17]` = **Mk3.5 VIN (mismatch!)** | PASS | PASS | **FAIL** | PASS | **INHIBITED** (`2DB5 |= 0x02`) |
| Live `0x005/6/7` non-zero; CCM `DE00[1..17]` = **exact same 17 bytes** (`CfgByte != 0`) | **PASS** | **PASS** | **PASS** | **PASS** | **CLEAR (OK)** |

- **Required Commissioning Procedure:** On the bench, sniff Private CAN Ch1 `0x005`/`0x006`/`0x007` first to capture the exact 17 bytes IPMA is transmitting, then write those **exact 17 bytes** into CCM `DE00[1..17]` (with `CfgByte = 1`). *(Bench-verify whether UDS `0x764 → Ch1 → 0x76C` routes through IPMA; if not, connect directly to Private CAN Ch1 for CCM `DE00` programming and road alignment `RID 0x202F`.)*

#### B. Legacy Mk3.5 Module Conflict Rules (Physical Disconnection Mandatory)
1. **Disconnect Legacy Mk3.5 IPMA (`C9039`):** **MANDATORY** before enabling any FF4 IPMA/Bridge TX onto Mk3.5 HS-CAN. `0x0A5` (LKA/LCA), `0x1B5` (TSR/IPC), and `0x298` (AHB/DAS) are single-source IDs; leaving the stock Mk3.5 IPMA plugged in causes CAN arbitration/checksum/rolling-counter faults in PSCM and BCM.
2. **Disconnect Legacy Mk3.5 CCM (Front Grille 8-Pin Delphi):** **MANDATORY** when pairing an FF4 CCM and enabling ACC/AEB TX (`0x040`, `0x1A8`, `0x250`), AND mandatory on any vehicle running Mk3.5 CCM V4/V5 firmware before transmitting diagnostic ID `0x29F` (which collides with 10 Hz `CCM_RadarOncoming29F` on HS-CAN). Leave the old Mk3.5 CCM HS-CAN pair (`VDB04`/`VDB05`) open/insulated when reusing the grille KL15/GND feed for `C1582`.
3. **Disconnect Legacy Mk3.5 FDSM (`0x793`):** Mandatory if driving low-speed AEB/ACS via `0x269`.
4. **Private CAN (`VMF04`/`VMF05`) Isolation:** Eight Private CAN IDs (`0x010`, `0x120`, `0x130`, `0x138`, `0x140`, `0x150`, `0x170`, `0x200`) collide with live Mk3.5 HS-CAN frames (notably 86 Hz `0x010 SASM_SteeringAbs` and `0x140 PSCM_Status`). Never bridge or short `VMF04`/`VMF05` to vehicle HS-CAN.

---

## 3. Mk3.5 ADAS CAN Protocol Baseline (C1MCA, HS-CAN 500 kbps)

All data below is `[B]` verified from Mk3.5 firmware disassembly (`F1FT-14F397-AG`, `F1FT-14D049-AC`, `F1FC-14C036-AM`, `CV6T-14C217-AR`) and live vehicle logs.

### 3.1 Mk3.5 IPMA (`0x706` / `0x70E`) TX Messages

| CAN ID | Rate | Receivers | Purpose & Exact Bit/Signal Layout (Motorola `@0+`) |
|---|---:|---|---|
| **`0x0A5`** (`IPMA_h_FrP01`) | 10–20 ms (50–100 Hz) | **PSCM**, **BCM** (→ MS `0x2A7` IPC) | **LKA / LCA Steering & LDW Command:**<br>• `B0`: `0x00`<br>• `B1[1:0]` (`9\|2`): `LdwActvIntns_D_Req` (0–3)<br>• `B1[2]` (`10\|1`): `LaRefAng_No_Req_UB` (**must be 1**)<br>• `B1[3]` (`11\|1`): `LaCurvature_No_Calc_UB` (**must be 1**)<br>• `B1[6:4]` (`14\|3`): `LdwActvStats_D_Req` (0=idle, 2=L, 4=R, 7=suppr)<br>• `B2` (`23\|8`): **`LaStePar_No_Cs`** = `~(LaRampType + (LaRefAng>>8) + (LaRefAng&0xFF) + (LaCurv>>8) + (LaCurv&0xFF) + RollCnt) & 0xFF`<br>• `B3[7]` (`31\|1`): `LaRampType_B_Req` (0=Smooth, 1=Quick)<br>• `B3[6:4]` (`30\|3`): `LkaActvStats_D_Req` (0=idle, 2=LKA_L, 4=LKA_R, **6=LCA**, 7=suppr)<br>• `B3[3:0]:B4` (`27\|12`): **`LaRefAng_No_Req`** (`0.05 mrad/LSB`, offset `-102.4`, `0x800`=0, + = left)<br>• `B5` (`47\|8`): **`LaActvStats_No_Cs`** = `~((LkaActvStats<<5) + (RollCnt<<4) + (LdwActvStats<<2) + LdwActvIntns + 12) & 0xFF`<br>• `B6[7:4]` (`55\|4`): **`LaActvReq_No_RollCnt`** (0..15, +1/frame)<br>• `B6[3:0]:B7` (`51\|12`): **`LaCurvature_No_Calc`** (`5e-6 1/m/LSB`, offset `-0.01024`, `0x800`=0, + = left) |
| **`0x1B5`** (`IpmaDisplayTsr`) | 20–40 ms | **BCM** (→ MS `0x2A7` IPC) | **TSR & LKA/LDW IPC Display:**<br>• `B0[1:0]`, `B1[6:5]`: Lane display states A/B (0/1/2; 3 hides graphic)<br>• `B4[3:2]`: `TsrNoOvertakingState` (0=new 5s, 1=active, 2=fading)<br>• `B5[2:0]`: `TsrNoOvertaking` (0=none, 1=outline, 2=filled, 3=cancel)<br>• `B5[6:5]`: `TsrSign1State` (0=new 5s, 1=active, 2=fading/empty)<br>• `B6` (`55\|8`): `TsrSign1Kph` (1 km/h/LSB; `0xFB`=cancel all, `0xFF`=none)<br>• `B7` (`63\|8`): `TsrSign2Kph` (1 km/h/LSB; `0xFC`=none) |
| **`0x298`** (`IpmaState298`) | 20–40 ms | **BCM** (→ `0x290` / `0x360` / MS `0x270`), **HCM** | **AHB (Auto High Beam) & DAS (Driver Alert):**<br>• `B0[1:0]:B1` (`1\|10`): Vertical angle `q` (`(q-512)*0.01°`, HCM reads)<br>• `B2[5:0]` (`21\|6`): Ambient `lux6` (`lux ≈ lux6<<10`)<br>• `B4[4:3]` (`36\|2`): **AHB Request** (`0`=night dark, `1`=high-beam req, `3`=daylight)<br>• `B5[7:6]`: `DasWarn` (0=none, 1=yellow, 2=red); `B5[5:3]`: `DasAlrtLvl` (0–5); `B5[2:1]`: `DasStats`; `B5[0]`: `DasOn`<br>• `B6[3:0]`: Target class (`2`=preceding, `6`=oncoming, `8`=day/empty, `9`=dark clear)<br>• `B7`: Target distance (`2.5 m/LSB`, `0xF0`=no target) |

### 3.2 Mk3.5 CCM (`0x764` / `0x76C`) & FDSM (`0x793`) TX Messages

| CAN ID | Rate | Receivers | Purpose & Exact Bit/Signal Layout (Motorola `@0+`) |
|---|---:|---|---|
| **`0x040`** (`CCM_AccDisplay`) | 10–20 ms | **BCM** (→ MS `0x070` IPC) | **ACC / FCW / CMbB HMI Status:**<br>• `B3[3:0]`: Distance index (0–15) · `B3[5:4]`: Alert state<br>• `B4[4:2]`: `AccTGap_D_Dsply` (time-gap bars) + `B4[5]` `_UB`<br>• `B4[7]`: **`AccTargetPresent`** (1=lead vehicle locked → MS `0x070 b7.5`)<br>• `B7[2]`: `AccPedalOverride` (1=driver gas override → MS `0x070 b3.5`) |
| **`0x1A8`** (`CCM_AccBrakeDist`) | 20–40 ms | **ABS (MK100)**, **BCM** (→ MS `0x070`) | **ACC & CMbB Brake Deceleration Request:**<br>• `B0[3:0]`: Distance indication / alive (`1`=active, `2`=none, `3..14`=dist)<br>• `B1[0]`/`B1[1]`: `AccBrk_B_Rq` + `_UB` · `B1[4]`/`B1[5]`: CMbB precharge + `_UB`<br>• `B2` (`23\|8`): **`CmbbBrkDecel_No_Cs`** = `~((raw13>>8) + (raw13&0xFF) + B3.2) & 0xFF`<br>• `B3[2]`: `CmbbBrkDecelRqFlag` (included in CS) · `B3[6]`: ACC prefill/stop flag<br>• `B4[4:0]:B5` (`36\|13`): **`CmbbBrkDecel_A_Rq`** (`0.0039 m/s²/LSB`, offset `-20`, ABS cap `-5.0 m/s²`)<br>• `B4[7]`: `AccBrkDecel_B_Rq`<br>• `B6[4:0]:B7` (`52\|13`): **`AccBrkTot_A_Rq`** (`0.0039 m/s²/LSB`, offset `-20`, ABS cap `-3.5 m/s²`) |
| **`0x250`** (`CCM_AccPropulsion`) | 25–40 ms | **PCM** | **ACC Propulsion & Target Speed:**<br>• `B0[1:0]:B1` (`1\|10`): `AccPrpl_A_Pred` (`0.01 m/s²/LSB`, offset `-5.0`)<br>• `B2[1:0]:B3` (`17\|10`): **`AccPrpl_A_Rq`** (`0.01 m/s²/LSB`, offset `-5.0`, 0=inactive)<br>• `B4[0]:B5` (`32\|9`): **`AccVeh_V_Trg`** (`0.5 km/h/LSB`)<br>• `B6[3]`: ACC propulsion active · `B6` `_UB` mask `0x37`<br>• `B7`: Task-alive heartbeat (`0x55/0xAA` or `0x00/0xFF` alternating) |
| **`0x269`** (`CVM_ActiveCityStop`, FDSM) | 30 ms | **ABS (MK100)**, **PCM**, **BCM** (→ MS `0x265`) | **Low-Speed AEB / ACS (`<54 km/h`, ABS cap `-10.0 m/s²`):**<br>• `B2[1]`: Torque reduction req (→ PCM `0x120 b6.5`)<br>• `B3[6]`: `CvmBrkReq` (1=active) · `B4`: Alive (`0x55`/`0xAA`)<br>• `B5[1]`: Intervention active · `B5[6]`: 5s warning popup (→ MS `0x265`)<br>• `B6`: `CvmDemand` (`0xFF`=0, `0.05 m/s²/bit` inverted: `12.75 - raw*0.05`)<br>• `B7`: `CvmDemandChk` = `(0xFF - B6 - B3.6) & 0xFF` |

### 3.3 Mk3.5 Vehicle Signals on HS-CAN (Inputs Required by ADAS)

| Signal Group | Mk3.5 HS-CAN ID | Sender | Key Fields, Scaling & Protection |
|---|---|---|---|
| **Steering Wheel Angle** | `0x010` (10 ms) & `0x0B0` (20 ms) | SASM / PSCM | `0x010`: 15-bit angle (`B4[6:0]:B5`), 15-bit rate (`B6[6:0]:B7`), 4-bit cnt (`B0[3:0]`), 8-bit CS (`B1`). `0x0B0`: EPS angle (`B4:B5`), status. |
| **PSCM LKA Feedback & Driver Torque** | `0x140` (20 ms) | PSCM | `B2[1:0]:B3` (10-bit `TorsionBarTorque`, 0.02 Nm, sign `B2.5`), `B5[3:0]` `RollCnt`, `B6` `CS = ~((RollCnt<<4)+(B7&0x3C))&0xFF`, `B7[3:2]` `LaActAvail`, `B7[4]` `LaActDeny`, `B7[5]` `LaHandsOff`. |
| **Vehicle Speed & Wheel Speeds** | `0x160`, `0x190`, `0x1E0` (20 ms) | ABS | `0x160 B2:B3` & `0x1E0 B4:B5`: Vehicle speed (16-bit, `0.01 km/h/LSB`). `0x190`: 4× 15-bit wheel speeds FL/FR/RL/RR. `0x1E0 B0..B3`: 4× 8-bit wheel pulse counters. |
| **Yaw Rate & Lat/Long Accel** | `0x160`, `0x180`, `0x208` (20 ms) | ABS / RCM | `0x160 B0[1:0]:B1` (10-bit long accel), `0x180 B2[1:0]:B3` (10-bit lat accel), `0x180 B4[3:0]:B5` (12-bit yaw rate), `0x208 B0:B1` (16-bit yaw/angle). |
| **Brake Pressure & ABS/ESC Status** | `0x1C0`, `0x252`, `0x2D0` (20–40 ms) | ABS | `0x1C0 B6[4:0]:B7` (master cyl pressure), `0x252 B1[3:0]:B2` (brake pressure req), `0x2D0 B5.0/B6.4` (ESC/ABS ACC-inhibit flags), `0x2D0 B6.2` (`StopLampBrkRq`). |
| **Accel Pedal, Engine, ACC State & Set Speed** | `0x080`, `0x130`, `0x1A0`, `0x200` (20–25 ms) | PCM | `0x080 B0[1:0]:B1` (10-bit accel pedal), `0x1A0 B1[2:0]` (`ACC_State`: 0=off, 1=init, 3=standby, 5=active), `0x200 B6[0]:B7` (9-bit `CC_SetSpeed`, 0.5 km/h), `0x200 B6.1` (`CC_Engaged`). |
| **Gear / PRNDL / Reverse** | `0x0C8`, `0x0D0`, `0x218` | BCM / TCM / PCM | `0x0C8 B5[7:3]` (PRNDL: 0=P, 4=R, 6..9=D, 10=N), `0x0D0 B2[7:4]` (gear selector, 1=R). |
| **Cruise / LKA Switches, Ignition, Wipers, Turn Signals, Lighting** | `0x030`, `0x0C8`, `0x270`, `0x290`, `0x310`, `0x360` | BCM / SCCM | `0x030 B4[2:0]:B5` (11-bit steering wheel ACC button matrix), `0x0C8 B1[6:3]` (power/ignition mode), `0x0C8 B3.1` (DAS enable), `0x310 B4[7:6]` (turn signals), `0x310 B0/B3` (wipers/rain), `0x290 B3[2:0]` (headlamp beam mode), `0x360 B0.5` (high beam active), `0x360 B3..B5` (24-bit odometer). |

---

## 4. FF4 ADAS Network Topology (CGEA 1.3)

### 4.1 Complete FF4 CAN Bus Map (`Wiring Diagrams FF4.pdf` pp. 112–120 + `KUGA3_GWM_ROUTING.md`) `[B]`

The FF4 **Gateway Module (GWM, `C2803`)** sits at the center of 5 vehicle CAN buses (plus OBD DLC `C251`):

| Bus Name | Wire Codes | Speed | Connected Modules (Verified from FF4 Wiring Diagrams) |
|---|---|---|---|
| **HS1-CAN** (Powertrain) | `VDB04` (WH-BU) / `VDB05` (WH) | 500 kbps | **GWM**, PCM, TCM, BCM, PAM (Park Aid), APIM (sec.), 48V Battery / DCDC (MHEV) |
| **HS2-CAN** (Chassis / ADAS) | `VDB25` (GN-OG) / `VDB26` (GY-BU) | 500 kbps | **GWM**, **IPMA (`C9224` 10/9)**, **ABS**, **PSCM**, **RCM**, **SCCM**, **HCM**, **VDM**, **GSM** |
| **HS3-CAN** (Infotainment / HMI) | `VDB29` (GN-BU) / `VDB30` (WH-GN) | 500 kbps | **GWM**, **IPC**, **APIM (SYNC3)**, ACM/Audio, DSP, **HUD**, CD, WACM |
| **HS4-CAN** (Telematics) | `VDB31` (BU-GN) / `VDB32` (VT-WH) | 500 kbps | **GWM**, TCU, APIM |
| **MS-CAN** (Body / Blind Spot) | `VDB06` (GY-OG) / `VDB07` (VT-OG) | 125 kbps | **GWM**, DDM, PDM, HVAC/FCIM, TRM, **SOD-L**, **SOD-R**, PLM, FFBH |
| **Private ADAS CAN** | `VMF04` (BN-BU) / `VMF05` (GY-BU/BK-GY) | 500 kbps `[H]` | **FF4 IPMA (`C9224` 3/11) ↔ FF4 CCM (`C1582` 3/2)** — *point-to-point, NOT connected to GWM!* |

### 4.2 Known CGEA 1.3 CAN IDs on FF4 HS2-CAN (`ford_lincoln_base_pt.dbc` + `KUGA3_GWM_ROUTING.md`) `[B]`

#### A. Messages FF4 IPMA Expects to RECEIVE (on HS2-CAN)
| CAN ID | DBC Name | OEM Source (Bus) | Critical Signals Needed by FF4 IPMA |
|---|---|---|---|
| **`0x076`** | `BrakeSnData_5` | ABS (HS2) | `StopLamp_B_RqBrk`, `EmgcyBrkLamp_D_Rq`, `DrvSte_D_Stat` |
| **`0x077`** | `BrakeSnData_3` | ABS (HS2) | `VehOverGnd_V_Est` (`7\|16`, 0.01 km/h), `VehTrvlDir_D_Stat`, `VehLongComp_A_Actl`, `VehLatComp_A_Actl`, `VehYawComp_W_Actl` |
| **`0x07E`** | `SteeringPinion_Data` | PSCM (HS2) | `StePinComp_An_Est` (`22\|15`, 0.1°, −1600), `StePinRelInit_An_Sns`, `StePinAn_No_Cnt` (4b), `StePinAn_No_Cs` (8b) |
| **`0x082`** | `EPAS_INFO` | PSCM (HS2) | `DrvSte_Tq_Actl` (`47\|8`, 0.0625 Nm, −8), `SteeringColumnTorque`, `DrvSteActv_B_Stat`, `EPAS_Failure` |
| **`0x083`** | `Steering_Data_FD1` | SCCM/GWM (HS2) | **All steering-wheel cruise/ACC/TJA/LKA buttons** (`CcAslButtn*`, `AccButtnGap*`, `TjaButtnOnOffPress`, `LaSwtchPos_D_Stat`), `TurnLghtSwtch_D_Stat`, `WiprFront_D_Stat`, `HeadLghtHiFlash_D_Stat`, `LghtAmb_D_Sns` |
| **`0x091`** | `Yaw_Data_FD1` | RCM (HS2) | `VehYaw_W_Actl` (`23\|16`, 0.0002 rad/s, −6.5), `VehRol_W_Actl`, `VehYawWActl_D_Qf`, `Cnt`, `Cs` |
| **`0x092`** | `Accel_Data_FD1` | RCM (HS2) | `VehLat2_A_Actl`, `VehLong2_A_Actl`, `VehVert2_A_Actl` (13-bit, 0.01 m/s², −40), `Qf`, `Cnt`, `Cs` |
| **`0x165`** | `EngBrakeData` | PCM (HS1→HS2) | `AccEngStat_D_Actl`, `CcStat_D_Actl`, `CcMde_D_Actl`, `Veh_V_DsplyCcSet`, `BpedDrvAppl_D_Actl`, `CcOvrrdActv_B_Actl`, `CmbbDeny_B_ActlPrpl` |
| **`0x176` / `0x230`** | `PowertrainData_10` / `TransGearData` | PCM/TCM (HS1→HS2) | `GearLvr_D_ActlDrv`, `GearEngag_D_Actl`, `TrnRng_D_Rq`, `GearLvrPos_D_Actl` (P/R/N/D) |
| **`0x202`** | `EngVehicleSpThrottle2` | PCM (HS1→HS2) | `Veh_V_ActlEng` (`55\|16`, 0.01 km/h), `Veh_V_RqCcSet` (`32\|9`, 0.5 km/h), `GearRvrse_D_Actl`, `VehVActlEng_No_Cnt`, `VehVActlEng_No_Cs` |
| **`0x204`** | `EngVehicleSpThrottle` | PCM (HS1→HS2) | `ApedPos_Pc_ActlArb` (`1\|10`, 0.1%), `EngAout_N_Actl` (RPM), `Cnt`, `Cs` |
| **`0x213`** | `DesiredTorqBrk` | ABS (HS2) | `VehStop_D_Stat`, `TracCtlPtActv_B_Actl`, `LscmbbDeny_B_ActlBrk`, `PrkBrkRedLamp_D_Rq` |
| **`0x216` / `0x217`** | `WheelData` / `WheelSpeed` | ABS (HS2) | 4× wheel direction & pulse counters (`0x216`); 4× 15-bit wheel speeds (`0x217`, 0.01 rad/s) |
| **`0x3B3` / `0x3C3`** | `BodyInfo_3_FD1` / `BCM_Lamp_Stat_FD1` | BCM (HS1→HS2) | Ignition/PowerMode, door/hood/trunk ajar, turn lamps active, `HeadLampLoOut_B_Stat` |
| **`0x3CC`** | `Lane_Assist_Data3_FD1` | PSCM (HS2) | `LaActAvail_D_Actl` (3=all), `LaActDeny_B_Actl` (`1`=denied), `LaHandsOff_B_Actl`, `TjaHandsOnCnfdnc_B_Est`. *(Note: on `N1BT-14F397-AA` RH850 firmware, `RX_3CC_ch0` is **DLC=1**, byte 0 only — `LatCtlCpblty_D_Stat` is NOT decoded from byte 4; LCA `0x3D3` unlock with 1-byte `0x3CC` must be bench-verified.)* |
| **`0x415` / `0x416`** | `BrakeSysFeatures` / `BrakeSysFeatures_2` | ABS (HS2) | `Veh_V_ActlBrk` (`7\|16`, 0.01 km/h), `VehVActlBrk_D_Qf`, `VehVActlBrk_No_Cnt`, `VehVActlBrk_No_Cs`, `VehStab_D_Stat` (`0x416` is the active Ch0 RX ID on `N1BT-14F397-AA`) |

#### B. Messages FF4 IPMA TRANSMITS (on HS2-CAN)
| CAN ID | DBC Name | OEM Consumers | Key Output Signals |
|---|---|---|---|
| **`0x186`** | `ACCDATA` | PCM, ABS | `AccPrpl_A_Pred` (`17\|10`, 0.01, −5), `AccPrpl_A_Rq` (`49\|10`, 0.01, −5), `AccVeh_V_Trg` (`32\|9`, 0.5 km/h), `AccBrkTot_A_Rq` (`4\|13`, 0.0039, −20), `AccBrkDecel_B_Rq`, `AccBrkPrchg_B_Rq`, `AccCancl_B_Rq`, `AccDeny_B_Rq`, `Cmbb_B_Enbl`, `CmbbEngTqMn_B_Rq` |
| **`0x187`** | `ACCDATA_2` | ABS, HUD | `CmbbBrkDecel_A_Rq` (`12\|13`, 0.0039, −20), `CmbbBrkDecel_B_Rq`, `CmbbBrkPrchg_D_Rq`, `CmbbBaSens_D_Rq`, `CmbbBrkDecel_No_Cnt`, `CmbbBrkDecel_No_Cs`, HUD flash/blocks |
| **`0x18A`** | `ACCDATA_3` | IPC, HUD | `AccTGap_D_Dsply`, `AccTrgDist2_D_Dsply`, `AccFllwMde_B_Dsply`, `AccStopStat_D_Dsply`, `FcwVisblWarn_B_Rq`, `FcwAudioWarn_B_Rq`, `Tja_D_Stat`, `TjaWarn_D_Rq`, `CadsRadrBlck_B_Actl` |
| **`0x3CA`** | `Lane_Assist_Data1` | PSCM | `LaRefAng_No_Req` (`19\|12`, 0.05 mrad, −102.4), `LaCurvature_No_Calc` (`15\|12`, 5e-6 1/m, −0.01024), `LkaActvStats_D2_Req`, `LdwActvStats_D_Req`, `LdwActvIntns_D_Req`, `LaRampType_B_Req` |
| **`0x3D3`** *(or `0x3D6`)* | `LateralMotionControl` | PSCM | **LCA (Lane Centering):** `LatCtl_D_Rq` (`0`=off, `1`=ContinuousPathFollowing), `LatCtlPathOffst_L_Actl` (0.01 m), `LatCtlPath_An_Actl` (0.0005 rad), `LatCtlCurv_No_Actl` (2e-5 1/m), `LatCtlCurv_NoRate_Actl` |
| **`0x3CD`** | `Traffic_RecognitnData` | IPC | `TsrVLim1MsgTxt_D_Rq`, `TsrVLim2MsgTxt_D_Rq`, `TsrOvtkMsgTxt_D_Rq`, `TsrVl1StatMsgTxt_D_Rq`, `WwaWarn_B_Rq` |
| **`0x3D4`/`0x3C1`/`0x3C2`/`0x3D5`** | `AutoDriveBeam_Data1..3` / `GlareFreeBeam` | HCM | Up to 3 glare-free matrix/ADB light-cone borders (`AdbBrdr*Left/Right/Up/Low_An_Rq`) + `AdbBeam_D_Rq` |
| **`0x3D8` / `0x3D9`** | `IPMA_Data` / `IPMA_Data2` | IPC, BCM, HCM | `AhbHiBeam_D_Rq`, `LaActvStats_D_Dsply`, `LaHandsOff_D_Dsply`, `DasWarn_D_Dsply`, `DasAlrtLvl_D_Dsply`, `IaccVLim_D_Rq`, `LdwChime_B_Rq` |
