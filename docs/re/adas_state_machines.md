# FF4 IPMA host state machines and retrofit evidence

The RH850 receives Selected Targets and Fused PED Objects from the EyeQ interface. The EyeQ application contains a radar-tracklet interface, and its configuration selects the shared-memory sensor. The producer that converts the 64 private-CAN messages into that interface remains unidentified. On the vehicle bus, the strongest corrections to the earlier signal names concern collision-object data on `0x3D7`, suspension road preview on `0x3D0`, and lighting-path geometry on `0x3F2`.

This is static evidence for RH850 application N1BT-14F397-AA, EyeQ application N1BT-14F397-BA, and JX7T-14F398-AL calibration. **A minimum Mk3.5 input set and a complete per-feature inhibit matrix have not been established.** No vehicle capture, actuator acceptance trace, or donor-versus-retrofit test was used. The JSON contains source-qualified signal names, calibration and diagnostic references, and the scheduler and SPI records. [Machine-readable map](../data/ipma_inhibit_and_signal_map.json)

**Evidence notation.** V marks a comparison, copy, constant or table in the specified image. I marks an interpretation drawn from the DBC, subsystem clustering or a named diagnostic. U marks an unresolved causal link. Function and RAM addresses below are RH850 addresses unless labeled EyeQ. The DBC is from the same CAN generation. A unique match in occupied bits supports a candidate name. It does not validate polarity, sign, scaling, units or behavior in this build. RH850 export · Disassembly · Ford DBC summary

## 1. Cyclic scheduler, SPI and radar fusion

**RH850 scheduling.** V. ROM `0x127FC` holds 29 task entries at eight-byte intervals. `0x2EF74` arms 28 alarms via `0x2D9BA → 0x2D9FA`. Alarm RAM starts at `0xFEBE1178`. Each six-byte entry contains the remaining count at +0, reload at +2 and task number at +4. `0x2F908 → 0x2DB36` decrements nonzero counts. On reaching zero it sets the task's bit in the ready bitmap at `0xFEBE30C8`, sets the pending flag and reloads the alarm. The periods below are in scheduler ticks. The sign model's 0.025-second step is independent evidence for its nominal model rate, not a measurement of the timer interrupt.

| Task | Period | Entry / downstream work |
|---|---:|---|
| T0 | background | `0x2F0E8` |
| T1–T4 | 5000, 1000, 100, 100 | T4 starts after 50 ticks |
| T5–T7 | 50 | Three separate task entries |
| T8–T19 | 25 | T18 `0x2F4F6 → 0x4953E` unpacks CAN. T16–T10 run model slices. T9 `0x2F34E` stages output |
| T20–T22 | 20 | T21 `0x2F4E2 → 0x47278` snapshots and invokes 15 message packers |
| T23–T24 / T25–T28 | 10 / 5 | See the JSON for individual addresses and initial delays |

T10's `0x26BB2` calls `0x11FF40` with six sign-slot inputs, once for destination `0xFEBE2DFC` and again for the shadow at `0xFEF00008`. This function also marshals model outputs. T9's `0x255E8 → 0x26EC4` reads 296 bytes from the model bus. T21's `0x47278 → 0x25EEE` copies **300 bytes** from staging at `0xFEBD0380` to `0xFEBE4944`. These sizes matter when correlating model and packer variables. A task period establishes when the packer can run, not the on-wire period of every frame. V.

**MESP mode transitions.** V. `0x51D18` rejects a busy transition and recognizes a request for the current VFP mode. At `0x51E5A`, when the ready checks succeed, the manager selects vision, TAC, SPC or diagnostic from the requested application, sets step `0xFEBD2B48` to 2, records a timestamp and sends the mode command. In `0x526AE`, a zero return-status word advances to step 3 and requests the main state. The other branch records a timeout. Embedded messages in the following handlers distinguish querying the main state, sending parameters, and querying the main state again. These handshake steps describe the vision processor, not ACC or LKA engagement. Mode-handler references

**DASP receive path.** V. The RX dispatcher `0x5539C` calls `0x50E2E` for length and counter handling. Its accepted branch copies the payload from `0xFEBE6730` into a typed snapshot. The application readers independently confirm the names, copy sizes and snapshot bases.

| DASP receive case | Record | Snapshot | Bytes | Reader |
|---|---|---|---:|---|
| E0 | Vis Road Data | `0xFEBE82DC` | 508 | `0x558C0` |
| E1 | Vis Light Sensor Data | `0xFEBE7FF4` | 744 | `0x55854` |
| E2 | Vis Traffic Signs | `0xFEBE854C` | 384 | `0x55B40` |
| E5 | Selected Targets | `0xFEBE8A1C` | 1188 | `0x55C84` |
| E6 | Fused PED Objects | `0xFEBE8EC0` | 456 | `0x55CF0` |

`0x5079C` copies 18 default age thresholds from ROM `0x1471E`. At check time it compares each enabled entry's age with the limit using an inclusive comparison and latches its timeout indication. The default counts are 150 for Selected Targets and Fused PED Objects, and 180 for Road, Light and Traffic Signs. Configuration changes some effective thresholds. The monitor also checks for a repeated Selected Targets counter independently of message arrival. `0x519B4` checks host/VFP counter separation and logs elapsed time. These three observations distinguish missing messages, a stale application counter, and a link watchdog event. The age counts alone do not establish an actuator cancellation time.

**Where the 64 radar frames go.**

| Boundary | Evidence | Finding |
|---|---|---|
| Private CAN → RH850 normal receive dispatch | V, Track 1 | Ch1 has four basic receive IDs, `100/101/171/201` hex, plus diagnostic `76C`. None of `120–15F` has a normal receive handle. A hardware FIFO accepting a frame would still require an identified software consumer. |
| EyeQ I/O configuration | V | The active Shmem sensor list includes `CADS4radarShmem`. The CAN1 direct radar sensor declaration is commented out. IOM3 lists CAN and SPI under `releaseChannels`. |
| EyeQ application | V | In the uncompressed ELF, the sensor name resides at file offset `0x32D1748`, VA `0xC6A81748`. MIPS code materializes its address at `0xC67824C0`. ELF offsets `0x3506040`, `0x3506068` and `0x35060A0` contain resimulation and proc paths for `cads4RadarTrackletInfo.raw` and the type `cads4_two_radar_tracklet_info_s`. |
| Physical CAN → shared-memory writer | U | No traced receive handler ties the 64 arbitration IDs on a specific controller to writes of the EyeQ tracklet record. The file paths establish an application data type, not a live bus trace. |
| EyeQ-facing SPI → RH850 models | V / I | The two target snapshots above reach the RH850. Their names support upstream target processing. They do not prove which objects include CCM measurements, that all 64 tracks contributed, or where every association step ran. |

The EyeQ offsets can be reproduced by inflating the four zlib streams in N1BT-14F397-BA at file offsets `0x80174`, `0x7DF2F4`, `0x10BABB4`, and `0x1624634`, then concatenating the results in that order. Distinguishing a separate CAN controller from a raw FIFO bridge requires a producer-side code path or a synchronized receive/tracklet trace. [Private CAN handle accounting](can_ids.md) · EyeQ I/O configuration

## 2. ACC, Stop & Go and IACC

V. Slice `0x26894` calls `0xE2F0E`. This runnable updates a hierarchical chart in `0xFEBD8540–42` and emits local values in `0xFEBD8566/68`. The code includes paired updates (3,5) and (4,6). Later, a separate switch maps input `0xFEBDC0E8` to `0xFEBD861B`: inputs 0–4 pass through, 9 maps to 5, 10 maps to 6, and the remaining inputs produce zero. Treating the numerical outputs as named cruise states would require a trace to the corresponding wire enumeration.

V / I. Slice `0x26978` schedules `0xCC980` and `0xD9BD0` and conditionally runs `0x105D5A`. Track 4 associates the first group with longitudinal regulation and the latter with intelligent speed control. `0x105D5A` reads the BLK_28 calibration region and applies a prediction involving two input products and an offset. `0xE68D6` produces several independent status booleans. A single boolean or a single DTC cannot stand in for the whole availability decision.

| Observable interface | Diagnostic interpretation |
|---|---|
| `0x083` | Same-generation switch frame includes cancel/resume, gap and other driver selections. |
| `0x077/217`, `0x165/204`, `0x230` | Vehicle/wheel speed, powertrain feedback and gear are separate inputs. |
| `0x213`, `0x416` | DBC associates parking-brake state and ACC disable feedback with `0x213`. `0x416` includes brake-system availability and pedal movement. An EPB command and confirmed standstill are distinct observations. |
| `0x186`, `0x18A` | Host outputs via `0x472CE` and `0x4777C`. `0x18A` includes stop-mode display. Its appearance does not establish that ABS or PCM accepted a request. |

U. The full sequence from a genuine button event through standstill hold, EPB acknowledgment, driver resume and downstream acceptance remains unverified for the Mk3.5. DBC aliases for the requested and predicted propulsion fields conflict with the original Track 2 names. Both names remain visible in the JSON.

## 3. AEB, CMbB and FCW

V. BLK_19 reader `0xFFA1C` selects which calibration word to copy to `0xFEBEBC44` according to a comparison between `0xFEBD914C` and a calibration word. It separately updates the boolean `0xFEBEBC66`. `0x1026DE` starts its result at false and conditionally propagates a status input to `0xFEBEBC6C` after a filtered motion check. These are local decisions. The semantic assignment to braking stages is I from Track 4. A transition to actual hydraulic braking would require evidence from ABS.

| Frame | Evidence and consequence |
|---|---|
| `0x187` | V packer `0x47574`. DBC candidates include CMbB deceleration request, precharge, brake-assist sensitivity and HUD warnings. The physical response and warning display are separate outputs. |
| `0x3D7` | V packer `0x48DF2`. All eight extracted fields match distinct DBC footprints. Candidates include longitudinal distance, classification, confidence, collision time, object-relative motion and evasive-steering status. This addresses the earlier TSR assignment. |
| `0x3D0` | V packer `0x49226`. All eight fields match the suspension road-preview frame, including left/right distance, height, road events and clock sync. Its scaled quantities alone gave rise to the earlier target interpretation. |

Selected Targets and Fused PED Objects are independently monitored. A lost radar plausibility DTC, stale SPI record and brake-system fault are different diagnostic observations. U. The evidence does not establish that any single one cancels every FCW, precharge and AEB mode under every configuration.

V. Track 1 also lists a Ch0 RX handle for `0x187` at the TX buffer address `0xFEBDF280`. Track 2 represents the frame once. The packer proves a host transmit path; the second table entry alone does not establish a separate ABS acknowledgment.

## 4. LKA, LCA and the PSCM

V. T18 calls `0x4953E → 0x4B7A6`. The latter reads the PSCM frame at `0xFEBDF3B0` and separates four byte-zero fields into `0xFEBD09ED`, `0xFEBD09EE`, `0xFEBD0978` and `0xFEBD09F4`. The matching DBC names are hands-off status, actuator denial, actuator availability and hands-on confidence, respectively. In particular, Track 2's `IPMA_3CC_Ok_B6` matches `LaActDeny_B_Actl`. A generic “OK” label is misleading when diagnosing a denied intervention.

**Only one byte of `0x3CC` is represented by the stock RH850 receive handle.** Track 1 gives handle 24 both length and minimum DLC of 1, while the reference DBC describes eight bytes. The same unpacker reads `0xFEBDF3B6`; that address is byte 2 of `0x417` (base `0xFEBDF3B4`, length 3). The additional DBC steering-status fields in later bytes of `0x3CC` cannot be attributed to this decoder. The configured host receive length also leaves the transmitter's actual on-wire DLC open. V.

V / I. `0x26894 → 0x12993A` runs the model that Track 4 associates with lateral arbitration. It compares speed-like and motion inputs with calibrated values, advances local timers in 0.025 steps and maintains latches at `0xFEBDBEE8/EE9`. One branch sets the first latch, changes the packed chart state in `0xFEBDBE84` and clears elapsed time in `0xFEBDBE74`. Another clears the latch after a timer comparison. The downstream frame `0x3CA` is packed by `0x48050` and `0x3D3` by `0x48374`. The separate `0x3D8` hands-off *display* field provides a third observation alongside driver-contact feedback and the host steering request.

U. The firmware supports multiple speed- and motion-dependent branches. A universal engagement speed, a complete hands-on detector inside the RH850, or a request-to-steering-torque guarantee is unproven. The PSCM's own driver-contact estimate and its acceptance of a request are external to this host image.

## 5. Glare-free lighting and automatic high beam

V. `0x26B18 → 0x1403C6` and `0x26BB2 → 0x16049C` run on different model slices. Track 4 associates the first with the regional lighting calibration. The second iterates over six slots and classifies `0xFEBDE27C` into three bands at `0xFEBDE1FA`. For finite inputs above +7.0 the code returns 1, inside the closed interval [−7.0,+7.0] it returns 2, and below −7.0 it returns 3. The stock little-endian floats are at flash `0x2BF0AC/B0`, RAM `0xFEF06E64/68`. The physical unit of this internal quantity is unresolved. The numeric result is a local class rather than a lamp command.

| Frames | Interpretation and evidence |
|---|---|
| `0x3C1 / 3C2 / 3D4` | V packers `0x478F0 / 47CA0 / 485DC`. Each packs a group of beam border, intensity, mode and range fields. The DBC gives left/right borders where Track 2 used generic angle names. |
| `0x3D8 / 3D9` | V packers `0x48A1A / 48ACC`. These are mixed status frames. DBC includes beam recommendation and ramping on the first, and traffic side plus non-lighting fields on the second. |
| `0x3F2` | V packer `0x48BAC`. Five of six extracted footprints have distinct DBC aliases. Curvature, path angle, offset and range support lighting-path geometry. The unmatched packed field remains unresolved. |
| `0x3E5` | V packer `0x48DB2`. All three fields match CCM personality/configuration feedback, including feature number and index. No beam command was identified in this frame. |

The host can receive both the EyeQ light record and vehicle lighting feedback (`0x334`, `0x3C3`). U. The static host evidence does not establish which command a particular Mk3.5 lamp controller will accept or execute.

## 6. Traffic sign recognition

V. DASP case E2 updates the traffic-sign snapshot read by `0x55B40`. Slice `0x2675C` calls `0x11BB80`. In that model, source code 4 or 8 at `0xFEBDF0A4` starts or sustains a latched counting path. The current code still has to be 4 or 8 for result `0xFEBEBF84` to be true. The post-update counter `0xFEBDB088` must also be at or below `cal / 0.025`. Flash `0x2B80D8` contains 3.0, mirrored at `0xFEF05050`. Thus the inclusive limit is 120 model steps. This is a timed sign-processing result. Its exact sign-code meaning is unresolved.

V. `0x11FF40` checks six sign-slot inputs and maintains a persistence chart using `0xFEBDB234`, `0xFEBDB22C` and `0xFEBDB24E`. One branch initializes state and clears elapsed time. A later branch changes state, sets the output flag and restarts a timer when its input checks pass. The stock float for its `0xFEF050C0` comparison is 10.0 at flash `0x2B8148`. `0x482C6` packs the primary sign display on `0x3CD`. All 16 Track 2 field footprints have unique DBC aliases, including separate limit messages and display units. `0x3D9` carries related ISA/TSR context in a mixed frame. Neither `0x3D7` nor `0x3F2` has comparable evidence of a primary sign display.

## Diagnostic and As-Built evidence

| Diagnostic observation | Established evidence | Missing causal link |
|---|---|---|
| Camera missing calibration, alignment, obstruction or overtemperature | Track 3 lists `C1001-54/-78/-97/-98` separately. | Exact feature degradation and recovery order for each condition. |
| Vehicle data lost or implausible | Track 3 distinguishes lost PCM/ABS/PSCM communications from invalid PCM/ABS/PSCM data. `U0405-64` identifies radar plausibility. | Whether the monitor is enabled in the selected variant, and whether a particular chart consumes its result. |
| SPI payload missing, stale or rejected | Per-message age logic at `0x5079C`, link supervision at `0x519B4`, payload checks at `0x50E2E`. | End-to-end vehicle-bus timeout and exact time to each feature's fallback. |
| Configuration absent or implausible | Track 3 distinguishes `U2100-00`, `U2101-64` and central configuration diagnostics. | A direct link from a named code to a specific feature inhibit. |

Two host mechanisms explain the limits of DTC-based diagnosis. V. `0x88662` reads multiple KAM records, model inputs and VFP status, then forms summary bytes at `0xFEBD2DB4/2DB5` from runtime flags and stock calibration masks. This is a separate calculation from the diagnostic table. For example, the test function in the missing-calibration DTC row, `0x386A6`, simply returns the cached byte at `0xFEBD0800`. The table identifies a diagnostic observation. Its test address alone cannot establish what stopped a feature or when it will recover.

`0x32B22` reads KAM record pointers from ROM `0x131B0 + 0x28 × record`. The stock ROM gives block 1 mirror `0xFEBE31E0` and block 3 mirror `0xFEBE3B88`. An offset in these records differs from an offset in the returned DID.

| DID | Bytes | Read handler | Mirror and interpretation |
|---|---:|---|---|
| DE00 | 23 | `0x3F8A2` | Block 1. Named feature fields include distance alert, high beam, LKS, TSR mode, pre-collision type and ACC type. The JSON gives record-relative offsets and wire bit positions. |
| DE01 | 50 | `0x3FB82` | Block 3. Five float values at +0x2C through +0x3F, with additional packed fields. Feature ownership unresolved. |
| DE02 | 50 | `0x40256` | Block 3. Ten float values at +0x04 through +0x2B. Physical meanings unresolved. |
| DE03 | 10 | `0x404DA` | Block 3. Two raw bytes at +0x40/+0x41 plus repacked fields. Runtime feature mapping unresolved. |
| DE04 | 8 | `0x405B6` | Block 1. Two 11-bit quantities occupy +0x08 through +0x0B. Runtime feature mapping unresolved. |

The JSON retains all IPMA DTC labels, monitor routine addresses, selected SWP2 block locations and separate evidence for local transitions. The Track 4 subsystem labels are interpretations. The packer and calibration addresses only establish a causal chain where the report identifies the intervening comparison or copy. [Track 2 signal catalog](../data/ff4_can_signals.json) · [Track 3 diagnostic catalog](../data/ff4_dids_dtcs.json) · [Track 4 calibration map](../data/ipma_cal_map.json)
