"""KiCad file-format constants and paths for the flatpak install."""
import glob
import os

# Schematic is written in the KiCad 9 format and normalised by `kicad-cli sch upgrade`.
SCH_VERSION = 20250114
GENERATOR = "air_alert_carrier"
GENERATOR_VERSION = "9.0"

_FLATPAK_RT = os.path.expanduser("~/.local/share/flatpak/runtime")
_FP_GLOB = os.path.join(_FLATPAK_RT, "org.kicad.KiCad.Library.Footprints/x86_64/stable/active/files/footprints")
_SANDBOX_FP = "/app/extensions/Library/footprints"   # шлях усередині flatpak-пісочниці (pcbnew python)
if os.environ.get("KICAD_FP_LIB"):
    FP_LIB_DIR = os.environ["KICAD_FP_LIB"]
elif os.environ.get("FLATPAK_ID") == "org.kicad.KiCad":
    FP_LIB_DIR = _SANDBOX_FP
else:
    FP_LIB_DIR = (glob.glob(_FP_GLOB) or [_FP_GLOB])[0]


def footprint_path(lib_fp: str) -> str:
    """'Lib:Name' -> absolute path of the .kicad_mod file."""
    lib, name = lib_fp.split(":", 1)
    return os.path.join(FP_LIB_DIR, lib + ".pretty", name + ".kicad_mod")
