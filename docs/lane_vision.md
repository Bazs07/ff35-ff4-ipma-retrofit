# How the vision processor decides that there is a lane

Source: static reading of the EyeQ3 application (`N1BT-14F397-BA`), with parts of the original MIPS code executed in an
emulator. Nothing here has been confirmed on the road. Addresses are EyeQ virtual addresses unless marked "host".

To get a readable ELF, inflate the four zlib streams of `N1BT-14F397-BA` at file offsets `0x80174`, `0x7DF2F4`,
`0x10BABB4`, `0x1624634` and join them in that order.

## The chain

edges -> Hough lines -> segments -> path joined over distance (Kalman: width, position, heading, curvature) -> classifier
-> candidate -> selected line -> qualified line (confidence 0 to 3) -> planner -> `A5` message -> host -> lane centering

## Planner

- Runs when vision mode is active and enable byte `0xC29994FD` is 1. That byte comes from the EyeQ calibration
  (`N1BT-14F398-BA`, second block, offset `0x85`), not from the host. It is 1 in the stock file.
- **There is no minimum speed.** At 60 km/h only the lane change threshold changes (0.25 to 0.6).
- A line is accepted with quality 150 (`0x96`), lateral position below 4 m, position jump below 4, range above 10 m or 3 s,
  for 2 good cycles. Confidence below 2 maps to `0xF0` (rejected), 2 to 105 (not enough), 3 to 150.
- One good line is enough for a path (`d1` = 1). `d1` = 2 with both lines, 3 or 4 when the neural path agrees.
- Lane centre (`d2`) needs both lines, heading difference up to 0.06 to 0.09 rad, width 2.5 to 3.8 m to enter (drops out above
  4.0 or below 2.3 m), held for 10 m.

What the host needs before it asks for lane centering (closed loop sweep with stock host code): `d1` >= 2, `d2` == 4, width 2.9 to
4.3 m passed (2.7 and 4.6 failed), lateral offset 0.6 m passed (1.0 failed), R = 500 m passed (250 failed). Range and line
quality are not conditions there, and every speed from 45 to 130 km/h passed.

## When a line gets confidence 3

Decision at `0xC5C07550`. The visible end must be at least 10 m away (6 m below 40 km/h; 5 or 3 m if it was good before), and the
start must be close enough. Otherwise 1 if the probability is at least 0.01, else 0. No minimum speed.

It is forced to 0 by a shut-off reason:

| Code | Reason |
|---|---|
| 2 | the tracker has no line on that side |
| 3 | construction poles in the lane (on above 0.5, off below 0.4) |
| 4 | guard rail shadow (on above 0.85, off below 0.5; not in the dark, not below 54 km/h) |
| 5 | jumping line (on above 0.7, off below 0.5) |
| 6 | snow, enabled by default (evaluated from 25 km/h, stops below 15) |
| 7, 8 | wet day, wet night, disabled by default |
| 9 | poor shape confidence, disabled by default |
| 10 | wiper recently on, at night, and poor shape confidence |

The reason stays inside the EyeQ. The road message builder does not read it, so **it cannot be put on CAN from the host**.

Five later rules adjust confidence: extend an occluded line, build a missing line from the other side, override at a fork, estimate
a missing line for 15 m, stretch a short line by speed. Rules 1, 4 and 5 never lower it. Only the override can turn 3 into 2, and with stock
settings one side always keeps its 3 (34,320 random frames through the original code). An estimated line is at most 2, which is not enough for the planner.

Speed inside the EyeQ is in m/s everywhere.

## Selecting a line

- 14 candidates per side; candidate 0 means "no line". The pair probability is updated each frame, and a new pair wins only if it is at least 0.25 better.
- The exponent depends on distance travelled, so **with the car standing still the decision is frozen**.
- With the other factors taken as 1, one line beats "no line" from about 22 % classifier probability; two lines from about 5 % each.
- An angle or height error does not block the selection.

## Candidates

- Edges are searched only within 4.0 m on each side of the car, up to the row the camera believes to be 150 m away.
- A candidate needs at least 2 joined pieces, and a first piece that appears closer than 35 m.
- An angle error rotates a straight line; it does not bend it. A horizon believed too low shortens the search to about 42 to 55 m.

## Classifier

75-weight linear classifier (`0xC5D083B0` raw features, `0xC5D089D0` transform, `0xC5D08294` sum). The first element of the weight block
`0xC6A44E28` is the constant, so feature i uses `W[i+1]`.

- Strongest single term: the chain score, mainly the score of the best piece.
- Piece score: contrast (saturates at 50 grey levels average), edge strength, minus uneven contrast, minus a bright patch beside the line, minus width above 7.5 cm, minus gaps.
- Gaps: a piece is cut when the hole is larger than max(2 bins, 64 units, 30 % of the length). So worn or dashed paint alone does not fail.
- The brightness of the line itself hardly matters.
- About 5 % of the real lines in the supplier's own training distribution are below the 22 % threshold and 1 % below the 5 % one.

## Edges

- Weight = 16 * sqrt(gradient). For a sharp step the gradient is half the grey level difference.
- The threshold adapts each frame from a histogram, settles within one frame and cannot get stuck. Its lower limit is 2, so an edge needs a gradient of at least 3.
- Fine sensor noise does not raise it. A patchy or rough road raises it to 5 to 11.
- Far (over 28 m) uses the 1280 pixel level, middle (14 to 28 m) 640, near 320.

Smallest visible contrast in grey levels (model; the noise figures are assumptions):

| Blur, sigma at full resolution | 40 m | 20 m | 9 m |
|---|---|---|---|
| sharp | 7 | 6 | 6 |
| 3 px | 26 | 11 | 7 |
| 6 px | 86 | 25 | 10 |
| 12 px (about 0.5 deg) | 330 | 85 | 23 |

Slight defocus on good paint is therefore not enough to lose the line. It takes strong blur (a film on the glass, bad focus) or faint paint on a patchy road.

## Why the first car test had no lane path

In three drives with the Mk4 camera (up to 55.6 km/h) the reported path range was 0 in every frame, while traffic signs worked. On partly the same roads
the factory camera had a valid path in about 54 to 62 % of the frames. **The cause is still open.**

| Candidate | State |
|---|---|
| Host does not deliver speed or yaw to the EyeQ | ruled out |
| Host main gate, invalid speed flag | ruled out |
| Camera in calibration mode | ruled out |
| Minimum speed | there is none |
| The five confidence rules | cannot produce it |
| Lasting full blockage, bad focus | ruled out by the fault counters |
| Guard rail shadow, wiper at night | ruled out for those drives |
| Stored donor camera angle (+1.25 deg) | possible, but does not explain it alone |
| Camera height sent as 1418 mm | real bug, fixed; can block the two-line lane centre only |
| Blur, partial haze, faint paint | open |

The debug pages of `0x6CB` were added to answer this, see [debug_frame_6cb.md](debug_frame_6cb.md).

## Tool traps

- Unicorn 2.1.4 repeats or skips instructions on this MIPS code. With a clean translation buffer it matches a separate interpreter.
- Some names in the log channel map are shifted by one place. Check the call between the string and the store by hand.
- `0xC5BF08B4` (6 + 6 + 2 entries) is the neural network alignment list, not the line candidates.
