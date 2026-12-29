# LKA and LCA switch protocol

`0x0C8` comes from the cluster through the body module, `0x1B5` goes back the same way.

| | Request (`0x0C8`) | Echo (`0x1B5`) |
|---|---|---|
| LKA | b4.1, 1 = on | b3.0 |
| LCA | b4.3, 1 = on | b4.4 |

## Measured on the factory camera

- For about 2 s after ignition RUN it sends `00 00 01 D4 0A C0 FF FC` ("not valid yet", LKA bit 0). Four logged starts: the last one goes out 1.97 to 1.99 s after RUN.
- The cluster copies the LKA bit back 66 to 190 ms later, even from that start frame. After a button press it holds its own level for 2 s.
- The LCA level is the cluster's own menu setting. It did not follow the echo in any logged start.
- LKA switched off is state (7,7) on `0x0A5`.

## Rules of the shim

| Case | Behaviour |
|---|---|
| Ignition start at standstill (below 2 km/h, or no speed frame within 200 ms) | Start frame for 2.00 s, then both switches on. The shim holds that state until the cluster agrees (earliest 300 ms, latest 600 ms after the first valid echo), then takes the cluster's level. |
| Camera restarted on the road (2 km/h or more) | The cluster's level is taken as it is, no start frame. |
| `0x0C8` back after a gap of more than 1 s | Off wins, with the first frame. Exception: if only start frames had gone out, both stay on. |
| Normal driving | Off is taken after two frames (40 to 60 ms). On is taken the same way, but not within 300 ms of the last change, otherwise shim and cluster would chase each other. |
| No echo could be sent for 10 s | The cluster's level is followed. |

The shim never steers during the start frame, and never against a cluster level that says off.

Known limit: a second press within roughly the first half second of a start can be lost; LKA then stays on.

## `0x0A5` states sent (LdwActvStats, LkaActvStats)

| State | Meaning |
|---|---|
| (0,0) / (5,5) / (3,3) | both lines / left only / right only |
| (7,7) | no line, too slow, or LKA off |
| (0,6) | lane centering steers |
| (x,7) | lines seen but steering not ready, or lane centering has just ended |

Codes 2 and 4 (warning and intervention) are never sent.
