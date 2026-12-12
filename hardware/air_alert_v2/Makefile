# Плати air_alert v2 (BASE, GSM): усе без GUI через kicad-cli (flatpak org.kicad.KiCad).
# make all              обидві плати; make BOARD=base all  одна плата
KICAD_CLI ?= flatpak run --command=kicad-cli org.kicad.KiCad
KICAD_PY  ?= flatpak run --command=python3 org.kicad.KiCad
PY        ?= python3
BOARDS    := base gsm
BOARD     ?=
BUILD     := build

ifeq ($(BOARD),)
.PHONY: all test
all:
	$(PY) -m unittest tools.test_sexp tools.test_stabilize tools.test_design -v
	for b in $(BOARDS); do $(MAKE) BOARD=$$b outputs || exit 1; done
	AA_BOARDS="$(BOARDS)" $(PY) -m unittest tools.test_sch tools.test_pcb -v
test:
	$(PY) -m unittest tools.test_sexp tools.test_stabilize tools.test_design tools.test_sch -v
	AA_BOARDS="$(BOARDS)" $(PY) -m unittest tools.test_pcb -v
else
NAME := air_alert_$(BOARD)
DIR  := $(BOARD)
SCH  := $(DIR)/$(NAME).kicad_sch
PCB  := $(DIR)/$(NAME).kicad_pcb
OUT  := $(BUILD)/$(BOARD)

.PHONY: all test gen sch pcb erc drc outputs pdf bom gerber render

all: test outputs

test:
	AA_BOARDS=$(BOARD) $(PY) -m unittest tools.test_design tools.test_sch tools.test_pcb -v

gen: sch pcb

sch:
	$(PY) -m tools.gen_sch $(BOARD)

pcb: sch
	$(KICAD_PY) -m tools.gen_pcb $(BOARD)

$(OUT):
	mkdir -p $(OUT)

erc: sch | $(OUT)
	$(KICAD_CLI) sch erc --severity-error --exit-code-violations --format json -o $(OUT)/erc.json $(SCH)

drc: pcb | $(OUT)
	$(KICAD_CLI) pcb drc --schematic-parity --severity-error --exit-code-violations --format json -o $(OUT)/drc.json $(PCB)

outputs: erc drc pdf bom gerber $(DIR)/top.png

pdf: sch
	$(KICAD_CLI) sch export pdf -o $(DIR)/schematic.pdf $(SCH)

bom: sch
	$(KICAD_CLI) sch export bom --fields Reference,Value,Footprint,QUANTITY --labels Reference,Value,Footprint,Qty --group-by Value -o $(DIR)/bom.csv $(SCH)

gerber: pcb | $(OUT)
	rm -rf $(OUT)/gerber && mkdir -p $(OUT)/gerber
	$(KICAD_CLI) pcb export gerbers --layers F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts --subtract-soldermask --use-drill-file-origin -o $(OUT)/gerber/ $(PCB)
	$(KICAD_CLI) pcb export drill --format excellon --excellon-separate-th --generate-map --map-format gerberx2 -o $(OUT)/gerber/ $(PCB)
	rm -f $(DIR)/gerber.zip && zip -jq $(DIR)/gerber.zip $(OUT)/gerber/*

$(DIR)/top.png: pcb
	$(KICAD_CLI) pcb render --side top --width 900 --height 700 --zoom 1.0 -o $(DIR)/top.png $(PCB)

render: pcb | $(OUT)
	$(KICAD_CLI) pcb render --side top --width 1600 --height 1200 -o $(OUT)/top.png $(PCB)
	$(KICAD_CLI) pcb render --side bottom --width 1600 --height 1200 -o $(OUT)/bottom.png $(PCB)
endif

clean:
	rm -rf $(BUILD)
