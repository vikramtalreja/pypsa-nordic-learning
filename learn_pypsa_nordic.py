"""A SMALL BUT COMPLETE PyPSA LEARNING MODEL (PyPSA 1.4.x)

Problem: operate an illustrative 2-zone Nordic electricity market for 8 one-hour
periods. Compare free trade, a constrained HVDC interconnector, a CO2 cap, and
optional new solar investment.

What this one script teaches:
  - Network, snapshots, buses, carriers, loads, generators, storage, links
  - Economic dispatch and the objective function
  - Zonal marginal prices, congestion, renewable curtailment, load shedding
  - Battery arbitrage and simplified hydro-reservoir scheduling
  - An aggregate emissions constraint and its shadow price
  - Capacity-expansion decisions, scenario analysis, CSV export and a chart

ALL data and prices are illustrative; nothing here is a calibrated Nordic model.

INSTALL:
    python -m pip install "pypsa>=1.4,<1.5" highspy pandas matplotlib
RUN:
    python learn_pypsa_nordic.py

UNIT CONVENTIONS:
  Power MW; energy MWh; time step 1 hour; costs EUR and EUR/MWh;
  fuel emissions tCO2/MWh_fuel; marginal prices EUR/MWh.
  Since each step lasts 1 hour, MW * 1 hour = MWh.

CORE MODEL:
    minimize sum_over_hours(generation_MW * marginal_cost_EUR_per_MWh * 1h)
             + sum_of_new_capacity_MW * period_capital_cost_EUR_per_MW

    subject to: balance at each zone, generator availability, link capacity,
    storage energy evolution, CO2 cap, and build bounds.
"""

from pathlib import Path

import matplotlib.pyplot as plt  # Only for the optional output chart.
import pandas as pd              # Time indices, timeseries, CSV and tables.
import pypsa                     # Components and optimization model.


# 8 synthetic, hourly periods. Time-zone naive ON PURPOSE for this tiny demo.
# For real Nordic market data, establish and validate a consistent UTC timeline.
HOURS = pd.date_range("2026-01-01 08:00", periods=8, freq="h")

# Capacity factors are unitless fractions (0 to 1) of installed generation MW.
WIND_AVAIL = [0.90, 0.70, 0.50, 0.20, 0.10, 0.30, 0.80, 1.00]
SOLAR_AVAIL = [0.05, 0.25, 0.60, 0.90, 1.00, 0.80, 0.40, 0.10]

# Hourly electricity demands (MW), treated as inflexible in this simple example.
NO2_LOAD = [25, 30, 30, 35, 30, 25, 30, 25]
DK1_LOAD = [75, 85, 95, 105, 110, 90, 80, 75]

# Exogenous energy entering a Norwegian hydro reservoir, expressed as MW
# over each 1h time step (equivalent to MWh of stored energy per step).
HYDRO_INFLOW = [3, 3, 5, 6, 6, 5, 4, 3]

# Everything written here is assumed to be in this folder's 'outputs' directory.
OUT = Path(__file__).resolve().parent / "outputs"


def make_network(transfer_mw=30, co2_cap_t=None, build_solar=False):
    """Construct ONE consistent optimization problem with selectable policies.

    Arguments change inputs BEFORE solving. No results are hard-coded.

    transfer_mw: absolute MW limit on NO2 <-> DK1 exchange.
    co2_cap_t: upper bound on gas-related CO2 during these 8 hours, or None.
    build_solar: if True, optimize how much NEW DK1 solar capacity to build.
    """
    # 1) CREATE A NETWORK: central PyPSA object holding all model data/results.
    n = pypsa.Network()

    # 2) TIME DIMENSION: each snapshot is one optimization time step.
    n.set_snapshots(HOURS)

    # In this example, snapshot weights are one hour each (default = 1).
    # With 15-minute steps, the correct objective/generator/store weight is 0.25.
    n.snapshot_weightings.loc[:, ["objective", "generators", "stores"]] = 1.0

    # 3) CARRIERS: technology or energy-source metadata. Gas emits CO2.
    # Define a gas emission intensity *per MWh of input fuel*.
    # Gas generator efficiency 0.5 below -> 0.20 / 0.50 = 0.40 tCO2/MWhe.
    for name, intensity in {
        "AC": 0.0, "wind": 0.0, "solar": 0.0, "hydro": 0.0,
        "battery": 0.0, "gas": 0.20, "clean_firm": 0.0,
        "unserved_load": 0.0,
    }.items():
        n.add("Carrier", name, co2_emissions=intensity)

    # 4) BUSES: market areas where injections and withdrawals must balance.
    # They are *zones*, NOT individual electrical substations.
    n.add("Bus", "NO2", carrier="AC")
    n.add("Bus", "DK1", carrier="AC")

    # 5) LOADS: fixed power consumption for every snapshot (MW).
    # Internally, PyPSA enforces net injection = withdrawal at each bus.
    n.add("Load", "NO2 demand", bus="NO2", p_set=NO2_LOAD)
    n.add("Load", "DK1 demand", bus="DK1", p_set=DK1_LOAD)

    # 6) GENERATORS: p_nom = installed MW; marginal_cost = EUR/MWh produced.
    # p_max_pu is the time-varying fraction of capacity that is available.
    # PyPSA decides how much of the available wind / solar is actually used.
    n.add("Generator", "NO2 wind", bus="NO2", carrier="wind",
          p_nom=110, p_max_pu=WIND_AVAIL, marginal_cost=0)
    n.add("Generator", "DK1 solar", bus="DK1", carrier="solar",
          p_nom=35, p_max_pu=SOLAR_AVAIL, marginal_cost=0)

    # Gas is cheap enough to run before our *illustrative* clean firm backup,
    # but it releases 0.40 tCO2 per MWh of electricity output.
    n.add("Generator", "DK1 gas", bus="DK1", carrier="gas",
          p_nom=55, efficiency=0.5, marginal_cost=85)

    # This abstract clean firm generator stands for an expensive zero-carbon
    # supply option, NOT a claim about actual Nordic plant costs/availability.
    n.add("Generator", "DK1 clean firm", bus="DK1", carrier="clean_firm",
          p_nom=150, marginal_cost=165)

    # Load-shedding slack: this is NOT a real generator. When dispatched,
    # it represents electricity demand that could not be served. Its VERY high
    # penalty keeps the optimization feasible while strongly discouraging it.
    # An electricity market with truly inelastic demand would omit this slack
    # and report infeasibility when demand cannot be met.
    n.add("Generator", "DK1 unserved", bus="DK1", carrier="unserved_load",
          p_nom=1000, marginal_cost=10_000)

    # 7) STORAGE UNIT A: Norwegian hydro reservoir (simplified energy model).
    #   Turbine power = 35 MW; reservoir energy capacity = 35*4 = 140 MWh.
    #   Initial stored energy = 75 MWh, plus HYDRO_INFLOW each hour.
    #   p_min_pu=0 forbids pumping electricity into an ordinary hydro reservoir.
    #   The optimizer chooses WHEN to release the water, at most 35 MW.
    #   IMPORTANT: no ending-reservoir target or salvage water value is imposed;
    #   a production study should add a defensible terminal-water condition.
    n.add("StorageUnit", "NO2 hydro", bus="NO2", carrier="hydro",
          p_nom=35, max_hours=4, state_of_charge_initial=75,
          cyclic_state_of_charge=False, p_min_pu=0,
          inflow=HYDRO_INFLOW, efficiency_dispatch=0.95,
          marginal_cost=10)

    # 8) STORAGE UNIT B: battery with energy capacity 25 MW * 2 h = 50 MWh.
    #   Negative net p = CHARGING, positive net p = DISCHARGING.
    #   Round-trip efficiency = 0.90 * 0.90 = 81%.
    #   Cyclic SOC means the battery cannot obtain 'free' net energy by ending
    #   the simulation with a different energy balance from its starting SOC.
    n.add("StorageUnit", "DK1 battery", bus="DK1", carrier="battery",
          p_nom=25, max_hours=2, efficiency_store=0.90,
          efficiency_dispatch=0.90, cyclic_state_of_charge=True)

    # 9) LINK: transport/market interconnector, NO2 -> DK1 by sign convention.
    #   Link has an NTC-style MW transfer limit. With p_min_pu=-1,
    #   exports can reverse direction. efficiency=1 gives no energy losses.
    #   This is NOT an AC power-flow or physical stability calculation.
    n.add("Link", "NO2-DK1 HVDC", bus0="NO2", bus1="DK1",
          carrier="AC", p_nom=transfer_mw, p_min_pu=-1,
          efficiency=1.0, marginal_cost=0)

    # 10) GLOBAL CO2 CAP: one restriction across *all* hours.
    # The LP counts gas dispatch (MWh) / efficiency * fuel emission factor.
    # This is an additional CONSTRAINT; the cost objective remains unchanged.
    if co2_cap_t is not None:
        n.add("GlobalConstraint", "Eight-hour CO2 budget",
              type="primary_energy", carrier_attribute="co2_emissions",
              sense="<=", constant=float(co2_cap_t))

    # 11) CAPACITY EXPANSION: make NEW solar MW a decision variable.
    # p_nom_extendable allows the solver to choose p_nom_opt <= p_nom_max.
    # capital_cost = EUR/MW *for the model's entire 8-hour period*.
    # The unusually low number is deliberately illustrative; do NOT treat
    # this as a real solar CAPEX or compare it directly with annualized costs.
    if build_solar:
        n.add("Generator", "DK1 new solar", bus="DK1", carrier="solar",
              p_nom_extendable=True, p_nom_min=0, p_nom_max=80,
              p_max_pu=SOLAR_AVAIL, marginal_cost=0, capital_cost=120)

    return n


def solve(n, scenario):
    """Build and solve PyPSA's optimization model using the HiGHS LP solver."""
    # n.optimize() builds the Linopy model, calls HiGHS, and writes results to n.
    status, termination = n.optimize(solver_name="highs")
    if status != "ok" or termination != "optimal":
        raise RuntimeError(f"{scenario}: solve failed: {status}, {termination}")
    return n


def gas_co2(n):
    """Recalculate gas emissions from dispatch to independently check the cap."""
    gas_mwh = n.generators_t.p["DK1 gas"].sum()  # 1-hour snapshots.
    return float(gas_mwh / n.generators.at["DK1 gas", "efficiency"]
                 * n.carriers.at["gas", "co2_emissions"])


def hourly_results(n):
    """Collect the main solved variables into ONE easy-to-read pandas table."""
    wind_possible = 110 * pd.Series(WIND_AVAIL, index=n.snapshots)
    wind_used = n.generators_t.p["NO2 wind"]

    data = pd.DataFrame(index=n.snapshots)
    data.index.name = "hour"
    data["NO2_demand_MW"] = n.loads_t.p_set["NO2 demand"]
    data["DK1_demand_MW"] = n.loads_t.p_set["DK1 demand"]
    data["wind_MW"] = wind_used
    data["wind_curtailed_MW"] = (wind_possible - wind_used).clip(lower=0)
    data["existing_solar_MW"] = n.generators_t.p["DK1 solar"]
    if "DK1 new solar" in n.generators.index:
        data["new_solar_MW"] = n.generators_t.p["DK1 new solar"]
    data["gas_MW"] = n.generators_t.p["DK1 gas"]
    data["clean_firm_MW"] = n.generators_t.p["DK1 clean firm"]
    data["hydro_MW"] = n.storage_units_t.p["NO2 hydro"]
    data["hydro_SOC_MWh"] = n.storage_units_t.state_of_charge["NO2 hydro"]
    data["battery_MW"] = n.storage_units_t.p["DK1 battery"]
    data["battery_SOC_MWh"] = n.storage_units_t.state_of_charge["DK1 battery"]
    data["NO2_to_DK1_MW"] = n.links_t.p0["NO2-DK1 HVDC"]
    data["NO2_price_EUR_per_MWh"] = n.buses_t.marginal_price["NO2"]
    data["DK1_price_EUR_per_MWh"] = n.buses_t.marginal_price["DK1"]
    data["unserved_MW"] = n.generators_t.p["DK1 unserved"]
    return data


def summary_row(label, n):
    """Produce economic, physical and reliability KPIs for each scenario."""
    h = hourly_results(n)
    new_solar_mw = (float(n.generators.at["DK1 new solar", "p_nom_opt"])
                    if "DK1 new solar" in n.generators.index else 0.0)
    return {
        "scenario": label,
        "objective_EUR": float(n.objective),
        "gas_MWh": float(h["gas_MW"].sum()),
        "CO2_t": gas_co2(n),
        "wind_curtailment_MWh": float(h["wind_curtailed_MW"].sum()),
        "hydro_generation_MWh": float(h["hydro_MW"].sum()),
        "battery_discharge_MWh": float(h["battery_MW"].clip(lower=0).sum()),
        "unserved_MWh": float(h["unserved_MW"].sum()),
        "mean_DK1_price_EUR_per_MWh": float(h["DK1_price_EUR_per_MWh"].mean()),
        "new_solar_MW": new_solar_mw,
    }


def main():
    """Run four experiments on the SAME problem, print and export results."""
    OUT.mkdir(exist_ok=True)

    # SCENARIO A: 500 MW interconnection is effectively unconstrained here.
    # The larger network can share cheaper generation more freely.
    a = solve(make_network(transfer_mw=500), "A: uncongested")

    # SCENARIO B: 30 MW HVDC limit, all other inputs unchanged.
    # Wind may be curtailed while gas runs in DK1: a congestion effect.
    b = solve(make_network(transfer_mw=30), "B: congested")

    # SCENARIO C: require emissions to be 70% of the *solved* B baseline.
    # An endogenous (relative) cap makes it binding for this teaching model.
    emissions_limit = 0.70 * gas_co2(b)
    c = solve(make_network(transfer_mw=30, co2_cap_t=emissions_limit),
              "C: congested + CO2 cap")

    # SCENARIO D: Same carbon cap, but let the optimizer build solar in DK1.
    # No real-world investment claim: its cost is scaled to this 8h horizon.
    d = solve(make_network(transfer_mw=30, co2_cap_t=emissions_limit,
                           build_solar=True), "D: CO2 cap + solar investment")

    cases = {
        "A_uncongested": a,
        "B_congested": b,
        "C_carbon_cap": c,
        "D_investment": d,
    }

    # MODEL INSPECTION: the static component tables are pandas DataFrames.
    print("\n=== INPUT TABLES FOR SCENARIO B ===")
    print("\nGenerator specifications:\n", b.generators[["bus", "p_nom", "marginal_cost"]])
    print("\nStorage specifications:\n", b.storage_units[["bus", "p_nom", "max_hours"]])

    # After solving, *_t provides time-series outputs; 'mu' means shadow price.
    for label, model in cases.items():
        result = hourly_results(model)
        result.to_csv(OUT / f"{label}_hourly.csv", float_format="%.5f")
        print(f"\n=== {label} ===")
        print(result[["wind_MW", "gas_MW", "hydro_MW", "battery_MW",
                      "NO2_to_DK1_MW", "NO2_price_EUR_per_MWh",
                      "DK1_price_EUR_per_MWh"]].round(1).to_string())

    # Summary across the four counterfactual simulations.
    summary = pd.DataFrame([summary_row(label, model)
                            for label, model in cases.items()])
    summary.to_csv(OUT / "scenario_summary.csv", index=False)
    print("\n=== SCENARIO SUMMARY ===")
    print(summary.round(2).to_string(index=False))
    print(f"\nCO2 limit in C and D: {emissions_limit:.2f} tCO2")

    # A binding global emissions constraint has a dual in EUR/tCO2.
    # Its sign follows PyPSA/solver constraint conventions; for a <= limit,
    # a tighter cap typically increases cost. Avoid interpreting it as an
    # observed market carbon allowance price.
    print("C: CO2-cap dual (solver sign convention):",
          c.global_constraints.at["Eight-hour CO2 budget", "mu"])

    # A useful consistency check: supply reliability and policy enforcement.
    for label, model in cases.items():
        assert hourly_results(model)["unserved_MW"].sum() < 1e-5, label
    for model in (c, d):
        assert gas_co2(model) <= emissions_limit + 1e-5

    # PLOT: time-dependent marginal prices at DK1 in all four cases.
    prices = pd.DataFrame({name: model.buses_t.marginal_price["DK1"]
                           for name, model in cases.items()})
    ax = prices.plot(marker="o", title="Illustrative DK1 marginal prices")
    ax.set(xlabel="Hour", ylabel="EUR/MWh")
    ax.figure.tight_layout()
    ax.figure.savefig(OUT / "dk1_prices.png", dpi=170)
    plt.close(ax.figure)

    print(f"\nCSV tables and a price figure saved in: {OUT}")
    print("REMEMBER: this is zonal economic dispatch, not nonlinear AC power flow.")


# This guard runs main() when the file is executed, but not when imported.
if __name__ == "__main__":
    main()
