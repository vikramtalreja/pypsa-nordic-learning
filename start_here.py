"""PyPSA: the smallest meaningful version of our NO2--DK1 market problem.

Install: python -m pip install "pypsa>=1.4,<1.5" highspy pandas
Run:     python start_here.py

Everything is illustrative. MW = instantaneous power, MWh = hourly energy,
EUR/MWh = marginal cost and marginal electricity price.
"""
import pandas as pd       # Defines hourly time-series data and printable tables.
import pypsa              # Builds, optimizes and stores power-system models.

# Model eight one-hour periods. This is synthetic time, not a historical dataset.
hours = pd.date_range("2026-01-01 08:00", periods=8, freq="h")

# Network() is our model object; all components and results live inside it.
n = pypsa.Network()
n.set_snapshots(hours)  # One optimization decision for each hour.

# Carriers label energy technologies. AC here labels electricity buses.
for carrier in ["AC", "wind", "solar", "gas", "clean", "battery"]:
    n.add("Carrier", carrier)

# Bus = a balancing zone where generation + imports = load + exports.
n.add("Bus", "NO2", carrier="AC")
n.add("Bus", "DK1", carrier="AC")

# Load p_set is the required power in MW; it must be served at each hour.
n.add("Load", "Norway demand", bus="NO2",
      p_set=[25, 30, 30, 35, 30, 25, 30, 25])
n.add("Load", "Denmark demand", bus="DK1",
      p_set=[75, 85, 95, 105, 110, 90, 80, 75])

# Generator p_nom is nameplate MW; p_max_pu is hourly availability (0..1).
# Wind marginal_cost = 0 EUR/MWh: PyPSA uses it before expensive generation
# when it can reach demand (without violating network/storage constraints).
n.add("Generator", "NO2 wind", bus="NO2", carrier="wind", p_nom=110,
      p_max_pu=[.9, .7, .5, .2, .1, .3, .8, 1.0], marginal_cost=0)
n.add("Generator", "DK1 solar", bus="DK1", carrier="solar", p_nom=35,
      p_max_pu=[.05, .25, .6, .9, 1, .8, .4, .1], marginal_cost=0)
n.add("Generator", "DK1 gas", bus="DK1", carrier="gas", p_nom=55,
      marginal_cost=85)
n.add("Generator", "DK1 clean backup", bus="DK1", carrier="clean",
      p_nom=150, marginal_cost=165)

# StorageUnit couples MW charging/discharging to its MWh state of charge.
# Its maximum stored energy = p_nom * max_hours = 25*2 = 50 MWh.
# Positive output means discharge; negative output means charging.
n.add("StorageUnit", "DK1 battery", bus="DK1", carrier="battery",
      p_nom=25, max_hours=2, efficiency_store=.9,
      efficiency_dispatch=.9, cyclic_state_of_charge=True)

# Link: a controllable, lossless 30 MW interconnector (NTC approximation).
# p_min_pu=-1 permits flow in BOTH directions, not just NO2 -> DK1.
n.add("Link", "NO2-DK1 HVDC", bus0="NO2", bus1="DK1", carrier="AC",
      p_nom=30, p_min_pu=-1, efficiency=1)

# Optimize total generation costs subject to supply/demand balance,
# generator capacities, storage energy balance and interconnector limits.
status, condition = n.optimize(solver_name="highs")  # HiGHS solves the LP.
if (status, condition) != ("ok", "optimal"):
    raise RuntimeError(f"Optimization failed: {status}, {condition}")

# Read the optimizer's results, available as pandas DataFrames.
result = pd.DataFrame(index=hours)
result["wind_MW"] = n.generators_t.p["NO2 wind"]
result["gas_MW"] = n.generators_t.p["DK1 gas"]
result["battery_MW"] = n.storage_units_t.p["DK1 battery"]
result["battery_energy_MWh"] = n.storage_units_t.state_of_charge["DK1 battery"]
result["NO2_to_DK1_MW"] = n.links_t.p0["NO2-DK1 HVDC"]
result["NO2_price_EUR_MWh"] = n.buses_t.marginal_price["NO2"]
result["DK1_price_EUR_MWh"] = n.buses_t.marginal_price["DK1"]
print(f"Total modeled cost: EUR {n.objective:,.2f}")
print(result.round(2).to_string())

# Try changing Link p_nom from 30 to 500, then rerun.
# Observe whether wind curtailment, gas output and DK1 prices change.
