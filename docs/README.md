# What we know about the Mk4 camera

Everything comes from reading the firmware, running parts of it in emulators, a bench and a few drives. **It is not Ford documentation and it can be wrong.**
Where a newer page here contradicts a page under `re/`, the newer page counts.

## Start here

| Page | Question |
|---|---|
| [lca_and_acc_gates.md](lca_and_acc_gates.md) | Why do lane centering and ACC not work, and what do they need? |
| [lane_vision.md](lane_vision.md) | When does the camera accept a lane? |
| [camera_alignment_and_image.md](camera_alignment_and_image.md) | Camera height, stored angle, blockage, event memory |
| [configuration.md](configuration.md) | What do the `DE00` values mean? |
| [software_versions.md](software_versions.md) | Which files belong together? |
| [flashing.md](flashing.md) | How does a programming session run? |
| [bench_notes.md](bench_notes.md) | Traps on the bench, first drives, shim history |
| [host_messages.md](host_messages.md) | What does the vision processor tell the host? |
| [switch_protocol.md](switch_protocol.md) | LKA button and LCA menu switch |
| [debug_frame_6cb.md](debug_frame_6cb.md) | The shim's debug frame |
| [mk35_camera.md](mk35_camera.md) | The factory camera it replaces |

## Reference (`re/`)

| Page | Content |
|---|---|
| [host_architecture.md](re/host_architecture.md) | RAM map, start-up, scheduler, NVM, watchdog of the host |
| [can_ids.md](re/can_ids.md) | every CAN id of camera and radar |
| [can_signals_and_hooks.md](re/can_signals_and_hooks.md) | how the layouts were obtained, hook points |
| [can_signal_tables.md](re/can_signal_tables.md) | every signal |
| [uds_did_asbuilt_dtc.md](re/uds_did_asbuilt_dtc.md) | services, DIDs, configuration bits, routines, DTCs |
| [calibration_map.md](re/calibration_map.md) | calibration overview, with details for the [host](re/calibration_swp1_host.md), [ADAS](re/calibration_swp2_adas_blocks.md) and [vision](re/calibration_eyeq3.md) parts |
| [adas_state_machines.md](re/adas_state_machines.md) | ACC, AEB, lane, light and sign logic |
| [retrofit_wiring_and_can.md](re/retrofit_wiring_and_can.md) | connectors, adapter wiring, CAN of both cars |

Machine-readable: `dbc/` (vehicle CAN and private radar CAN) and `data/` (signals, DIDs and DTCs, calibration map, inhibit map).

Function names, signal names and scaling in `re/` are often our own interpretation. Bit positions and addresses come from the code. Some pages name working files
(decompiler output, extraction scripts) that are not published.

## Left out on purpose

Ford binaries and decompiled code, security access keys, the VIN, car logs and their locations.
