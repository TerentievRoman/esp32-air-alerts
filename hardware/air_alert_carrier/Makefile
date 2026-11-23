# Плата-носій air_alert: усе без GUI через kicad-cli (flatpak org.kicad.KiCad).
KICAD_CLI ?= flatpak run --command=kicad-cli org.kicad.KiCad
KICAD_PY  ?= flatpak run --command=python3 org.kicad.KiCad
PY        ?= python3
NAME      := air_alert_carrier
SCH       := $(NAME).kicad_sch
PCB       := $(NAME).kicad_pcb
BUILD     := build

.PHONY: all test gen sch pcb erc drc pdf bom gerber render clean

all: test erc drc pdf bom gerber top.png

test:
	$(PY) -m unittest discover -s tools -p 'test_*.py' -v

gen: sch pcb

sch:
	$(PY) -m tools.gen_sch

pcb:
	$(KICAD_PY) -m tools.gen_pcb

$(BUILD):
	mkdir -p $(BUILD)

erc: sch | $(BUILD)
	$(KICAD_CLI) sch erc --severity-error --exit-code-violations --format json -o $(BUILD)/erc.json $(SCH)

drc: pcb | $(BUILD)
	$(KICAD_CLI) pcb drc --schematic-parity --severity-error --exit-code-violations --format json -o $(BUILD)/drc.json $(PCB)

pdf: sch | $(BUILD)
	$(KICAD_CLI) sch export pdf -o schematic.pdf $(SCH)

bom: sch | $(BUILD)
	$(KICAD_CLI) sch export bom --fields Reference,Value,Footprint,QUANTITY --labels Reference,Value,Footprint,Qty --group-by Value -o bom.csv $(SCH)

gerber: pcb | $(BUILD)
	rm -rf $(BUILD)/gerber && mkdir -p $(BUILD)/gerber
	$(KICAD_CLI) pcb export gerbers --layers F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts --subtract-soldermask --use-drill-file-origin -o $(BUILD)/gerber/ $(PCB)
	$(KICAD_CLI) pcb export drill --format excellon --excellon-separate-th --generate-map --map-format gerberx2 -o $(BUILD)/gerber/ $(PCB)
	rm -f gerber.zip && zip -jq gerber.zip $(BUILD)/gerber/*

top.png: $(PCB)
	$(KICAD_CLI) pcb render --side top --width 800 --height 500 --zoom 1.3 -o top.png $(PCB)

render: pcb | $(BUILD)
	$(KICAD_CLI) pcb render --side top --width 1600 --height 1000 -o $(BUILD)/top.png $(PCB)
	$(KICAD_CLI) pcb render --side bottom --width 1600 --height 1000 -o $(BUILD)/bottom.png $(PCB)

clean:
	rm -rf $(BUILD)
