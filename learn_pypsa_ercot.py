"""Learn ERCOT-style NODAL pricing with PyPSA, then contrast ZONAL pricing.

Run: python learn_pypsa_ercot.py  (after pip install -r requirements.txt)

All values and node names are INVENTED teaching examples. NOT an ERCOT model.
Snapshots are HOURLY, not ERCOT's typical five-minute real-time SCED runs.

Three-node WEST--NORTH--EAST triangle:
 * Wind in NORTH, low-cost gas in WEST, more expensive gas in EAST.
 * Three AC lines: power distributes according to KVL and reactances.
 * Constraints cause individual locational marginal prices (LMPs).
 * Aggregating WEST + NORTH into a fake "zone" hides internal congestion.

MINIMIZE  sum_(t,g)  marginal_cost_g * generation_g,t * 1 hour
subject to:
  Node i balance: sum(gen at i) - demand_i = net outgoing line flow
  DC power flow: F_(i,j) ~= (theta_i - theta_j) / x_ij
  Line ratings: -s_nom_line <= F_line <= s_nom_line
  Gen limits: 0 <= p_g,t <= p_nom_g * availability_g,t
  Nodal LMP: dual variable of node balance, USD/MWh

PyPSA uses internally consistent power base units. The simple independent
PTDF check below uses RELATIVE reactances (all buses have the same voltage).
Our lossless DC OPF excludes marginal losses, voltage/reactive power, unit
commitment, reserve co-optimization, outages/security margins, scarcity
adders, actual ERCOT settlement-point formulas and wholesale bidding.
"""

from pathlib import Path

import matplotlib.pyplot as plt  # Compare results visually.
import numpy as np               # Calculate an independent PTDF matrix.
import pandas as pd              # Time series and CSV output tables.
import pypsa                     # Network components and linear optimization.

HOURS = pd.date_range("2026-07-15 14:00", periods=4, freq="h")
WEST, NORTH, EAST = "WEST_TX", "NORTH_TX", "EAST_TX"
BUSES = (WEST, NORTH, EAST)

# Fixed demand in MW, in the order of HOURS. Toy data, not Texas measurements.
LOADS_MW = {
    WEST: [20, 25, 20, 20],
    NORTH: [25, 30, 35, 30],
    EAST: [135, 160, 155, 145],
}
WIND_CAPACITY_MW = 85
WIND_CF = [0.75, 0.45, 0.25, 0.85]  # Fractions of nameplate wind power.

# AC lines: name, from bus, to bus, reactance in ohms, rating in MW.
# Triangle = a MESH; unlike independent Link transfers, KVL determines flows.
LINES = (
    ("WEST_NORTH", WEST, NORTH, 8.0, 25.0),
    ("NORTH_EAST", NORTH, EAST, 10.0, 40.0),
    ("WEST_EAST", WEST, EAST, 14.0, 60.0),
)
OUT = Path(__file__).resolve().parent / "outputs"


def make_nodal_network(congested=True, outage=False):
    """Create a three-bus network with passive AC transmission.

    congested=False: raise all thermal limits to 10000 MW, holding x constant.
    outage=True: DELETE WEST_EAST from topology. Do NOT merely set its limit
    to zero; that would retain an incorrect angle/KVL relationship.
    This is post-outage *redispatch*, not simultaneous N-1-secure scheduling.
    """
    n = pypsa.Network()  # All static and time-dependent model data live here.
    n.set_snapshots(HOURS)  # Four hourly optimization decision periods.
    n.snapshot_weightings.loc[:, ["objective", "generators", "stores"]] = 1.0

    # Carriers label technologies. The exact same PyPSA Bus can represent
    # an individual physical node OR a full zone, depending on model design.
    for carrier in ("AC", "wind", "gas"):
        n.add("Carrier", carrier)
    for bus in BUSES:
        n.add("Bus", bus, carrier="AC", v_nom=345)  # Common voltage kV.

    # Fixed electricity demand. p_set is in MW for each snapshot.
    for bus in BUSES:
        n.add("Load", bus + "_DEMAND", bus=bus, p_set=LOADS_MW[bus])

    # p_nom: available installed MW; marginal_cost: USD/MWh output.
    # Cheap WEST_GAS cannot always reach EAST because of line constraints.
    n.add("Generator", "WEST_GAS", bus=WEST, carrier="gas",
          p_nom=220, marginal_cost=32)
    n.add("Generator", "NORTH_WIND", bus=NORTH, carrier="wind",
          p_nom=WIND_CAPACITY_MW, p_max_pu=WIND_CF, marginal_cost=0)
    n.add("Generator", "NORTH_GAS", bus=NORTH, carrier="gas",
          p_nom=95, marginal_cost=75)
    n.add("Generator", "EAST_GAS", bus=EAST, carrier="gas",
          p_nom=270, marginal_cost=115)

    # Passive "Line" components impose KVL and power-flow relationships.
    # Resistance r=0 removes line losses for our simplified linear OPF.
    # s_nom is a thermal MVA rating; with active-power-only DC flow, treat
    # that constraint approximately as MW, NOT a full AC security assessment.
    for name, bus0, bus1, x_ohms, rating_mw in LINES:
        if outage and name == "WEST_EAST":
            continue
        n.add("Line", name, bus0=bus0, bus1=bus1, r=0.0, x=x_ohms,
              s_nom=rating_mw if congested else 10_000)
    return n


def make_zonal_network():
    """Construct an intentionally coarse two-zone TRANSPORT approximation.

    This is only an illustrative Nordic-style aggregation. Real EU day-ahead
    coupling is more involved; ERCOT load-zone settlement points are not
    obtained by resolving the network with merged physical buses.
    """
    n = pypsa.Network()
    n.set_snapshots(HOURS)
    n.snapshot_weightings.loc[:, ["objective", "generators", "stores"]] = 1.0
    for carrier in ("AC", "wind", "gas"):
        n.add("Carrier", carrier)
    n.add("Bus", "WEST_NORTH_ZONE", carrier="AC")
    n.add("Bus", "EAST_ZONE", carrier="AC")

    # Merge WEST and NORTH loads, but do not change total demand.
    n.add("Load", "WEST_NORTH_DEMAND", bus="WEST_NORTH_ZONE",
          p_set=[w + no for w, no in
                 zip(LOADS_MW[WEST], LOADS_MW[NORTH])])
    n.add("Load", "EAST_DEMAND", bus="EAST_ZONE", p_set=LOADS_MW[EAST])

    # Crucially, keep all four generators at EXACTLY the same costs/capacities
    # as the nodal cases, but merge their physical locations into one zone.
    n.add("Generator", "WEST_GAS", bus="WEST_NORTH_ZONE",
          carrier="gas", p_nom=220, marginal_cost=32)
    n.add("Generator", "NORTH_WIND", bus="WEST_NORTH_ZONE",
          carrier="wind", p_nom=WIND_CAPACITY_MW,
          p_max_pu=WIND_CF, marginal_cost=0)
    n.add("Generator", "NORTH_GAS", bus="WEST_NORTH_ZONE",
          carrier="gas", p_nom=95, marginal_cost=75)
    n.add("Generator", "EAST_GAS", bus="EAST_ZONE",
          carrier="gas", p_nom=270, marginal_cost=115)

    # A controllable Link approximates a cross-zonal net transfer capacity.
    # 100 MW = 40+60 MW of the physical east-facing line ratings.
    # Summing ratings does NOT establish a feasible NTC in a real grid!
    # Link ignores internal WEST--NORTH constraint and KVL loop flows.
    n.add("Link", "ZONAL_NTC", bus0="WEST_NORTH_ZONE", bus1="EAST_ZONE",
          p_nom=100, p_min_pu=-1, efficiency=1)
    return n


def solve(n, name):
    """Let PyPSA construct a linear model (Linopy) and solve with HiGHS."""
    status, termination = n.optimize(solver_name="highs")
    if (status, termination) != ("ok", "optimal"):
        raise RuntimeError(f"{name}: {status}, {termination}")
    return n


def build_ptdf(n, reference_bus=EAST):
    """Compute PTDF[line, injection bus] for +1 MW at bus and -1 MW at EAST.

    A[line, from]=+1; A[line, to]=-1. Bbus=A.T*diag(1/x)*A.
    Remove the reference row/column, then solve Bbus*angle=injections.
    DC flows are diag(1/x)*A*angle. Same nominal voltage means common base
    factors cancel. This is a pedagogical PTDF, NOT ERCOT SCED shift factors.
    """
    bus_names = list(n.buses.index)
    line_names = list(n.lines.index)
    a = np.zeros((len(line_names), len(bus_names)))
    x = np.zeros(len(line_names))

    for row, name in enumerate(line_names):
        a[row, bus_names.index(n.lines.at[name, "bus0"])] = +1
        a[row, bus_names.index(n.lines.at[name, "bus1"])] = -1
        x[row] = float(n.lines.at[name, "x"])

    b_line = np.diag(1.0 / x)
    b_bus = a.T @ b_line @ a
    slack = bus_names.index(reference_bus)
    keep = [i for i in range(len(bus_names)) if i != slack]
    ptdf = np.zeros((len(line_names), len(bus_names)))

    for i in keep:
        injection = np.zeros(len(bus_names))
        injection[i], injection[slack] = 1.0, -1.0
        angles = np.zeros(len(bus_names))
        angles[keep] = np.linalg.solve(
            b_bus[np.ix_(keep, keep)], injection[keep])
        ptdf[:, i] = b_line @ a @ angles

    return pd.DataFrame(ptdf, index=line_names, columns=bus_names)


def check_physical_flows(n):
    """Check that optimized line flows match PTDF @ net bus injection.

    This test uses the actual solved generator outputs and the *fixed* loads.
    In a lossless grid, sum of bus injections must equal zero every hour.
    """
    ptdf = build_ptdf(n)
    for t in n.snapshots:
        net = pd.Series(0.0, index=n.buses.index)
        for gen in n.generators.index:
            net.at[n.generators.at[gen, "bus"]] += n.generators_t.p.at[t, gen]
        for load in n.loads.index:
            net.at[n.loads.at[load, "bus"]] -= n.loads_t.p_set.at[t, load]

        assert abs(net.sum()) < 1e-5, "Total generation must equal demand"
        predicted = ptdf @ net
        actual = n.lines_t.p0.loc[t].reindex(ptdf.index)
        np.testing.assert_allclose(predicted, actual, atol=1e-4, rtol=1e-5)
    return ptdf


def energy_only_settlement(n):
    """Illustrative energy settlement using LMP * MWh at each location.

    Do NOT interpret as actual ERCOT settlements. It omits real load-zone
    aggregation, system loss factors, reserve/shortage adders, congestion
    hedges, uplift and separate day-ahead/real-time market settlement.
    """
    paid = 0.0
    received = 0.0
    for t in n.snapshots:
        for load in n.loads.index:
            bus = n.loads.at[load, "bus"]
            paid += (n.loads_t.p_set.at[t, load]
                     * n.buses_t.marginal_price.at[t, bus])
        for gen in n.generators.index:
            bus = n.generators.at[gen, "bus"]
            received += (n.generators_t.p.at[t, gen]
                         * n.buses_t.marginal_price.at[t, bus])
    return {"load_payment_USD": paid,
            "generator_revenue_USD": received,
            "congestion_surplus_USD": paid-received}


def hourly_table(n):
    """Collect prices, dispatch, line MW flows, utilization and spreads."""
    h = pd.DataFrame(index=n.snapshots)
    h.index.name = "hour"
    for bus in BUSES:
        h[f"price_{bus}_USD_MWh"] = n.buses_t.marginal_price[bus]
    for gen in n.generators.index:
        h[f"dispatch_{gen}_MW"] = n.generators_t.p[gen]
    for line in n.lines.index:
        h[f"flow_{line}_MW"] = n.lines_t.p0[line]
        h[f"loading_{line}_pct"] = (
            100 * n.lines_t.p0[line].abs() / n.lines.at[line, "s_nom"])
    h["EAST_WEST_price_spread_USD_MWh"] = (
        n.buses_t.marginal_price[EAST] - n.buses_t.marginal_price[WEST]
    )
    return h


def main():
    """Four scenarios, engineering verification, financial intuition and plots."""
    OUT.mkdir(parents=True, exist_ok=True)

    # A: Same three-node physical mesh but extremely high line ratings.
    a = solve(make_nodal_network(congested=False), "uncongested")
    # B: Introduce physical thermal bottlenecks; buses can have different LMPs.
    b = solve(make_nodal_network(congested=True), "congested")
    # C: Remove WEST_EAST and redispatch; NOT security-constrained OPF.
    c = solve(make_nodal_network(congested=True, outage=True), "line outage")
    # D: Collapse WEST + NORTH to a single bus and replace Lines with a Link.
    d = solve(make_zonal_network(), "simplified zonal")

    nodal_cases = {
        "A_nodal_uncongested": a,
        "B_nodal_congested": b,
        "C_nodal_outage": c,
    }
    rows = []
    for name, n in nodal_cases.items():
        h = hourly_table(n)
        h.to_csv(OUT / f"ercot_{name}.csv", float_format="%.5f")
        cash = energy_only_settlement(n)
        print(f"\n=== {name}: cost USD {n.objective:,.2f} ===")
        print(h.round(2).to_string())
        print("Energy-only accounting:",
              {k: round(v, 2) for k, v in cash.items()})
        rows.append({
            "scenario": name, "optimized_cost_USD": n.objective,
            "pricing_locations": len(n.buses),
            "avg_EAST_WEST_price_spread_USD_MWh":
                h["EAST_WEST_price_spread_USD_MWh"].mean(),
        })

    # PTDF validation independently checks line physics with NumPy.
    ptdf = check_physical_flows(b)
    check_physical_flows(c)
    ptdf.to_csv(OUT / "ercot_PTDF.csv", float_format="%.6f")
    print("\n=== PTDF (+1 MW at column bus, -1 MW at EAST) ===")
    print(ptdf.round(4).to_string())

    # Zone prices are two dual values, versus three distinct nodal prices.
    d.buses_t.marginal_price.to_csv(OUT / "ercot_zone_prices.csv")
    d.generators_t.p.to_csv(OUT / "ercot_zone_dispatch.csv")
    print(f"\n=== D_zonal_approx: cost USD {d.objective:,.2f} ===")
    print("Zone prices:\n", d.buses_t.marginal_price.round(2).to_string())
    print("Interzonal flows:\n", d.links_t.p0.round(2).to_string())
    rows.append({
        "scenario": "D_zonal_approx",
        "optimized_cost_USD": d.objective,
        "pricing_locations": len(d.buses),
        "avg_EAST_WEST_price_spread_USD_MWh": (
            d.buses_t.marginal_price["EAST_ZONE"]
            - d.buses_t.marginal_price["WEST_NORTH_ZONE"]).mean(),
    })
    summary = pd.DataFrame(rows)
    summary.to_csv(OUT / "ercot_scenarios.csv", index=False)
    print("\n=== COMPARISON ===\n", summary.round(2).to_string(index=False))

    # Compare pricing resolution graphically across the same synthetic hours.
    fig, ax = plt.subplots(1, 2, figsize=(12, 4), sharey=True)
    b.buses_t.marginal_price.plot(ax=ax[0], marker="o",
                                  title="B: 3 nodal prices")
    d.buses_t.marginal_price.plot(ax=ax[1], marker="o",
                                  title="D: 2 zonal prices")
    for axis in ax:
        axis.set_xlabel("Synthetic hour")
        axis.set_ylabel("USD/MWh")
        axis.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(OUT / "ercot_nodal_vs_zonal.png", dpi=160)
    plt.close(fig)
    print("\nOutputs saved under:", OUT)
    print("Interpret these as educational DC-OPF prices, NOT ERCOT prices.")


if __name__ == "__main__":
    main()
