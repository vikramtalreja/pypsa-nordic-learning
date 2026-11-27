# Learn PyPSA using one miniature Nordic market


> **Two complementary tutorials:** [Nordic / zonal](learn_pypsa_nordic.py) and [Texas ERCOT-style / nodal](learn_pypsa_ercot.py). See [Part II: nodal vs zonal fundamentals](#part-ii--texas-ercot-nodal-pricing-versus-europes-bidding-zone-model).

| Learning track | Script | Network abstraction | Modelled prices |
|---|---|---|---|
| Nordic bidding zones | `learn_pypsa_nordic.py` | Bidding-zone `Bus` + transfer `Link` | Zonal prices (EUR/MWh) |
| ERCOT-inspired electrical grid | `learn_pypsa_ercot.py` | Physical-node `Bus` + AC `Line` | Nodal LMPs (USD/MWh) |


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

---

# Part II — Texas ERCOT: nodal pricing versus Europe's bidding-zone model

**New tutorial:** [learn_pypsa_ercot.py](learn_pypsa_ercot.py)

Run both to see why the SAME software can represent two very different market architectures:

```bash
python learn_pypsa_nordic.py
python learn_pypsa_ercot.py
```

The ERCOT script constructs a **three-bus, three-line meshed AC network** with synthetic West Texas gas, North Texas wind, East Texas gas, and local loads. It then solves *four* scenarios:

| Scenario | Representation | What changes / what you should observe |
|---|---|---|
| A — Nodal, unconstrained | 3 buses + passive AC `Line` components | Very large thermal limits; costs can converge toward a common marginal price |
| B — Nodal, constrained | Same grid, real limits in toy MW | Binding physical lines cause redispatch, congestion and different node LMPs |
| C — Nodal, outage | Remove physical WEST–EAST line | Recompute feasible flows and prices on changed topology; **not** an N-1-security-constrained market |
| D — Simplified zonal | Merge WEST + NORTH into one bus; 100 MW `Link` to EAST | One price for merged zone; internal congestion/loop-flow restrictions are omitted |

**All locations, grid elements, bids, loads, prices and limits are fabricated.** The four hourly snapshots are not ERCOT's actual real-time market intervals. We do not forecast actual ERCOT prices.

## Start here: what is the real difference?

### Nordic / European zonal day-ahead market

- A **bidding zone** is an area within which a single day-ahead market-clearing price applies in each market time unit, even though the underlying physical transmission network contains many buses, generators and possible internal bottlenecks.
- Prices can differ **between** zones (e.g., NO2, SE3 and DK1) if cross-zonal trading is constrained. Nord Pool is one of the power exchanges participating in Europe's Single Day-Ahead Coupling (SDAC); price coupling uses the EUPHEMIA algorithm.
- The existing Nordic tutorial represents **each bidding zone as one PyPSA Bus** and uses a controllable `Link` for an approximate net transfer capacity (NTC). **This is a deliberately simplified teaching model**, not a reproduction of the real European market auction, its demand bids, complex orders, or regional flow-based capacity calculation.
- European zonal coupling is NOT synonymous with assuming the real grid has no constraints: regional flow-based market coupling can use PTDF-like network sensitivities for important physical elements, while still assigning one market price *per zone*. Congestion management and redispatch also occur beyond the day-ahead auction.

### Texas ERCOT nodal system

- **Nodal LMP:** the marginal cost of serving one additional MW (one MWh during a one-hour model step) at a specific network bus, subject to security and transmission constraints. LMPs can differ *inside* the same larger geographic region.
- ERCOT uses **Security-Constrained Economic Dispatch (SCED)** in its real-time market, normally on roughly five-minute dispatch cycles. The real implementation is substantially more complex than this basic linear DC optimization.
- ERCOT also publishes or uses **resource nodes, load zones, trading hubs and settlement-point prices**. Therefore, "nodal" does **not** imply every buyer and seller settles at every individual electrical bus's raw LMP, and **an ERCOT load zone is NOT the same mechanism as a European bidding zone**.
- ERCOT's real market includes day-ahead and real-time settlement, losses, reserve co-optimization/shortage arrangements, operational constraints, congestion hedges and protocols not present in this code.

Primary institutional references:
- [ERCOT Real-Time Market and SCED](https://www.ercot.com/mktinfo/rtm)
- [ERCOT Market Prices and LMPs](https://www.ercot.com/mktinfo/prices/)
- [ERCOT Day-Ahead Market](https://www.ercot.com/mktinfo/dam)
- [Nord Pool Day-Ahead Market / SDAC](https://www.nordpoolgroup.com/en/the-power-market/Day-ahead-market/)
- [Nord Pool bidding-area price calculations](https://www.nordpoolgroup.com/en/trading/Day-ahead-trading/Price-calculation/)
- [PyPSA v1.4: Linearized power flow and Kirchhoff constraints](https://docs.pypsa.org/v1.4.0/user-guide/optimization/power-flow/)

## Comparison table: the market, the model, and the outputs

| Question | ERCOT-style nodal tutorial | Nordic-style zonal tutorial |
|---|---|---|
| What does a PyPSA `Bus` mean? | One *physical* transmission node | One *bidding zone* |
| Transmission representation? | `Line` = passive AC branch, reactance + thermal limit | `Link` = controllable interzone exchange |
| Does Kirchhoff's voltage law (KVL) restrict branch flows? | **Yes**, within the modeled AC network | **No** for simple transport links |
| Does each bus get one shadow-price series? | Yes: **node LMP** `n.buses_t.marginal_price` | Yes: **model zonal price** from the zone's balance |
| How many distinct possible prices? | One per bus and period | One per zone and period |
| Within-area congestion? | Explicit if line represented | Not visible inside an aggregated one-bus zone |
| Transmission loops? | Flow divides across parallel paths based on network reactance | Transfers assigned by `Link` variables, no AC loop-flow law |
| Price components with losses? | Actual markets: energy + congestion + marginal losses | Real bidding-zone market design differs; simple toy has no loss component |
| Can PyPSA model both designs? | **Yes, using physical nodes and AC Lines** | **Yes, using aggregated buses and Links or richer flow-based constraints** |
| Does changing PyPSA imports switch market design automatically? | **No** | **No** |
| Actual market-clearing algorithm reproduced? | **No**, educational DC-OPF, not full ERCOT SCED | **No**, simplified cost-minimization, not EUPHEMIA |
| Units | MW, MWh, USD/MWh | MW, MWh, EUR/MWh |



### A hand-calculated 2-node congestion example (before running PyPSA)

This separate **2-bus arithmetic exercise** is simpler than the 3-bus ERCOT script and is not a model result:

- West has unlimited gas at **$30/MWh**; East has unlimited gas at **$100/MWh**.
- East requires **80 MW for exactly one hour**, West requires no electricity.
- A West-to-East transfer connection can carry **at most 40 MW**.

Cheapest feasible dispatch: West makes 40 MWh and East makes 40 MWh.

```text
Total variable cost = (40 MWh × $30/MWh) + (40 MWh × $100/MWh)
                    = $1,200 + $4,000 = $5,200
West LMP ≈ $30/MWh           (another local MWh uses cheap West supply)
East LMP ≈ $100/MWh          (another local MWh uses expensive East supply)
Price difference = $70/MWh  (congestion-induced separation)
Lossless congestion surplus = 40 MWh × ($100 - $30)/MWh = $2,800
```

If the transfer capacity expands to **80 MW**, East can import all its power: cost becomes `80 × $30 = $2,400`, and both locations have a common $30/MWh marginal price (assuming spare cheap generation). In more than two physical nodes, **KVL and PTDFs** complicate this straightforward transfer-limit picture; the ERCOT Python script shows that next.

## Equations — read them alongside the Python functions

All formulas below are for the **simplified, lossless, continuous linear** problems in these tutorials. No integer commitment or nonlinear AC reactive power is included.

### 1. Economic dispatch objective

```text
minimize  C = sum_t sum_g [ c_g * p_(g,t) * Δt ]
```

- `c_g`: generator operating cost (USD/MWh in the ERCOT code, EUR/MWh in Nordic code).
- `p_(g,t)`: generator dispatched power in MW.
- `Δt = 1 hour`: each hour's MWh is MW × 1h.
- The ERCOT tutorial has **no investments**. Nordic scenario D adds `capital_cost * new_MW`.

**Important:** This is **production-cost minimization at fixed demand**, not a full social-welfare-maximizing electricity auction with price-sensitive consumer bids.

### 2. Nodal Kirchhoff current law (KCL) / bus power balance

For each physical bus `i` and period `t`:

```text
sum(generation at i) - demand_(i,t)
    = sum(outgoing physical line flows from i)
    = sum_l A_(i,l) * F_(l,t)
```

The incidence matrix `A` uses +1 at `bus0` (line origin) and −1 at `bus1` (line destination).

If generation exceeds local demand, that node's positive net injection must flow out through the transmission network.

At a **zonal** PyPSA bus, the same algebraic balance applies, but it represents the *entire area*. You no longer model individual balances and internal constraints separately.

### 3. Kirchhoff voltage law / DC-linearized AC flow

For a passive AC transmission line joining physical buses `i` and `j`:

```text
F_(i,j,t) = (theta_(i,t) - theta_(j,t)) / x_(i,j)
```

The displayed form is the normalized DC-flow equation; PyPSA internally handles voltage, base units and an equivalent **cycle-based** KVL formulation. `theta` is a voltage angle and `x` is series reactance. We use all buses at 345 kV and positive reactances in the code.

In a **triangle**, flows cannot be selected independently. Any dispatch creates voltage-angle differences, and the same angles must satisfy all line relationships.

For a controllable `Link` used as an NTC approximation:

```text
-F_link_max <= F_link <= +F_link_max
```

There is **no Kirchhoff AC angle equation** relating that link's flow to other links. This is the key difference to observe when changing `Line` into `Link`.

### 4. Thermal line and generation capacities

```text
-Fmax_l <= F_(l,t) <= +Fmax_l
0 <= p_(g,t) <= Pnom_g * availability_(g,t)
```

- In PyPSA, `Line.s_nom` is a thermal MVA rating; the DC approximation constrains active-power flows using that rating.
- `Generator.p_nom` is installed MW; `Generator.p_max_pu` limits available output each period.
- **Congestion** means at least one constrained network element is at (or near) its maximum usable flow. A binding constraint has a marginal value that can cause price separation.

### 5. Locational marginal prices (LMP)

The lossless linear dispatch Lagrangian includes nodal balance constraints, each with a dual variable:

```text
LMP_(i,t) = dual price of bus i energy balance at t

d(optimal system cost) / d(extra demand at bus i, hour t)
    = LMP_(i,t)  [USD/MWh for 1-hour snapshots]
```

PyPSA returns this directly:

```python
n.buses_t.marginal_price
```

For real nodal energy-price concepts, it is useful to separate:

```text
nodal price = energy component + congestion component + loss component
```

**This code excludes transmission losses** (`Line.r = 0` in an LP that does not activate loss approximations), so marginal price differences here arise from **congestion**, not loss factors. The exact sign convention for congestion duals/PTDFs depends on how constraints are written.

A *reference-relative*, lossless learning identity is:

```text
LMP_i = LMP_reference + (LMP_i - LMP_reference)
        ------------   ---------------------
        chosen reference        congestion spread
```

Do not interpret this chosen-reference identity as the official ERCOT calculation of its system energy price component.

A stylized DC-OPF decomposition using PTDFs can be written as:

```text
LMP_i - LMP_ref = sum_l PTDF_(l,i) * signed_congestion_dual_l
```

where signs depend on whether the upper/lower line constraints are written as `<=` or `>=` and on the selected incidence convention.

### 6. PTDF: why 1 MW affects multiple lines

Let `A` be the line-to-node incidence matrix, `X = diag(x_l)` and `theta` the node-angle vector. In the normalized no-loss DC model:

```text
B_bus = A.T * X^(-1) * A
B_bus * theta = net_injection
F = X^(-1) * A * theta
```

Because adding a common angle changes nothing, choose a *slack/reference bus* and remove its row and column before solving for angles.

`PTDF_(l,i)` is the sensitivity of physical line `l` to **+1 MW injected at node i and −1 MW withdrawn at the slack node**, holding other injections constant.

`build_ptdf()` implements these equations with NumPy:

```python
ptdf = build_ptdf(nodal_network)
```

`check_physical_flows()` multiplies those independently calculated PTDFs by the solved net injections and verifies agreement with `n.lines_t.p0` using `numpy.testing.assert_allclose`.

This is a **numerical consistency test**, not a power-system security study. It works here because we assume a connected, equal-voltage, lossless, simple AC-line network.

### 7. What creates congestion rents in the toy model?

The illustrative energy-only accounting is:

```text
load payments     = sum_t sum_load [ demand_MWh * local_LMP ]
generator revenue = sum_t sum_gen  [ generation_MWh * local_LMP ]
congestion surplus = load payments - generator revenues
```

At different locational prices, this difference may be positive because transfers cross constrained lines. In this lossless model it measures a basic **merchandising surplus**.

Actual ERCOT payments/receipts cannot be reproduced from just these terms. ERCOT uses settlement points, revenue adequacy and congestion-right arrangements, multiple settlement processes and market-specific protocols.

## Which PyPSA methods/objects to inspect?

| Code | Meaning |
|---|---|
| `pypsa.Network()` | Empty electrical system / model |
| `n.set_snapshots(HOURS)` | Set dispatch time steps |
| `n.add("Bus", ...)` | Pricing node, or an aggregated price zone |
| `n.add("Line", ...)` | Passive AC grid line constrained by KVL, rating and reactance |
| `n.add("Link", ...)` | Dispatchable transfer/transport connection such as simplified NTC |
| `n.add("Generator", ...)` | Generator capacity, cost and available power |
| `n.add("Load", ...)` | Hourly fixed demand |
| `n.optimize(solver_name="highs")` | Solve linearized OPF via Linopy + HiGHS |
| `n.generators_t.p` | Optimal generation dispatch (MW by period) |
| `n.lines_t.p0` | Physical line flow in `bus0 -> bus1` sign convention (MW) |
| `n.links_t.p0` | Controllable link transfer in `bus0 -> bus1` sign convention (MW) |
| `n.buses_t.marginal_price` | Nodal or zonal shadow prices (depending on model granularity) |
| `n.objective` | Minimized model costs for the chosen horizon |
| `n.lines.s_nom` | Passive transmission rating (MVA) |
| `n.lines.x` | Series reactance (ohms) |

## Compare the four scenarios

Run `python learn_pypsa_ercot.py`, then inspect the generated files in `outputs/`:

- `ercot_A_nodal_uncongested.csv`: dispatch and node LMP with relaxed physical line capacities.
- `ercot_B_nodal_congested.csv`: nodal price differences, constrained line flows and thermal loading percentages.
- `ercot_C_nodal_outage.csv`: post-outage redispatch with a physically removed branch.
- `ercot_PTDF.csv`: network shift factors (row = line, column = injection node, EAST withdrawal).
- `ercot_zone_prices.csv`, `ercot_zone_dispatch.csv`: deliberately aggregated zonal counterfactual.
- `ercot_scenarios.csv`: total cost, pricing resolution and average price spread.
- `ercot_nodal_vs_zonal.png`: side-by-side price charts.

**Study questions**

1. When all line limits are relaxed, why do physical buses approach the same marginal price even though physical power still follows KVL?
2. In the congested case, compare WEST and NORTH prices; why can two locations that would be in a hypothetical combined zone have **different** LMPs?
3. If the NORTH_EAST line is binding, does that force WEST_EAST to be binding? Why not?
4. Why can reducing an individual line's capacity increase the total dispatch cost, and why can some generator dispatches change in counterintuitive directions?
5. When WEST and NORTH are merged, what *exactly* disappears from the mathematical formulation?
6. Why is a sum of two line ratings (40 + 60 = 100 MW) **not** a certified feasible cross-zonal NTC?
7. What is the difference between **re-optimizing after a single outage** and enforcing **N-1 security** before the outage?
8. Why does `n.buses_t.marginal_price` produce three values in the nodal model but only two in the zonal one?
9. If you changed `Line.r` from 0, would PyPSA's default linear optimization automatically calculate complete real-power marginal losses? (No: an explicit loss representation/approximation is needed.)
10. How would you extend this 3-node hourly example to real ERCOT five-minute time series, network contingencies, outages, reserves, congestion components, resource-node vs load-zone settlement and scarcity pricing?

## Physical engineering versus market-design boundary

**Avoid the false dichotomy that "Europe = transport-only" and "US = physical AC".** They are different in their *pricing granularity*, not in whether the actual grid obeys physics. Zonal market coupling often derives available transfers from a physical-grid security model, whereas nodal dispatch incorporates network sensitivities directly into pricing at electrical buses.

Likewise, **PyPSA does not come with ERCOT mode or EUPHEMIA mode**. Whether you create buses for nodes or zones, Lines or Links, and the full set of constraints and clearing/settlement equations determines what the resulting prices mean.

## ERCOT tutorial verification status

The source is reviewed against the PyPSA v1.4 API and includes a runtime PTDF/flow consistency assertion. The library and HiGHS could not be installed in the authoring environment (network access was unavailable), so **we have not executed the PyPSA optimizer itself**. The example is provided as a carefully documented teaching implementation, not as numerically certified ERCOT analysis.

Further PyPSA references:
- [PyPSA 1.4 Quickstart 2: Power Flow](https://docs.pypsa.org/v1.4.0/examples/example-2/)
- [Line component](https://docs.pypsa.org/v1.4.0/user-guide/components/lines/)
- [PyPSA linearized power flow/KCL/KVL](https://docs.pypsa.org/v1.4.0/user-guide/optimization/power-flow/)
- [Line-loading limits example](https://docs.pypsa.org/v1.4.0/examples/line-loading-limits/)
