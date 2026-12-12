# PCB Carrier Board Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** KiCad 10 project of a 2-layer carrier PCB for ESP32-C3 SuperMini + DFPlayer Mini, with Gerber for JLCPCB, schematic PDF and BOM, ERC/DRC clean.

**Architecture:** No GUI. One Python module `design.py` is the single source of truth (parts, pins, nets, placement, tracks). `gen_sch.py` and `gen_pcb.py` write `.kicad_sch` / `.kicad_pcb` as s-expression text; symbols are written by us, footprints are copied from the KiCad flatpak library through a tiny s-expression parser. `kicad-cli` (flatpak) does ERC, DRC with schematic parity, and all exports. A `Makefile` ties it together.

**Tech Stack:** Python 3.12 (stdlib only, `unittest`), KiCad 10.0.8 flatpak `org.kicad.KiCad`, `kicad-cli`.

**Spec:** `docs/superpowers/specs/2026-11-23-pcb-carrier-design.md`

## Global Constraints

- Branch `feat/pcb-carrier`; small commits, English imperative subject, Ukrainian body if needed.
- Output dir `hardware/air_alert_carrier/`; generated KiCad files are committed, `build/` inside it (gerber tmp, pdf, zip, reports) is not, except the final deliverables `gerber.zip`, `schematic.pdf`, `bom.csv`.
- Tool invocation: `flatpak run --command=kicad-cli org.kicad.KiCad ...` (wrap as `KICAD_CLI` in Makefile).
- Through-hole parts only. Pin headers: female sockets, 2.54 mm.
- Row spacing SuperMini 15.24 mm, DFPlayer 15.24 mm, both as named constants in `design.py` (user must verify with calipers).
- DRC rules: clearance 0.2 mm, min track 0.2 mm, min via drill 0.3 mm / dia 0.6 mm, signal track 0.25 mm, power track 0.5 mm.
- Connections exactly as the table in `docs/hardware/pcb-brief.md`; GPIO numbers from `main/Kconfig.projbuild`.
- Comments in each file in one language (Ukrainian or English).

## Review Focus

1. SuperMini pin order and row spacing differ between clones: the footprint/pinout must be clearly labelled on silkscreen and in README so a mismatch is caught before soldering. Test: `test_design.py::test_supermini_pinout_matches_brief` pins the pin-name→socket-pin map used by both generators (Task 2).
2. The 1 kΩ resistor must be in the GPIO1→DFP RX line only, not in the RX←TX line. Test: `test_design.py::test_uart_tx_goes_through_r1` (Task 2).
3. Audio jack TIP/RING/SLEEVE mapping: a swapped SLEEVE would short DAC to GND. Test: `test_design.py::test_audio_jack_mapping` (Task 2).
4. Unrouted nets silently become a dead board: DRC must report 0 unconnected items, not just 0 errors. Test: Task 6 verification greps `unconnected_items` count = 0 in the JSON report.
5. Mounting holes too close to sockets block M3 screw heads. Test: `test_design.py::test_mounting_hole_keepout` asserts ≥ 3.5 mm from any hole center to any socket pad center (Task 5).

---

### Task 1: Install KiCad 10 flatpak and scaffold the project

**Files:**
- Create: `hardware/air_alert_carrier/Makefile`
- Create: `hardware/air_alert_carrier/.gitignore` (`build/`, `*-backups/`, `fp-info-cache`, `*.kicad_prl`, `*.lck`)
- Create: `hardware/air_alert_carrier/tools/__init__.py` (empty)

**Interfaces:**
- Produces: `KICAD_CLI` make variable; `make erc drc gerber pdf bom test` targets (filled by later tasks); env var `KICAD_SHARE` = `$HOME/.local/share/flatpak/app/org.kicad.KiCad/current/active/files/share/kicad`.

- [ ] **Step 1: Install (user scope, no sudo)**

```bash
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak install --user -y flathub org.kicad.KiCad
```
Expected: download ~600 MB, install ~1.3 GB, exit 0.

- [ ] **Step 2: Verify kicad-cli and library paths**

Run: `flatpak run --command=kicad-cli org.kicad.KiCad version` → `10.0.8`.
Run: `ls $KICAD_SHARE/footprints/Connector_PinSocket_2.54mm.pretty/PinSocket_1x08_P2.54mm_Vertical.kicad_mod $KICAD_SHARE/demos` → files exist. Record the `(version N)` and `(generator_version "...")` strings from one demo `.kicad_sch` and `.kicad_pcb` into `tools/kicad_format.py` as `SCH_VERSION`, `PCB_VERSION`, `GENERATOR_VERSION`.

- [ ] **Step 3: Write Makefile skeleton**

Targets: `test` (`python3 -m unittest discover -s tools -p 'test_*.py'`), `gen` (runs both generators), `erc`, `drc`, `pdf`, `bom`, `gerber`, `all`. `KICAD_CLI ?= flatpak run --command=kicad-cli org.kicad.KiCad`.

- [ ] **Step 4: Commit**

```bash
git add hardware/air_alert_carrier
git commit -m "Scaffold KiCad carrier board project"
```

### Task 2: Design definition (single source of truth)

**Files:**
- Create: `hardware/air_alert_carrier/tools/design.py`
- Test: `hardware/air_alert_carrier/tools/test_design.py`

**Interfaces:**
- Produces:
  - `@dataclass Part: ref:str, value:str, symbol:str, footprint:str, pins:dict[str,str]` (pin number → pin name), `at:tuple[float,float]`, `rot:float` (PCB placement, mm), `sch_at:tuple[float,float]` (schematic placement, mm).
  - `PARTS: list[Part]` with refs `U1` (SuperMini), `U2` (DFPlayer), `R1`, `J1` (audio jack), `J2` (speaker terminal), `J3` (LCD header), `H1..H4` (mounting holes).
  - `NETS: dict[str, list[tuple[str,str]]]` net name → list of (ref, pin number). Net names: `+5V`, `+3V3`, `GND`, `UART_TX`, `UART_TX_R` (after R1), `UART_RX`, `DAC_L`, `DAC_R`, `SPK1`, `SPK2`, `LCD_RST`, `LCD_CE`, `LCD_DC`, `LCD_DIN`, `LCD_CLK`.
  - `TRACKS: list[Track]` with `Track(net:str, layer:str, width:float, points:list[tuple[float,float]])` and `VIAS: list[Via(net, at)]` (empty until Task 6).
  - `BOARD: Board(width=70.0, height=45.0, corner_radius=2.0, holes=[(3.5,3.5),(66.5,3.5),(3.5,41.5),(66.5,41.5)])`.
  - Constants `SUPERMINI_ROW_PITCH = 15.24`, `DFPLAYER_ROW_PITCH = 15.24`.
  - `SUPERMINI_PINS`: pin 1..8 left row top→bottom `5V, GND, 3V3, GPIO4, GPIO3, GPIO2, GPIO1, GPIO0`; pin 9..16 right row bottom→top `GPIO21, GPIO20, GPIO10, GPIO9, GPIO8, GPIO7, GPIO6, GPIO5` (so that U1 pin numbering goes counter-clockwise like a DIP; silkscreen labels every pin name).
  - `DFPLAYER_PINS`: 1..8 `VCC, RX, TX, DAC_R, DAC_L, SPK_1, GND, SPK_2`; 9..16 `IO_1, GND, IO_2, ADKEY_1, ADKEY_2, USB+, USB-, BUSY`.
  - Footprints: U1/U2 use two `Connector_PinSocket_2.54mm:PinSocket_1x08_P2.54mm_Vertical` each, modelled as sub-footprints `U1A/U1B`, `U2A/U2B` via `Part.sub_footprints: list[(suffix, footprint, offset_xy, pin_range)]`; R1 `Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal`; J1 `Connector_Audio:Jack_3.5mm_PJ320D_Horizontal` (pins: 1=SLEEVE, 2=TIP, 3=RING; verify in the .kicad_mod); J2 `TerminalBlock:TerminalBlock_bornier-2_P5.08mm`; J3 `Connector_PinSocket_2.54mm:PinSocket_1x08_P2.54mm_Vertical`; H1..H4 `MountingHole:MountingHole_3.2mm_M3`.

- [ ] **Step 1: Write failing tests**

```python
class DesignTest(unittest.TestCase):
    def test_every_net_has_two_or_more_pins(self): ...
    def test_every_pin_in_nets_exists_on_part(self): ...
    def test_supermini_pinout_matches_brief(self):
        self.assertEqual(part('U1').pins['7'], 'GPIO1'); self.assertEqual(part('U1').pins['8'], 'GPIO0')
        self.assertEqual(part('U1').pins['1'], '5V');   self.assertEqual(part('U1').pins['3'], '3V3')
    def test_uart_tx_goes_through_r1(self):
        self.assertIn(('U1','7'), NETS['UART_TX']); self.assertIn(('R1','1'), NETS['UART_TX'])
        self.assertIn(('R1','2'), NETS['UART_TX_R']); self.assertIn(('U2','2'), NETS['UART_TX_R'])
        self.assertEqual(NETS['UART_RX'], [('U2','3'), ('U1','8')])
    def test_audio_jack_mapping(self):
        # J1 pin numbers per PJ320D footprint: SLEEVE→GND, TIP→DAC_L, RING→DAC_R
        self.assertIn(('J1','1'), NETS['GND']); self.assertIn(('J1','2'), NETS['DAC_L']); self.assertIn(('J1','3'), NETS['DAC_R'])
    def test_lcd_header(self):
        for pin, net in [('1','LCD_RST'),('2','LCD_CE'),('3','LCD_DC'),('4','LCD_DIN'),('5','LCD_CLK'),('6','+3V3'),('7','GND'),('8','GND')]:
            self.assertIn(('J3',pin), NETS[net])
        self.assertIn(('U1','4'), NETS['LCD_RST']); self.assertIn(('U1','11'), NETS['LCD_CE'])
        self.assertIn(('U1','16'), NETS['LCD_DC']); self.assertIn(('U1','14'), NETS['LCD_DIN']); self.assertIn(('U1','15'), NETS['LCD_CLK'])
    def test_power(self):
        self.assertIn(('U2','1'), NETS['+5V']); self.assertIn(('U1','1'), NETS['+5V'])
        for p in [('U1','2'),('U2','7'),('U2','10')]: self.assertIn(p, NETS['GND'])
    def test_mounting_hole_keepout(self): ...  # ≥3.5 mm from hole centre to any socket pad centre (uses placement + 2.54 grid)
```

- [ ] **Step 2: Run, expect ImportError**  `make test`

- [ ] **Step 3: Implement `design.py`** with the data above. PCB placement (mm, board origin top-left): U1 at left with USB-C toward the left edge, U2 right of it, R1 between them, J1 and J2 on the bottom edge, J3 on the top edge, holes at corners. Exact coordinates are the implementer's call; keep everything on a 1.27 mm grid.

- [ ] **Step 4: `make test` → all pass. Commit** `Add carrier board design definition`

### Task 3: S-expression parser and footprint loader

**Files:**
- Create: `tools/sexp.py`, `tools/footprints.py`
- Test: `tools/test_sexp.py`

**Interfaces:**
- Produces: `sexp.parse(text:str) -> list` (nested lists; atoms as `str`, quoted strings as `sexp.Str`), `sexp.dump(node) -> str` (KiCad-style indentation), `footprints.load(lib_fp:str) -> list` (reads `$KICAD_SHARE/footprints/<Lib>.pretty/<Name>.kicad_mod`), `footprints.instantiate(node, ref:str, lib_fp:str, at:(x,y), rot:float, pin_nets:dict[str,(int,str)], layer='F.Cu') -> list` which renames `(footprint "Name")` → `"Lib:Name"`, inserts `(at x y rot)`, sets the `Reference` property text, appends `(net N "name")` to each pad whose number is in `pin_nets`, and gives the footprint a `(uuid ...)`.

- [ ] **Step 1: Tests**: `test_roundtrip_pinsocket` (parse→dump→parse equal), `test_instantiate_sets_nets` (pad "1" has `['net', 3, Str('GND')]`), `test_instantiate_rotates_reference_at` (rot applied to footprint `at`, pads untouched).
- [ ] **Step 2: Run → fail. Step 3: Implement. Step 4: Pass. Commit** `Add s-expression tools and footprint loader`

### Task 4: Schematic generator, ERC, PDF, BOM

**Files:**
- Create: `tools/symbols.py` (our own `lib_symbols` entries), `tools/gen_sch.py`
- Output: `hardware/air_alert_carrier/air_alert_carrier.kicad_sch`, `air_alert_carrier.kicad_pro`
- Test: `tools/test_sch.py`

**Interfaces:**
- Consumes: `design.PARTS`, `design.NETS`, `kicad_format.SCH_VERSION`.
- Produces: `symbols.SYMBOLS: dict[str, str]` symbol id → s-expression text, ids `carrier:ESP32C3_SuperMini` (16 pins, 2 rows), `carrier:DFPlayer_Mini` (16 pins), `carrier:R`, `carrier:AudioJack3` (pins S,T,R = 1,2,3), `carrier:Conn_01x02`, `carrier:Conn_01x08`, `carrier:MountingHole` (no pins); each with `pin_pos(symbol, pin) -> (dx, dy, orientation)`. `gen_sch.main()` writes the schematic: every part placed at `sch_at`, each connected pin gets a 2.54 mm wire stub ending in a `global_label` named after the net; power nets `+5V`, `+3V3`, `GND` use global labels too (no power symbols, so ERC does not demand a PWR_FLAG). Title block: "air_alert carrier", rev "v1", date 2026-11-23. The `.kicad_pro` carries the DRC rules from Global Constraints and net classes `Default` (0.25 mm) and `Power` (0.5 mm, nets `+5V`, `GND`).

- [ ] **Step 1: Test** `test_erc_clean`: run `gen_sch.main()`, then `kicad-cli sch erc --severity-error --exit-code-violations --format json -o build/erc.json`; assert exit 0 and `violations == []`. `test_netlist_matches_design`: `kicad-cli sch export netlist --format kicadxml -o build/net.xml`; parse with `xml.etree`, build `{net: set((ref,pin))}`, assert equal to `design.NETS` (ignore `UART_TX`/`UART_TX_R` naming only if KiCad renames; it should not, labels are explicit).
- [ ] **Step 2: Run → fail. Step 3: Implement `symbols.py`, `gen_sch.py`, write `.kicad_pro`.** Step 4: `make test` pass.
- [ ] **Step 5: `make pdf bom`** → `schematic.pdf` (`kicad-cli sch export pdf`) and `bom.csv` (`kicad-cli sch export bom --fields Reference,Value,Footprint,Qty --group-by Value`). Open the PDF as image (`pdftoppm -png -r 60`) and look at it: labels readable, nothing overlapping.
- [ ] **Step 6: Commit** `Generate schematic, ERC clean`

### Task 5: PCB generator: placement, outline, holes, zones

**Files:**
- Create: `tools/gen_pcb.py`
- Output: `air_alert_carrier.kicad_pcb`
- Test: `tools/test_pcb.py`

**Interfaces:**
- Consumes: `design.*`, `footprints.instantiate`, `kicad_format.PCB_VERSION`.
- Produces: `gen_pcb.main()` writing: `(general)`, `(layers)` 2-layer stack, `(setup)` with design rules, `(net 0 "")` + one `(net N "name")` per design net, footprints (U1A/U1B share ref prefix "U1" with `Reference` text "U1" on U1A and hidden on U1B; same for U2), `Edge.Cuts` rounded rectangle (4 lines + 4 arcs), silkscreen `gr_text`: "air_alert carrier v1", "USB-C →" arrow near U1, per-pin names next to U1/U2/J3 (text size 0.8 mm), two GND zones (F.Cu, B.Cu, fill `(filled_areas_thickness no)`, min thickness 0.25, clearance 0.3, thermal reliefs), tracks/vias from `design.TRACKS/VIAS`.

- [ ] **Step 1: Test** `test_pcb_loads_and_parity`: `gen_pcb.main()`, then `kicad-cli pcb drc --schematic-parity --severity-error --format json -o build/drc.json`; assert the file parsed (exit code 0 or 5 only), `violations` contains no `schematic_parity`-type items, and the only unconnected items are design nets (before routing). `test_pcb_svg_renders`: `kicad-cli pcb export svg --layers F.Cu,B.Cu,Edge.Cuts,F.SilkS -o build/pcb.svg` exit 0.
- [ ] **Step 2: Run → fail. Step 3: Implement.** Step 4: pass. Render `build/top.png` via `kicad-cli pcb render --side top -o build/top.png` and look at it: modules do not overlap, USB-C side of U1 faces the board edge.
- [ ] **Step 5: Commit** `Generate PCB with placement and outline`

### Task 6: Routing

**Files:**
- Modify: `tools/design.py` (`TRACKS`, `VIAS`)
- Test: `tools/test_pcb.py::test_drc_clean`

- [ ] **Step 1: Test** `test_drc_clean`: after `gen_pcb.main()`, `kicad-cli pcb drc --schematic-parity --exit-code-violations --format json -o build/drc.json` exit 0; `len(violations)==0`, `len(unconnected_items)==0`.
- [ ] **Step 2: Run → fail (unconnected).**
- [ ] **Step 3: Add tracks** in `design.py`: signal 0.25 mm, `+5V` 0.5 mm, GND mostly by zones plus explicit 0.5 mm stubs where thermal relief cannot reach. Use F.Cu for mostly-horizontal and B.Cu for mostly-vertical runs; vias 0.6/0.3. Keep DAC_L/DAC_R away from UART_TX. Iterate with `make drc` and the SVG render until clean.
- [ ] **Step 4: `make test` pass. Commit** `Route carrier board, DRC clean`

### Task 7: Deliverables and docs

**Files:**
- Create: `hardware/air_alert_carrier/README.md`, `gerber.zip`, `schematic.pdf`, `bom.csv`
- Modify: `CLAUDE.md` (short "Плата (`hardware/`)" section: what it is, `make all`, verify row pitch), `docs/hardware/pcb-brief.md` (mark decisions: both audio outputs, LCD header kept, no PSU)

- [ ] **Step 1: `make gerber`**: `kicad-cli pcb export gerbers --layers F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts --subtract-soldermask --no-protel-ext -o build/gerber/` (JLCPCB uses Protel ext; so use `--use-drill-file-origin` and keep protel ext: drop `--no-protel-ext`), `kicad-cli pcb export drill --format excellon --excellon-separate-th --generate-map --map-format gerberx2 -o build/gerber/`, then `zip -j gerber.zip build/gerber/*`. Verify: `unzip -l gerber.zip` lists 9 gerbers + 2 drill files + map.
- [ ] **Step 2: README** (Ukrainian): purpose, image `top.png` (commit it, 800 px), connector table (pin → signal), BOM summary, "перед замовленням перевірте крок рядів SuperMini/DFPlayer штангенциркулем (15,24 мм)", how to regenerate (`make all`), how to upload to JLCPCB (2 layers, 1.6 mm, HASL, green).
- [ ] **Step 3: `make all`** from clean → `test`, `erc`, `drc`, `pdf`, `bom`, `gerber` all exit 0.
- [ ] **Step 4: Commit** `Add Gerber, BOM, schematic PDF and README for carrier board`
