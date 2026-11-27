# Learn PyPSA using one miniature Nordic market

This is a **teaching model**, not a Nordic market calibration. All inputs are invented. Compatible API target: **PyPSA 1.4.x**.

## Get started

1. Have Python 3.11+ installed, ideally in a virtual environment.
2. Install: `python -m pip install "pypsa>=1.4,<1.5" highspy pandas matplotlib`
3. Run the short version first: `python start_here.py`
4. Then run the full version: `python learn_pypsa_nordic.py`
5. Inspect the console outputs, and the full version's `outputs/` CSV files and `dk1_prices.png`.

## What each library does

- `pypsa`: Defines buses, generation, demand, storage, interconnectors, optimization and results.
- `linopy`: Mathematical optimization model generated internally by PyPSA (no direct import needed in this script).
- `highspy`: Makes the HiGHS optimization solver available to PyPSA.
- `pandas`: Time-series indexes, tabular result inspection and CSV output.
- `matplotlib`: A figure comparing DK1 electricity prices across scenarios.

## The one problem, in increasing levels of complexity

1. **`start_here.py`**: Create a 2-zone network with wind, solar, gas, clean firm supply, hourly loads, battery and a 30 MW controllable interconnector. Optimize costs and inspect prices and flows.
2. **Scenario A (full script)**: Make the link effectively unconstrained (500 MW) to see free exchanges.
3. **Scenario B**: Restrict the link to 30 MW to see congestion, wind curtailment, and price separation.
4. **Scenario C**: Set a total CO2 limit at 70% of B's gas CO2 and see substitution away from gas, additional system costs and a constraint dual.
5. **Scenario D**: Let PyPSA install additional DK1 solar MW in response to its toy model-period investment cost.

The full script additionally includes a simplified Norwegian hydro storage unit, renewable curtailment, demand-shortfall penalty, scenario comparisons, data export and plotting.

## Mathematical meanings to watch

- **Objective**: least total *modeled* dispatch plus eligible investment costs, not market revenue or social welfare in a fully detailed market design.
- **Generation limit**: `0 <= p(generator, hour) <= installed_MW * availability_factor(hour)` (for a standard non-committable generator).
- **Bus balance**: injected generation + storage discharge + imports = demand + storage charging + exports (for the toy lossless link).
- **Battery energy**: previous energy + charging x charging efficiency − discharging / discharge efficiency; clipped by 0 and `p_nom * max_hours`.
- **Hydro energy**: previous reservoir energy + natural inflow − discharge / efficiency − spillage. This model has *no terminal reservoir value* and therefore is unsuitable for realistic water-value estimates as-is.
- **Transmission**: the link has `-p_nom <= p0 <= p_nom`; positive `p0` is NO2 -> DK1.
- **Emissions**: gas output MWh / generator efficiency × fuel CO2 intensity. This equals 0.4 tCO2 per MWh of gas electricity in the full toy model.
- **Marginal price**: dual to the zonal power balance. It is a modeled marginal system cost, **not** an observed Nord Pool price.
- **Carbon dual**: the value associated with marginal relaxation of the carbon cap; its sign follows the solver/PyPSA convention.

## What to inspect

In `start_here.py`, look at `n.generators` (inputs), `n.generators_t.p` (optimized dispatch), `n.storage_units_t.state_of_charge` (MWh), `n.links_t.p0` (MW from NO2 to DK1), `n.buses_t.marginal_price` (EUR/MWh), and `n.objective` (EUR). The `_t` accessor means *time-dependent* values.

In the full script, look additionally at `n.generators.p_nom_opt`, `n.global_constraints.mu`, and `n.storage_units_t.p`.

## Exercises in recommended order

1. Change the link `p_nom` from 30 MW to 500 MW and explain the price/curtailment differences.
2. Double wind nameplate capacity and check whether curtailment increases.
3. Increase the DK1 gas marginal cost and watch DK1 price and storage behavior.
4. Reduce battery `max_hours` from 2 to 1; compare dispatch and total costs.
5. Increase hydro `state_of_charge_initial`; ask which hours gain the most value.
6. Change scenario C's CO2 cap multiplier from 0.70 to 0.40; inspect system price and cost impacts.
7. Change new solar `capital_cost` in scenario D from 120 to 600; does it still build any capacity?
8. Inspect `n.storage_units_t.mu_energy_balance` to start investigating hydro stored-energy shadow values. Interpret carefully; adding a defensible terminal condition is a separate exercise.

## What this model does NOT cover

PyPSA is much broader than one minimal example. Important topics **not demonstrated** here: passive AC transmission `Line` with DC/Kirchhoff constraints, nonlinear AC power flow (`n.pf()`), thermal/reactive limits, full integer unit commitment, minimum up/down time and start-up cost, multi-investment-period planning, N-1 security, sector coupling (heat/gas/hydrogen), rolling-horizon scheduling, stochastic programming and sophisticated hydro river-cascade/water-value modelling. These need separate extensions, and some need custom modelling.

## Notes on verification

The Python files were syntax-checked. The PyPSA/HiGHS runtime was unavailable in the authoring environment, so their actual optimizer outputs were **not executed or verified** here. The API used is based on PyPSA 1.4 official documentation.

- PyPSA docs: https://docs.pypsa.org/v1.4.0/
- PyPSA market tutorial: https://docs.pypsa.org/v1.4.0/examples/example-1/
- Storage unit details: https://docs.pypsa.org/v1.4.0/user-guide/components/storage-units/
- Global constraints: https://docs.pypsa.org/v1.4.0/user-guide/optimization/global-constraints/
- Cost objective: https://docs.pypsa.org/v1.4.0/user-guide/optimization/objective/
