"""Teste minimo: carrega os modelos SPICE de fabricante e roda um .op.

Objetivo: validar que o ngspice do KiCad aceita os macromodelos PSpice da TI
antes de montar o front-end completo.
"""
import sys, os
sys.path.insert(0, r"C:\Users\conne\.claude\skills\pyspice-simulation\scripts")
import pyspice_env
pyspice_env.setup()

from PySpice.Spice.Netlist import Circuit
from PySpice.Unit import *

MODELS = r"C:\Users\conne\OneDrive\Documentos\KiCad\spice_models"
INA333 = os.path.join(MODELS, "INA333", "INA333.LIB")
LMP7721 = os.path.join(MODELS, "LMP7721", "LMP7721.LIB")
OPA333 = os.path.join(MODELS, "OPA2333", "OPAx333.LIB")

c = Circuit("teste_modelos")
for m in (INA333, LMP7721, OPA333):
    c.include(m)

VCC, VREF = 3.3, 1.65
c.V("cc", "vcc", c.gnd, VCC @ u_V)
c.V("ref", "vref", c.gnd, VREF @ u_V)

# LMP7721 como seguidor
c.V("in1", "in1", "vref", 1 @ u_mV)
c.X("B1", "LMP7721", "in1", "buf1", "vcc", c.gnd, "buf1")

# INA333 com ganho definido por Rg  (G = 1 + 100k/Rg)
c.V("in2", "in2", "vref", 1 @ u_mV)
c.X("IA", "INA333", "in2", "vref", "vcc", c.gnd, "outia", "vref", "rgp", "rgn")
c.R("g", "rgp", "rgn", 1 @ u_kOhm)

# OPAx333 como seguidor
c.X("F1", "OPAx333", "outia", "outf", "vcc", c.gnd, "outf")

sim = c.simulator(temperature=25, nominal_temperature=25)
op = sim.operating_point()
for n in ("buf1", "outia", "outf"):
    print(f"  V({n}) = {float(op.nodes[n]):.6f} V")
print("\nGanho INA333 esperado = 1 + 100k/1k = 101  ->  "
      f"Vout-Vref = {(float(op.nodes['outia']) - VREF)*1e3:.3f} mV (esperado ~101 mV)")
print("OK: os tres macromodelos rodaram no ngspice.")
