# Programming sequence

Taken from a recorded session of a third-party diagnostic tool with the host application. Request `0x706`, answer `0x70E`, tester present on `0x7DF` every 2 s.

| Step | Request | Note |
|---|---|---|
| 1 | `22 F113`, `22 F188` | identification |
| 2 | `10 02` | programming session |
| 3 | `27 01`, `27 02` | 16-byte seed, 18-byte key |
| 4 | `34 00 44 FEBD0000 00002368`, `36`, `37` | flash driver to RAM |
| 5 | `31 01 0301 FEBD0000` | start it |
| 6 | `31 01 FF00 00010000 00280000` | erase, about 10 s, `7F 31 78` meanwhile |
| 7 | `34 00 44 00010000 00280000`, about 641 x `36`, `37` | about 95 s, the answer carries the block CRC-16 of the VBF |
| 8 | `31 01 0304` | check |

The security access key calculation is not part of this repo, and there is no flashing tool here. Use a tool that supports the module.

Before flashing: read and save `DE00` to `DE04`, `FD09`, `4293`, the event memory and the DTC list. Keep the stock application at hand. An early test build left the camera silent on the bench after a "successful" write.
Do not switch off during erase or programming.
