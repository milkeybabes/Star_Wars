<div align="center">

# STAR WARS · 1983

### Atari's colour-vector arcade game, reconstructed in native Python

![The receding Star Wars logo, rendered by the Python engine](images/hero.png)

![Python](https://img.shields.io/badge/Python-3.14%2B-3776AB?logo=python&logoColor=white)
![pygame-ce](https://img.shields.io/badge/pygame--ce-2.5.8%2B-3776AB)
![Tests](https://img.shields.io/badge/tests-94%20passing-238636)
![Architecture](https://img.shields.io/badge/architecture-native%20Python-58677C)

**No CPU emulation. No external arcade ROM files required at runtime.**

[Quick start](#quick-start) · [Controls](#controls) · [Technical tour](#technical-tour) · [Cabinet options](#cabinet-options) · [Verification](#verification-and-scope)

</div>

## About the project

Released in 1983, Atari's *Star Wars* put players inside an X-wing using a colour vector display, an analogue flight yoke, a Motorola 6809 processor and dedicated mathematical hardware. Its wireframe world, automatic camera tracking, speech, music and cinematic presentation are remarkable examples of early real-time 3D game design.

This project reconstructs that experience in native Python using Atari's archived assembly source as a technical reference. It is not a 6809 emulator or a modern reinterpretation. Its aim is to translate original state machines, data tables, mathematical routines and game behaviour into readable Python, using pygame-ce for modern input, sound and display.

The purpose is both nostalgic and educational: to discover **how the original programmers achieved so much with so little**, and demonstrate how AI-assisted development can help investigate, translate and test historical software. The original engineering deserves the credit; the Python reconstruction is a way to explore it.

![Four stages of the reconstruction](images/gameplay.png)

*Off-screen vector display-list previews from Stage 07F: space battle, surface, trench and the expanding white Death Star shockwave.*

## Quick start

Recommended environment: Windows, Python 3.14 and `pygame-ce` 2.5.8 or later. From the project directory:

```cmd
py -m pip install -r requirements.txt
runme.bat
```

Alternatively, use `python run.py`. Insert a credit with **5**, start with **1** or **Enter**, then aim and fire at the desired Death Star. For free play:

```cmd
runme --free --shields 9 --difficulty easy
```

## Controls

| Input | Function |
|---|---|
| Mouse | Virtual flight yoke / aim |
| Left mouse button, Space, Ctrl or Z | Fire |
| Arrow keys / WASD | Keyboard yoke |
| Joystick left stick / button | Aim / fire |
| 5 / 6 | Insert coin A / B |
| 1 / Enter | Start |
| F3 | Reset |
| F5 | Pause |
| F8 | Start / stop AVI recording |
| F9 | Mute |
| F10 | Toggle optional bezel |
| F11 | Toggle fullscreen |
| F12 | Save screenshot |
| Esc | Exit |

## Technical tour

### 01 · Analogue controls: a little arithmetic, a lot of character

The original input routines filter potentiometer readings, then move the cursor using a signed 8.8 fixed-point accumulator. Different slew coefficients apply depending on the magnitude of the error, allowing rapid movement across the screen and smaller corrections near a target. The desktop adapter supplies virtual potentiometer values rather than emulating the physical ADC.

![Measured yoke step response](images/yoke-response.png)

*Measured from the Python yoke routine. The dashed line is the requested position; the solid line is the filtered cursor.*

The cockpit also shifts with the sight, and the laser origins alternate between left and right gun pairs. These small details help recreate the original feel of aiming and firing.

**Explore:** [`yoke.py`](starwars/yoke.py), [`cockpit.py`](starwars/cockpit.py) · Original: [WSINT.MAC](https://github.com/historicalsource/star-wars/blob/main/WSINT.MAC), [WSSITE.MAC](https://github.com/historicalsource/star-wars/blob/main/WSSITE.MAC).

### 02 · Enemy flight as a miniature programming language

Rather than storing every position along a TIE fighter's path, Atari built a compact choreography interpreter. Instructions specify how long to move, when to turn and branch, and when to enter a shared subroutine. Three active alien slots are filled from the original formation tables.

| Instruction family | Purpose | Active instructions |
|---|---|---:|
| `CT` | Timed movement and rotation | 117 |
| `CUNTIL` | Continue until condition or timeout | 66 |
| `CGOTO` | Branch | 26 |
| `CIF` | Conditional branch | 15 |
| `CGOSUB` | Call shared sequence | 12 |
| `CRETURN` | Return from subroutine | 1 |
| **Total** | | **237** |

![Logged three-dimensional fighter trajectories](images/tie-paths.png)

*World positions sampled from the reconstructed space battle, seed 42. Colours identify alien slots; separate ship instances are drawn independently. These are logged coordinates, not imagined flight curves.*

A script can direct a formation to approach, split, rotate, pass the player and depart. Twenty-four fighter entry scripts are represented. The Python engine executes the choreography directly instead of interpreting 6809 machine code.

**Explore:** [`choreography.py`](starwars/choreography.py), [`space.py`](starwars/space.py) · Original: [WSCPU.MAC](https://github.com/historicalsource/star-wars/blob/main/WSCPU.MAC).

### 03 · The mathbox and automatic camera

Atari's dedicated mathbox handles repetitive mathematical operations for 3D movement, rotation and projection. Key routines in this reconstruction use integer Q14 arithmetic, where `$4000` represents 1.0, retaining small rotation steps and residual-angle calculations.

An important discovery is that **the yoke aims the weapons while the game automatically steers the space camera**. `AIM` selects an eligible alien slot; `AIMDTH` turns the view towards the Death Star as the encounter ends.

```text
World coordinates → Q14 rotation / translation → camera coordinates
                         ↓
                 PRE2 / POSTADD
                         ↓
             Perspective divide ($0200)
                         ↓
                Clipped vector segments
```

For a transformed centre at depth `X`, the space adapter's projection is approximately `screen_x = 512 × Y / X` and `screen_y = 512 × Z / X − 104`, with integer rounding and reciprocal saturation. The transformed object position and its projected wireframe are distinct representations.

**Explore:** [`mathbox.py`](starwars/mathbox.py), [`tracking.py`](starwars/tracking.py), [`space_math.py`](starwars/space_math.py) · Original: [SWMP.MAC](https://github.com/historicalsource/star-wars/blob/main/SWMP.MAC), [WSMAIN.MAC](https://github.com/historicalsource/star-wars/blob/main/WSMAIN.MAC).

### 04 · The Death Star surface is data-driven

The surface is constructed from compact maps. Each entry contains a structure type, two coordinates and an awakening sequence; additional structures activate as the player flies through successive passes.

![Actual SQUARE surface map](images/surface-map.png)

*The extracted SQUARE map used in displayed wave 3. Each marker is an actual structure entry; its number is the activation sequence.*

The development audit independently compared **19 layouts and 568 entries** against `WSGRND.MAC`, matching types, coordinates, sequence and ordering. The renderer applies additional distance-dependent vector scaling. The tower top is destructible, while the shaft produces a harmless laser splash. Successive tower tops are worth 200, 400, 600 points and so on; clearing all tops awards **50,000 points**.

**Explore:** [`ground.py`](starwars/ground.py), [`ground_math.py`](starwars/ground_math.py) · Original: [WSGRND.MAC](https://github.com/historicalsource/star-wars/blob/main/WSGRND.MAC), [WSOBJ.MAC](https://github.com/historicalsource/star-wars/blob/main/WSOBJ.MAC), [WSGAS.MAC](https://github.com/historicalsource/star-wars/blob/main/WSGAS.MAC).

### 05 · Building the trench with lines, not polygons

![Three-dimensional trench geometry](images/trench-geometry.png)

*Illustrative longitudinal section based on the six original cross-sectional line constants. Section length and port placement are schematic; cross-sectional dimensions are source-derived.*

The trench uses six longitudinal lines, vertical wall divisions, a far-end U-shaped outline and separately drawn wall panels and guns. The upper edges sit at lateral coordinates `±$0400`; the floor is at `−$1000`. Near endpoints are clipped against the player's viewing wedge. There is no need for a decorative transverse floor grid.

![Trench geometry and HUD preview](images/trench-preview.png)

*Retained Stage 05B display-list preview. Later revisions preserve the geometry while refining combat and the finale.*

**Explore:** [`trench_geometry.py`](starwars/trench_geometry.py), [`trench.py`](starwars/trench.py), [`hud.py`](starwars/hud.py) · Original: [WSBASE.MAC](https://github.com/historicalsource/star-wars/blob/main/WSBASE.MAC), [WSVROM.MAC](https://github.com/historicalsource/star-wars/blob/main/WSVROM.MAC).

### 06 · Two proton torpedoes, one trajectory

A successful laser hit inside the exhaust-port target primes the torpedoes. Instead of updating two independent objects, the original game stores one position and renders two copies at lateral offsets of `+$0080` and `−$0080`.

![Actual paired-torpedo trajectory](images/torpedo-path.png)

*Logged positions from `move_torpedo()` and `torpedo_positions()` after a successful port hit. The top graph shows lateral motion; the lower graph shows the shared descent. The render offsets remain separated by `$0100`.*

Remaining forward distance bounds lateral displacement and vertical height. Perspective makes the pair appear to converge on the port. Missing the port costs one shield and repeats the same trench, with the warning shown during the new attempt.

**Explore:** [`trench.py`](starwars/trench.py) · Original: [WSLAZR.MAC](https://github.com/historicalsource/star-wars/blob/main/WSLAZR.MAC), [WSGUNS.MAC](https://github.com/historicalsource/star-wars/blob/main/WSGUNS.MAC).

### 07 · A Death Star explosion without particles

![Death Star explosion phases](images/explosion-phases.png)

*Retained Stage 06A display-list preview: the Death Star recedes, red and blue rings expand, and the white shockwave fills the screen.*

The original explosion repeatedly draws a **28-segment circle stamp** at different vector-generator scales. `DCIRCL` draws concentric circles and `DRING` draws expanding rings. `XP.PHS` selects the phase; `XP.CNT` controls its progression. Colour changes and sound triggers are part of the effect. A single small vector shape creates an elaborate cinematic sequence.

The reconstructed receding-planet zoom is calibrated against reference footage; the ring routines are source-derived.

**Explore:** [`deathstar_explosion.py`](starwars/deathstar_explosion.py), [`finale.py`](starwars/finale.py) · Original: [WSXPLD.MAC](https://github.com/historicalsource/star-wars/blob/main/WSXPLD.MAC), [WSVROM.MAC](https://github.com/historicalsource/star-wars/blob/main/WSVROM.MAC).

### 08 · The cinematic crawl without a 3D matrix

![Cinematic attract sequence](images/attract-preview.png)

*Retained Stage 07A display-list preview: high scores, blue logo, green crawl, instructions and scoring. Stage 07F also corrects the scoring page's scrolling direction.*

The logo is drawn by six original outline-vector routines with graduated vertical drop lines. The crawl creates its illusion of perspective by scaling each line about the same vanishing point, `(0, 408)`. Its width, height and vertical displacement shrink together without a full 3D camera transformation.

![Eight independently scaled crawl lines](images/crawl-scale.png)

*The actual scale-counter replay, showing staggered entry, a pause and the accelerated exit of successive lines.*

The eight entry alarms are `$0041, $0050, $0060, $0070, $0080, $0090, $00A0, $00B8`. Each message maintains an independent 8.8 scale and increment. The cycle presents high scores, the cinematic banner, red flight instructions and purple scoring information, without an invented gameplay demo.

**Explore:** [`attract_art.py`](starwars/attract_art.py), [`screens.py`](starwars/screens.py) · Original: [TCMES.MAC](https://github.com/historicalsource/star-wars/blob/main/TCMES.MAC), [WSVROM.MAC](https://github.com/historicalsource/star-wars/blob/main/WSVROM.MAC).

### 09 · Adaptive difficulty

The cabinet difficulty and starting Death Star are separate. Easy, Medium and Hard Death Stars select displayed waves 1, 3 and 5; the operator's DIP difficulty remains independent. `GM.DIF` represents game difficulty, `GM.BMP` the progressive increment and `WV.HRD` the effective battle difficulty, capped at 15. Surface stages use their local wave index, and trench retries can increase difficulty too.

![Adaptive difficulty progression](images/difficulty.png)

*Space/trench difficulty from displayed wave 1, with no missed-port retries. Even the easiest initial setting reaches the ceiling as the player succeeds.*

Firing probabilities, simultaneous fireball limits and projectile steering are affected by the original difficulty tables. This is more sophisticated than simply changing the player's shield count.

**Explore:** [`game.py`](starwars/game.py), [`finale.py`](starwars/finale.py), [`dips.py`](starwars/dips.py) · Original: [WSMAIN.MAC](https://github.com/historicalsource/star-wars/blob/main/WSMAIN.MAC), [WSCPU.MAC](https://github.com/historicalsource/star-wars/blob/main/WSCPU.MAC), [WSGUNS.MAC](https://github.com/historicalsource/star-wars/blob/main/WSGUNS.MAC).

## Cabinet options

| Option | Values | Default |
|---|---|---|
| `--shields` | 6, 7, 8, 9 | 8 |
| `--difficulty` | easy, moderate, hard, hardest (0–3) | moderate |
| `--bonus-shields` | 0, 1, 2, 3 | 1 |
| `--demo-sounds` | on, off | on |
| `--coinage` | 1:2, 1:1, 2:1, free (coins:credits) | 1:1 |
| `--coin-a` | 1, 2 | 1 |
| `--coin-b` | 1, 4, 5, 6 | 1 |
| `--bonus-coin-adder` | none, 2:1, 4:2, 3:1, 4:1, 5:1 | none |
| `--freeze` | on, off | off |
| `--service-mode` | on, off | off |

`--show-dips` prints the effective configuration. Freeze is a software stepping facility; service mode provides a read-only cabinet diagnostic, not a hardware self-test.

```cmd
runme --shields 9 --difficulty easy --artwork bezel --fullscreen
runme --show-dips
```

### Development shortcuts

```cmd
runme --wave 1 --seed 42
runme --surface --wave 3 --difficulty easy
runme --trench --difficulty easy
runme --explosion
```

### Lossless AVI recording

Press F8 to toggle recording, or specify a timed capture:

```cmd
runme --avi attract.avi --seconds 120 --shields 9 --difficulty easy
```

AVI output uses uncompressed 24-bit DIB video at 640 × 480, 60 fps, in a single OpenDML file. Capture is video-only, excludes the bezel and advances one host update per recorded frame. A 120-second recording contains 7,200 frames and requires about 6.64 GB of storage. This facility is intended for precise visual comparisons, not compact video distribution.

## Project layout

```text
run.py                  Entry point
runme.bat               Windows launcher
requirements.txt        Runtime dependency
starwars/
  app.py                Input, display and CLI
  game.py               Shared state and phase transitions
  screens.py            Cabinet screens and attract cycle
  attract_art.py        Banner and fixed-point crawl
  space.py              Space battle
  choreography.py       Enemy script interpreter
  tracking.py           Automatic camera
  mathbox.py            Fixed-point arithmetic and rotations
  math3d.py             Host geometry and camera helpers
  space_math.py         Space projection adapter
  yoke.py               Input filtering and slew
  cockpit.py            Cockpit and sight vectors
  ground.py             Surface stage
  ground_math.py        Tower projection and collision
  trench.py             Trench and port attack
  trench_geometry.py    Trench layout
  finale.py             Destruction and next wave
  deathstar_explosion.py Circle and ring sequences
  hud.py                Score and shield presentation
  vg.py                 Vector display list and font
  dips.py               Cabinet options
  avi.py                OpenDML video writer
  audio.py              Sound command routing
  data/                 Extracted game data
  sounds/               Sound samples
  artwork/              Optional cabinet art
```

## Verification and scope

This release packages Stage 07F, the final development baseline, with the illustrated technical guide and regression suite. All **94 automated regression tests** passed when this README was prepared. Verification included source-table comparisons, fixed-point arithmetic, phase transitions, firing and collision tests, recording-format tests, and practical side-by-side visual comparisons with MAME. The developer judged the final visual presentation close enough to wrap up gameplay development.

This is a source-derived reconstruction, not a claim of cycle-exact or frame-exact hardware parity. The host uses a 60 fps update cadence and a nominal 20 Hz rate for many source routines. Vector brightness and persistence, hardware RNG, portions of collision and shot physics, and audio timing remain adaptations. The surface star field is regular rather than the original persistent randomized field; the surface-to-trench rolling dive is simplified. Exact AVG/mathbox register behaviour and minor attract-mode timings remain unverified.

To run the included regression suite:

```cmd
py -m unittest discover -s tests -v
```

The technical illustrations are derived from Stage 07F engine data or source-derived constants. Earlier previews are identified in their captions. They are off-screen rasterizations of the Python vector display lists, not photographs of a CRT or captures of the arcade ROM. They explain the algorithms rather than independently proving hardware parity.

## Credits and references

- **Atari's original Star Wars development team** — the game design, original 6809 software, mathematical techniques, vector artwork and sound that this project studies.
- **Lucasfilm** — the Star Wars universe and original licensed game setting.
- [Historical Source: Atari Star Wars](https://github.com/historicalsource/star-wars) — archived assembly source and supporting documents, including `SWOPTS.DOC`.
- [MAME](https://www.mamedev.org/) — reference behaviour and practical comparisons; see the [Star Wars driver](https://github.com/mamedev/mame/blob/master/src/mame/atari/starwars.cpp).
- [pygame-ce](https://pyga.me/) — modern display, input and audio support.

AI assistance was used to investigate assembly routines, translate algorithms, develop regression tests and refine discrepancies found during hands-on comparison. The goal was to understand the original code, not simply replace it with superficially similar behaviour.

## Rights and preservation

This is an unofficial educational and historical study. It is not affiliated with, endorsed by or sponsored by Atari, Lucasfilm, Disney or any other rights holder. Original names, characters, artwork, software, sounds and trademarks remain the property of their respective rights holders. Public archival availability does not itself grant permission to redistribute copyrighted material. Third-party materials remain subject to their applicable rights; this documentation does not confer a license to them. This package includes the existing arcade audio recordings, source-derived data and optional bezel artwork; redistribution permissions for those materials have not been verified. Review the applicable rights before publishing them. The runtime tolerates missing sound samples and bezel artwork. If a rights holder identifies material that should be amended or removed, please contact the repository maintainer so it can be promptly reviewed and removed or amended as appropriate.

---

<div align="center">

**A small tribute to the ingenuity of the original Atari programmers.**

*May the Force be with you.*

</div>
