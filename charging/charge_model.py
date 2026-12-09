"""Shared helpers: run the CC-CV charge simulation (charge_curve.cc) for the M300 pack."""
import csv, io, json, subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
CELL = json.load(open(HERE / "m300_cell_params.json"))
V_LIM = 12 * 4.2                         # VTC-6 maximum charge voltage, 4.2 V per cell
I_TERM = CELL["capacity_Ah"] * 4 / 20    # C/20 of the 12S4P pack


def run(binary, i_cc, soc0, dt=0.1, cell=None, ns=12, np_=4, v_lim=None, i_term=None):
    """Charge from soc0 to the end of charge; rows of (t_s, soc, current_pack_A).
    Defaults: the M300 pack (12S4P of the DRON-ECM cell)."""
    cell = CELL if cell is None else cell
    v_lim = V_LIM if v_lim is None else v_lim
    i_term = I_TERM if i_term is None else i_term
    out = subprocess.run([binary, str(HERE / "m300_cell_ocv.csv"), str(cell["capacity_Ah"]),
                          str(cell["R0_Ohm"]), str(cell["R1_Ohm"]), str(cell["tau1_s"]),
                          str(i_cc), str(v_lim), str(i_term), str(soc0), str(dt), str(ns), str(np_)],
                         capture_output=True, text=True, check=True).stdout
    return [(float(r["t_s"]), float(r["soc"]), float(r["current_pack_A"]))
            for r in csv.DictReader(io.StringIO(out))]


def time_to(rows, soc):
    """First time at which the state of charge reaches `soc`."""
    return next(t for t, z, _ in rows if z >= soc)
