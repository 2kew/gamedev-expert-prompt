"""Standalone settlement game rules. Supply prior state on each step.

Counts and tick durations are nonnegative integers unless stated otherwise.
Use 0/1 flags and fractions in [0, 1]. Keep integer intermediates below 2**53.
Each example ends with the expected return value.
"""

from ._rounding import boundary

RULES = [
    # Utilities
    ("utilities", "utility-connection", "distance_cells free_ports budget base_fee fee_per_cell max_cells",
     "cost = base_fee + fee_per_cell * distance_cells; "
     "cost if free_ports > 0 and distance_cells <= max_cells and cost <= budget else -1",
     "Coins to connect one lot to a utility line, or -1 if out of reach, ports or funds.",
     "Increase the base fee to reward denser buildings.",
     [(3, 1, 11, 5, 2, 3, 11), (4, 1, 20, 5, 2, 3, -1), (0, 0, 5, 5, 2, 3, -1)]),
    ("utilities", "water-demand", "residents liters_each industry_liters reuse_percent",
     "fresh = industry_liters * (100 - reuse_percent); "
     "residents * liters_each + ceil(fresh / 100)",
     "Daily fresh liters for households and industry, with whole liters and integer industrial reuse percent from 0 to 100.",
     "Increase reuse for upgraded factories to relieve shared pumps.",
     [(3, 4, 9, 50, 17), (3, 4, 9, 100, 12), (0, 4, 9, 0, 9)]),
    ("utilities", "reservoir-storage", "liters inflow evaporation release reserve capacity",
     "pool = max(0, liters + inflow - evaporation); "
     "outflow = min(release, max(0, pool - reserve)); "
     "min(capacity, pool - outflow)",
     "Closing liters after evaporation, releases above the reserve and overflow in that order. Use nonnegative liters per day for flows.",
     "Raise the reserve to keep water visible through dry seasons.",
     [(10, 4, 2, 9, 5, 20, 5), (10, 20, 1, 2, 5, 20, 20), (2, 0, 4, 2, 5, 20, 0)]),
    ("utilities", "groundwater-depletion", "deficit pumped recharge cap",
     "draw = deficit + pumped; "
     "max(0, min(cap, draw - recharge))",
     "Next aquifer deficit in liters, capped at full depletion. Pumped is actual extraction for the day.",
     "Reduce daily recharge to make overuse persist.",
     [(5, 2, 3, 10, 4), (5, 7, 1, 10, 10), (2, 0, 3, 10, 0)]),
    ("utilities", "water-treatment", "dirty_liters clean_liters batch_liters filters loss_percent",
     "lots = min(filters, floor(dirty_liters / batch_liters)) if batch_liters > 0 else 0; "
     "clean_liters + floor(lots * batch_liters * (100 - loss_percent) / 100)",
     "New clean stock from whole filter batches. Use whole liters and integer loss percent from 0 to 100.",
     "Consume one filter per batch and leave partial batches untreated.",
     [(13, 2, 5, 2, 20, 10), (4, 2, 5, 2, 20, 2), (8, 0, 0, 1, 0, 0)]),
    ("utilities", "sewage-disposal", "backlog generated pipes treatment overflow_limit",
     "unhandled = max(0, backlog + generated - min(pipes, treatment)); "
     "max(0, unhandled - overflow_limit)",
     "Waste liters spilled after daily pipe and treatment limits and temporary containment.",
     "Enlarge containment to absorb brief demand surges.",
     [(3, 12, 9, 8, 4, 3), (0, 8, 8, 8, 0, 0), (6, 8, 4, 9, 3, 7)]),
    ("utilities", "landfill-capacity", "remaining daily_waste diverted compact_ratio",
     "net = max(0, daily_waste - diverted); "
     "floor(remaining * compact_ratio / net) if net > 0 and compact_ratio > 0 else (-1 if net == 0 else 0)",
     "Whole days before overflow with remaining cells and integer waste units packed per cell. Zero net waste gives -1 for indefinite use.",
     "Raise compaction or diversion to delay expansion.",
     [(10, 7, 2, 3, 6), (10, 7, 7, 3, -1), (1, 7, 0, 3, 0)]),
    ("utilities", "incineration", "waste heat_need heat_each throughput burn_surplus",
     "fuel = ceil(heat_need / heat_each) if heat_each > 0 else 0; "
     "min(waste, throughput) if burn_surplus > 0 else min(waste, min(throughput, fuel))",
     "Waste units burned today for integer heat demand and points per unit. Surplus mode favors disposal.",
     "Enable surplus burning only when dumps approach capacity.",
     [(9, 10, 3, 8, 0, 4), (9, 10, 3, 8, 1, 8), (9, 10, 0, 8, 0, 0)]),
    ("utilities", "electricity-demand", "homes idle_kw appliance_kw active_percent shops_kw",
     "active = ceil(homes * active_percent / 100); "
     "homes * idle_kw + active * appliance_kw + shops_kw",
     "District demand in kW with active homes rounded up. Use whole kW and integer activity percent from 0 to 100.",
     "Raise activity during evening peaks.",
     [(5, 2, 3, 50, 4, 23), (5, 2, 3, 0, 4, 14), (0, 2, 3, 100, 4, 4)]),
    ("utilities", "peak-load", "previous_kw current_kw days_idle reset_days",
     "current_kw if days_idle >= reset_days else max(previous_kw, current_kw)",
     "Recorded peak kW, starting a fresh interval after the reset threshold in days.",
     "Set reset days above the longest normal outage.",
     [(10, 6, 1, 2, 10), (10, 6, 2, 2, 6), (10, 14, 0, 2, 14)]),
    ("utilities", "reserve-margin", "firm_kw variable_kw reliable_fraction peak_kw",
     "firm = firm_kw + variable_kw * reliable_fraction; "
     "(firm - peak_kw) / peak_kw if peak_kw > 0 else 0",
     "Signed surplus relative to peak kW after discounting variable generation by a dependable fraction. Zero peak gives zero.",
     "Lower the dependable fraction in storm seasons.",
     [(8, 8, .5, 10, .2), (6, 4, 0, 8, -.25), (0, 4, 1, 0, 0)]),
    ("utilities", "load-shedding", "supply critical ordinary block_size",
     "load = critical + ordinary; "
     "tolerance = 4.440892098500626e-16 * supply; "
     "gap = 0 if load <= supply + tolerance else load - supply; "
     "estimate = gap / block_size if block_size > 0 else 0; "
     "blocks = floor(estimate) if gap - floor(estimate) * block_size <= tolerance else estimate; "
     f"min(ordinary, {boundary('blocks', 'ceil')} * block_size) if block_size > 0 else min(ordinary, gap)",
     "Ordinary kW curtailed in whole blocks, with a short last block. Zero block size allows exact shedding.",
     "Use small blocks to avoid excessive shutdowns.",
     [(10, 8, 7, 3, 6), (2, 8, 7, 3, 7), (15, 8, 7, 3, 0), (12, 8, 7, 0, 3),
      (0.3, 0.1, 0.2, 0.1, 0), (0.1, 0.1, 0.3, 0.1, 0.3), (0.3, 0.1, 0.201, 0.1, 0.1),
      (0.7, 0.4, 0.4, 0.1, 0.1)]),
    ("utilities", "rolling-blackout", "district districts tick ticks_per_turn dark_count",
     "turn = floor(tick / ticks_per_turn) if ticks_per_turn > 0 else 0; "
     "offset = district - turn; "
     "slot = offset - districts * floor(offset / districts) if districts > 0 else 0; "
     "1 if districts > 0 and ticks_per_turn > 0 and slot < dark_count else 0",
     "Outage flag for a zero-based district in a rotating contiguous block. Empty networks or zero duration disable outages.",
     "Increase ticks per turn to reduce switching frequency.",
     [(0, 4, 0, 2, 1, 1), (0, 4, 2, 2, 1, 0), (0, 4, 6, 2, 2, 1), (0, 0, 1, 1, 1, 0)]),
    ("utilities", "battery-storage", "stored capacity net_energy charge_limit discharge_limit efficiency",
     "delta = min(net_energy, charge_limit) * efficiency if net_energy >= 0 else max(net_energy, -discharge_limit); "
     "min(capacity, max(0, stored + delta))",
     "Next stored kWh after signed surplus for one step. Limits are kWh per step and efficiency is a charging fraction. Discharge is lossless.",
     "Lower charge limit to make short solar peaks harder to capture.",
     [(4, 10, 8, 4, 3, .5, 6), (4, 10, -8, 4, 3, .5, 1), (9, 10, 8, 4, 3, .5, 10)]),
    ("utilities", "grid-interconnection", "net_a net_b limit_kw",
     "export_a = min(max(0, net_a), max(0, -net_b)); "
     "export_b = min(max(0, net_b), max(0, -net_a)); "
     "min(limit_kw, export_a) - min(limit_kw, export_b)",
     "Signed kW from grid A to B to cover deficits using only surplus. Both net balances are signed kW.",
     "Raise link capacity where one grid often has excess while its neighbor runs short.",
     [(8, -6, 4, 4), (-3, 6, 8, -3), (3, 2, 4, 0)]),
    ("utilities", "transmission-loss", "sent_kw spans loss_fraction",
     "sent_kw * (1 - pow(1 - loss_fraction, spans)) if spans > 0 and loss_fraction < 1 else (sent_kw if spans > 0 else 0)",
     "Lost kW with a constant fraction removed per span in a game network.",
     "Shorten high-flow paths to reduce compounded loss.",
     [(16, 2, .25, 7), (16, 0, 1, 0), (16, 2, 1, 16)]),
    ("utilities", "fuel-mix", "coal gas clean coal_points gas_points",
     "total = coal + gas + clean; "
     "(coal * coal_points + gas * gas_points) / total if total > 0 else 0",
     "Average pollution points per kWh from three nonnegative generation totals in kWh. Clean generation adds zero points.",
     "Reward cleaner mixes by charging per pollution point.",
     [(2, 2, 4, 6, 2, 2), (4, 0, 0, 6, 2, 6), (0, 0, 0, 6, 2, 0)]),
    ("utilities", "district-heating", "homes target_c outdoor_c insulation heat_per_degree",
     "degrees = max(0, target_c - outdoor_c); "
     "homes * degrees * (1 - insulation) * heat_per_degree",
     "Daily heat points for signed Celsius temperatures, insulation fraction and nonnegative points per degree per home.",
     "Increase insulation in renovated blocks to flatten winter peaks.",
     [(5, 20, 10, .5, 2, 50), (5, 20, 24, .5, 2, 0), (2, 18, -2, 0, 1, 40)]),
    ("utilities", "utility-tariff", "units allowance first_band low_rate high_rate fixed_fee",
     "billable = max(0, units - allowance); "
     "cheap = min(billable, first_band); "
     "fixed_fee + cheap * low_rate + (billable - cheap) * high_rate",
     "Total coins including a free allowance then two usage bands at coins per unit.",
     "Raise only the upper rate to discourage heavy use.",
     [(3, 4, 5, 2, 4, 1, 1), (7, 4, 5, 2, 4, 1, 7), (12, 4, 5, 2, 4, 1, 23)]),
    ("utilities", "power-grid", "generated essential requested backup",
     "remaining = max(0, generated + backup - essential); "
     "min(1, remaining / requested) if requested > 0 else 1",
     "Fraction of ordinary kW supplied after essential loads. Backup is available generation in kW. Empty demand is satisfied.",
     "Scale flexible loads by this fraction during shortages.",
     [(8, 6, 8, 2, .5), (3, 6, 4, 1, 0), (0, 6, 0, 0, 1)]),
    ("utilities", "rainwater-harvesting", "roof_m2 rain_mm first_flush_mm capture_percent free_liters",
     "depth = max(0, rain_mm - first_flush_mm); "
     "min(free_liters, floor(roof_m2 * depth * capture_percent / 100))",
     "Collected whole liters from whole square meters and millimeters after initial runoff. Integer capture percent runs from 0 to 100.",
     "Increase first flush to make light showers less useful.",
     [(8, 5, 2, 50, 30, 12), (8, 2, 2, 50, 30, 0), (8, 9, 2, 50, 10, 10)]),
    ("utilities", "waste-collection", "bins trucks bins_per_trip trips fuel fuel_each",
     "runs = trucks * trips; "
     "possible = min(runs, floor(fuel / fuel_each)) if fuel_each > 0 else runs; "
     "max(0, bins - possible * bins_per_trip)",
     "Bins left after a shift with a shared fuel budget in whole tokens per trip.",
     "Add trucks only when fuel allows extra trips.",
     [(20, 2, 3, 3, 8, 2, 8), (20, 2, 3, 3, 0, 0, 2), (4, 2, 3, 3, 8, 2, 0)]),
    ("utilities", "recycling-rate", "sorted rejected unsorted",
     "total = sorted + unsorted; "
     "max(0, sorted - rejected) / total if total > 0 else 0",
     "Fraction of all waste recovered after rejecting contaminants from sorted units.",
     "Improve sorting quality before expanding pickup coverage.",
     [(6, 2, 2, .5), (5, 5, 0, 0), (0, 0, 0, 0)]),
    ("utilities", "pump-priority", "pressure low high running dry",
     "0 if dry > 0 or pressure >= high else (1 if pressure <= low else running)",
     "Next pump flag with a dry-source cutoff and pressure points between ordered thresholds low below high.",
     "Widen the gap to reduce rapid cycling.",
     [(3, 3, 8, 0, 0, 1), (5, 3, 8, 1, 0, 1), (8, 3, 8, 1, 0, 0), (2, 3, 8, 1, 1, 0)]),
    ("utilities", "district-smog", "smog emissions wind_fraction trees points_each",
     "filtered = max(0, smog + emissions - trees * points_each); "
     "filtered * (1 - wind_fraction)",
     "Next nonnegative smog points after tree absorption then fractional wind dispersal per day.",
     "Increase tree absorption to reward green belts in calm districts.",
     [(10, 4, .25, 2, 3, 6), (3, 1, 0, 2, 3, 0), (20, 4, 1, 0, 0, 0)]),
    # Zoning
    ("zoning", "settlement-spacing", "dx dy minimum shared_border buffer",
     "spacing = minimum + shared_border * buffer; "
     "1 if dx * dx + dy * dy >= spacing * spacing else 0",
     "Founding flag from signed cell offsets to one existing town, with optional shared-border buffer. Check every neighbor.",
     "Raise the buffer to separate rival districts.",
     [(3, 4, 5, 0, 1, 1), (3, 4, 5, 1, 1, 0), (0, 0, 1, 0, 0, 0)]),
    ("zoning", "building-footprint", "width depth courtyard_w courtyard_d floors",
     "void_area = min(width, courtyard_w) * min(depth, courtyard_d); "
     "(width * depth - void_area) * floors",
     "Usable floor cells across identical stories of a rectangular footprint with a clipped courtyard.",
     "Expand the courtyard to trade floor space for amenities.",
     [(6, 5, 2, 3, 2, 48), (4, 4, 7, 4, 2, 0), (4, 4, 0, 0, 1, 16)]),
    ("zoning", "building-setback", "frontage depth side front rear",
     "span = max(0, frontage - 2 * side); "
     "span * max(0, depth - front - rear)",
     "Buildable lot cells after equal side setbacks and separate front and rear clearances.",
     "Decrease side clearance to allow narrow row houses.",
     [(8, 10, 1, 2, 3, 30), (4, 10, 2, 2, 3, 0), (8, 5, 0, 2, 3, 0)]),
    ("zoning", "terrain-suitability", "slope_points drainage access protected_tile",
     "score = min(drainage, access) - slope_points; "
     "-1 if protected_tile > 0 else max(0, score)",
     "Site rank in nonnegative points with -1 excluding protected land. Use nonnegative point ratings.",
     "Increase slope penalties to concentrate development in valleys.",
     [(2, 8, 6, 0, 4), (9, 8, 6, 0, 0), (0, 9, 9, 1, -1)]),
    ("zoning", "construction-permit", "zoned road utility waiver appealed",
     "1 if zoned > 0 and appealed == 0 and (waiver > 0 or (road > 0 and utility > 0)) else 0",
     "Permit flag. A waiver covers missing infrastructure only and a pending appeal blocks work.",
     "Offer waivers for pioneering remote sites.",
     [(1, 0, 1, 1, 0, 1), (1, 1, 1, 0, 1, 0), (0, 1, 1, 1, 0, 0)]),
    ("zoning", "construction-cost", "footprint floors base_rate extra_rate foundation",
     "pairs = floors * (floors - 1) / 2; "
     "foundation + footprint * (floors * base_rate + pairs * extra_rate) if floors > 0 else 0",
     "Coins for a foundation and equal floor plates with a per-cell rate rising by extra rate each story.",
     "Raise foundation cost to favor adding floors over spreading out.",
     [(4, 3, 2, 1, 10, 46), (4, 1, 2, 1, 10, 18), (4, 0, 2, 1, 10, 0)]),
    ("zoning", "construction-time", "work crew tools points_each weather_delay",
     "effective = min(crew, tools) * points_each; "
     "0 if work == 0 else (weather_delay + ceil(work / effective) if effective > 0 else -1)",
     "Days to build with one tool per worker and whole work points per worker-day. Blocked work gives -1.",
     "Add tools before hiring hands above the tool count.",
     [(25, 5, 3, 2, 1, 6), (0, 0, 0, 2, 3, 0), (2, 3, 0, 2, 0, -1)]),
    ("zoning", "phased-construction", "progress foundation frame finish inspected",
     "shell = foundation + frame; "
     "0 if progress < foundation else (1 if progress < shell else (2 if inspected == 0 else (3 if progress < shell + finish else 4)))",
     "Phase by cumulative work points and per-stage costs. Foundation 0, frame 1, inspection hold 2, finish 3, complete 4.",
     "Pause work during phase 2 to prevent banking finish progress.",
     [(4, 5, 4, 3, 0, 0), (5, 5, 4, 3, 0, 1), (9, 5, 4, 3, 0, 2), (9, 5, 4, 3, 1, 3), (12, 5, 4, 3, 1, 4)]),
    ("zoning", "demolition-refund", "paid age_years loss_percent minimum_percent cleanup",
     "pct = max(minimum_percent, 100 - age_years * loss_percent); "
     "floor(paid * pct / 100) - cleanup",
     "Signed demolition coins after cleanup and age loss. Use whole percentages from 0 to 100 and whole years.",
     "Increase cleanup to make clearing neglected lots costly.",
     [(100, 2, 10, 25, 5, 75), (100, 10, 10, 25, 30, -5), (50, 0, 10, 25, 0, 50)]),
    ("zoning", "building-abandonment", "vacant_days empty grace condemned repaired",
     "0 if repaired > 0 else (1 if condemned > 0 or (empty > 0 and vacant_days >= grace) else 0)",
     "Abandonment flag after a repair, condemnation or continuous vacancy lasting the grace days. Repair takes precedence.",
     "Lengthen grace for seasonal buildings.",
     [(5, 1, 5, 0, 0, 1), (4, 1, 5, 0, 0, 0), (7, 1, 5, 1, 1, 0)]),
    ("zoning", "land-value", "base park_bonus distance_cells reach noise_points",
     "green = park_bonus * max(0, reach - distance_cells) / reach if reach > 0 else 0; "
     "max(0, base + green - noise_points)",
     "Nonnegative land points with linear park falloff and a local noise penalty. Zero reach disables the bonus.",
     "Increase reach to encourage wider residential belts.",
     [(10, 8, 2, 4, 3, 11), (10, 8, 4, 4, 3, 7), (3, 8, 0, 0, 5, 0)]),
    ("zoning", "development-density", "floor_cells parcel_cells streets",
     "net = parcel_cells - streets; "
     "floor_cells / net if net > 0 else -1",
     "Floor area ratio excluding street cells from the parcel. No buildable land returns -1.",
     "Compare with a district cap before approving extra stories.",
     [(20, 12, 2, 2), (0, 8, 1, 0), (8, 8, 8, -1)]),
    ("zoning", "mixed-use-development", "residential commercial industrial",
     "total = residential + commercial + industrial; "
     "1 - max(residential, max(commercial, industrial)) / total if total > 0 else 0",
     "Share of occupied floor cells outside the dominant use. Empty or single-use blocks score zero.",
     "Reward scores near one half to encourage balanced pairs of uses.",
     [(6, 2, 0, .25), (4, 4, 0, .5), (0, 0, 0, 0)]),
    ("zoning", "urban-sprawl", "perimeter area",
     "perimeter * perimeter / (16 * area) if area > 0 else 0",
     "Boundary irregularity score for square grid districts using exposed edges and occupied cells. A square scores one.",
     "Count internal holes to penalize disconnected growth.",
     [(8, 4, 1), (10, 4, 1.5625), (0, 0, 0)]),
    ("zoning", "development-demand", "households homes queued vacancy_target_percent",
     "target = 100 - vacancy_target_percent; "
     "needed = ceil(100 * households / target) if target > 0 else households; "
     "needed - homes - queued",
     "Signed additional homes needed after queued builds. Use an integer vacancy target from 0 through 99.",
     "Increase desired vacancies to build ahead of immigration.",
     [(8, 7, 1, 20, 2), (8, 8, 2, 0, -2), (0, 0, 0, 20, 0)]),
    ("zoning", "service-coverage", "served_a served_b overlap residents",
     "unique = served_a + served_b - min(overlap, min(served_a, served_b)); "
     "min(1, unique / residents) if residents > 0 else 0",
     "Share of residents reached by either provider after removing double coverage. Empty districts score zero.",
     "Use shared resident IDs to estimate overlap before siting a branch.",
     [(6, 5, 3, 10, .8), (6, 4, 0, 10, 1), (0, 0, 0, 0, 0)]),
    ("zoning", "service-capacity", "seats sessions staff staff_limit bookings",
     "slots = min(seats, staff * staff_limit) * sessions; "
     "max(0, slots - bookings)",
     "Unbooked daily visits across equal sessions. Staff limit counts visits per worker per session.",
     "Increase sessions when buildings have space but bookings fill quickly.",
     [(10, 2, 3, 2, 4, 8), (10, 2, 8, 2, 4, 16), (10, 0, 8, 2, 4, 0)]),
    ("zoning", "school-catchment", "distance_a distance_b free_a free_b radius",
     "a = 1 if free_a > 0 and distance_a <= radius else 0; "
     "b = 1 if free_b > 0 and distance_b <= radius else 0; "
     "1 if a > 0 and (b == 0 or distance_a < distance_b or (distance_a == distance_b and free_a >= free_b)) else (2 if b > 0 else 0)",
     "Nearest school ID within walking radius in cells. Break ties by free seats then school 1. Zero means unplaced.",
     "Reduce radius to create demand for neighborhood schools.",
     [(3, 3, 1, 4, 3, 2), (2, 3, 1, 4, 3, 1), (2, 4, 0, 4, 3, 0)]),
    ("zoning", "noise-pollution", "day_points night_points day_limit night_limit occupied",
     "day = max(0, day_points - day_limit); "
     "night = max(0, night_points - night_limit); "
     "occupied * (day + 2 * night)",
     "District nuisance points for occupied homes, weighting nighttime excess twice. Use nonnegative game ratings.",
     "Lower the night limit to encourage quiet residential blocks.",
     [(8, 6, 5, 4, 3, 21), (5, 4, 5, 4, 3, 0), (6, 3, 5, 4, 2, 2)]),
    ("zoning", "zoning-city-building", "zone use_id mixed residential_id commercial_id",
     "pair = 1 if (zone == residential_id and use_id == commercial_id) or (zone == commercial_id and use_id == residential_id) else 0; "
     "1 if zone == use_id or (mixed > 0 and pair > 0) else 0",
     "Allowed-use flag for integer zone IDs. Mixed districts interchange residential and commercial uses only.",
     "Enable mixing around transit stops to reduce commuting.",
     [(1, 2, 1, 1, 2, 1), (1, 3, 1, 1, 2, 0), (3, 3, 0, 1, 2, 1)]),
    # Labor
    ("labor", "work-shift", "hour start_hour duration break_start break_length",
     "offset = hour - start_hour; "
     "phase = offset + 24 if offset < 0 else offset; "
     "1 if phase < duration and (phase < break_start or phase >= break_start + break_length) else 0",
     "On-duty flag for a daily shift. Clock hours are 0 to 23, duration at most 24 hours, break relative to shift start.",
     "Stagger break offsets to maintain overnight staffing.",
     [(1, 22, 8, 4, 1, 1), (2, 22, 8, 4, 1, 0), (6, 22, 8, 4, 1, 0), (3, 22, 8, 4, 1, 1)]),
    ("labor", "overtime", "worked regular cap rate premium_percent",
     "standard = min(worked, regular); "
     "extra = min(cap, worked - standard); "
     "standard * rate + ceil(extra * rate * (100 + premium_percent) / 100)",
     "Wage coins for accepted hours with capped extra hours, integer coins per hour and whole premium percentage.",
     "Limit scheduled hours to regular plus cap and raise premiums to reward hiring.",
     [(10, 8, 3, 4, 50, 44), (15, 8, 3, 4, 50, 50), (5, 8, 3, 4, 50, 20)]),
    ("labor", "labor-shortage", "positions workers absences trained_reserve",
     "available = max(0, workers - absences) + trained_reserve; "
     "max(0, positions - available) / positions if positions > 0 else 0",
     "Unstaffed fraction after deploying qualified reserves. No positions means no shortage.",
     "Add reserves for seasonal absence peaks.",
     [(8, 7, 2, 1, .25), (8, 8, 0, 3, 0), (0, 3, 1, 0, 0)]),
    ("labor", "job-qualification", "skill required certificate mandatory mentors",
     "gap = required - skill; "
     "0 if mandatory > 0 and certificate == 0 else (2 if gap <= 0 else (1 if gap == 1 and mentors > 0 else 0))",
     "Worker class for whole skill levels. Independent 2, supervised 1, ineligible 0. Mandatory certificates take precedence.",
     "Reserve mentor slots for workers one level short.",
     [(4, 4, 1, 1, 0, 2), (3, 4, 1, 1, 1, 1), (4, 4, 0, 1, 1, 0)]),
    ("labor", "apprenticeship", "experience hours mentor_skill trainee_skill daily_cap",
     "gap = max(0, mentor_skill - trainee_skill); "
     "experience + min(daily_cap, hours * min(3, gap))",
     "Next training points after whole hours of mentoring with up to three points per hour based on skill advantage.",
     "Lower the daily cap to spread learning over several shifts.",
     [(8, 4, 7, 3, 20, 20), (8, 4, 3, 3, 20, 8), (8, 4, 7, 3, 5, 13)]),
    ("labor", "productivity", "staff stations base_points teamwork_points",
     "active = min(staff, stations); "
     "helpers = min(active, staff - active); "
     "active * base_points + helpers * min(base_points, teamwork_points)",
     "Output points per shift with one operator and at most one helper per station. Use nonnegative point values.",
     "Keep helper output below primary output to encourage new stations.",
     [(3, 2, 5, 2, 12), (6, 2, 5, 2, 14), (0, 2, 5, 2, 0)]),
    ("labor", "strike", "grievances threshold support members contract_active",
     "1 if contract_active == 0 and grievances >= threshold and members > 0 and 2 * support > members else 0",
     "Strike flag requiring grievance points, an expired agreement and a strict majority of members in support.",
     "Raise the grievance threshold to tolerate short disruptions.",
     [(6, 6, 5, 10, 0, 0), (6, 6, 6, 10, 0, 1), (8, 6, 8, 10, 1, 0)]),
    ("labor", "worker-assignment", "skill required walk_ticks shift_ticks bonus",
     "productive = max(0, shift_ticks - 2 * walk_ticks); "
     "productive * (1 + min(bonus, skill - required)) if skill >= required and productive > 0 else -1",
     "Assignment score in effective work ticks with nonnegative bonus cap per tick. Reject -1 for no productive time or inadequate skill.",
     "Lower the bonus cap to prefer nearby workers.",
     [(5, 3, 2, 10, 1, 12), (3, 3, 5, 10, 1, -1), (2, 3, 1, 10, 1, -1)]),
    ("labor", "citizen-allocation", "citizens food_need food_each locked_farmers",
     "needed = ceil(food_need / food_each) if food_each > 0 else 0; "
     "citizens - min(citizens, max(locked_farmers, needed))",
     "Citizens free for other jobs after securing whole food units per day. Zero farm yield keeps only locked farmers.",
     "Recompute food deficits separately when farms cannot meet demand.",
     [(8, 13, 3, 2, 3), (8, 5, 3, 4, 4), (8, 12, 0, 2, 6)]),
    ("labor", "specialist-slot", "rooms slots_each occupied trainees mentors",
     "vacant = max(0, rooms * slots_each - occupied); "
     "supervised = min(trainees, mentors); "
     "min(vacant, supervised)",
     "New specialists seated with a dedicated mentor for each trainee.",
     "Raise mentor supply before expanding empty classrooms.",
     [(3, 2, 4, 4, 3, 2), (3, 2, 2, 4, 1, 1), (3, 2, 6, 1, 1, 0)]),
    ("labor", "staff-training", "level points cost step max_level",
     "need = cost + level * step; "
     "points - need if level < max_level and points >= need else points",
     "Skill points left after at most one training purchase. Use positive initial cost and whole cost increments.",
     "Advance a level only when points decrease and carry excess to the next session.",
     [(2, 10, 4, 3, 5, 0), (2, 9, 4, 3, 5, 9), (5, 20, 4, 3, 5, 20)]),
    ("labor", "wage-negotiation", "offer desired commute_ticks cost_per_tick housing_bonus fallback",
     "net = offer + housing_bonus - commute_ticks * cost_per_tick; "
     "1 if net >= desired and net > fallback else 0",
     "Accept flag when daily coin value after commute meets the desired wage and beats the current alternative.",
     "Increase housing bonuses near hard-to-staff workplaces.",
     [(10, 8, 2, 2, 2, 7, 1), (10, 8, 2, 2, 2, 8, 0), (9, 8, 2, 2, 2, 5, 0)]),
    ("labor", "commute-time", "walk_ticks wait_ticks ride_ticks transfers transfer_ticks remote",
     "0 if remote > 0 else 2 * (walk_ticks + wait_ticks + ride_ticks + transfers * transfer_ticks)",
     "Round-trip commute ticks from symmetric one-way inputs. Wait covers initial boarding only.",
     "Reduce transfer time to reward linked services.",
     [(2, 1, 5, 2, 3, 0, 28), (2, 1, 5, 0, 3, 0, 16), (2, 1, 5, 2, 3, 1, 0)]),
    ("labor", "crew-coordination", "workers points_each meeting_cost lead_capacity",
     "extra = max(0, workers - lead_capacity); "
     "links = extra * (extra + 1) / 2; "
     "max(0, workers * points_each - links * meeting_cost)",
     "Work points per shift after rising coordination costs beyond the lead's direct capacity. Use nonnegative point costs.",
     "Increase lead capacity for experienced foremen.",
     [(4, 5, 2, 2, 14), (2, 5, 2, 2, 10), (5, 2, 5, 2, 0)]),
    # Population
    ("population", "housing-capacity", "houses beds_each apartments beds_per_flat unusable",
     "max(0, houses * beds_each + apartments * beds_per_flat - unusable)",
     "Habitable resident places across houses and flats after subtracting closed beds.",
     "Mark damaged beds unusable before processing arrivals.",
     [(3, 4, 2, 3, 2, 16), (0, 4, 2, 3, 6, 0), (1, 4, 0, 3, 0, 4)]),
    ("population", "overcrowding", "residents normal emergency_limit",
     "extra = max(0, residents - normal); "
     "min(extra, emergency_limit) / emergency_limit if emergency_limit > 0 else (1 if extra > 0 else 0)",
     "Fraction of extra temporary beds occupied, saturating at one. Overfull districts without extra beds score one.",
     "Scale mood penalties by this fraction and track unhoused residents separately.",
     [(12, 10, 4, .5), (10, 10, 0, 0), (11, 10, 0, 1)]),
    ("population", "homelessness", "households homes displaced temporary",
     "unplaced = max(0, households - max(0, homes - displaced)); "
     "max(0, unplaced - temporary)",
     "Households still needing shelter after homes are lost and temporary placements assigned. Count one household per home.",
     "Allocate emergency shelters to high-displacement blocks first.",
     [(12, 10, 2, 1, 3), (10, 12, 2, 1, 0), (4, 2, 4, 1, 3)]),
    ("population", "immigration", "applicants beds jobs family_size workers_per_family",
     "by_beds = floor(beds / family_size) if family_size > 0 else 0; "
     "by_jobs = floor(jobs / workers_per_family) if workers_per_family > 0 else applicants; "
     "family_size * min(applicants, min(by_beds, by_jobs))",
     "Residents admitted as whole applicant families with beds and jobs. Workers per family cannot exceed family size.",
     "Lower job requirements to attract families with dependents.",
     [(4, 11, 4, 3, 2, 6), (4, 11, 0, 3, 0, 9), (4, 2, 4, 3, 2, 0)]),
    ("population", "emigration", "unhappy residents exit_slots attachment_percent",
     "eligible = min(unhappy, residents); "
     "min(exit_slots, floor(eligible * (100 - attachment_percent) / 100))",
     "Residents leaving this month from the unhappy group after integer attachment percent from 0 to 100.",
     "Increase attachment for established neighborhoods and pool small groups before rounding.",
     [(10, 12, 8, 50, 5), (10, 12, 3, 0, 3), (10, 12, 8, 100, 0)]),
    ("population", "birth-rate", "families births_per_thousand carry room",
     "credit = families * births_per_thousand + carry; "
     "min(room, floor(credit / 1000))",
     "New residents this season using integer births per thousand families and prior thousandth credits below 1000. Room counts available places.",
     "Carry unused fractional credit and discard whole births blocked by housing.",
     [(20, 25, 500, 4, 1), (20, 25, 499, 4, 0), (100, 50, 0, 3, 3)]),
    ("population", "population-dynamics", "population births arrivals departures losses",
     "remaining = max(0, population - losses); "
     "settled = remaining - min(remaining, departures); "
     "settled + births + arrivals",
     "Next population when only surviving prior residents can leave and arrivals enter last.",
     "Use consistent census periods to avoid counting arrivals twice.",
     [(10, 2, 3, 4, 1, 10), (5, 0, 4, 8, 2, 4), (0, 0, 0, 2, 0, 0)]),
    ("population", "public-opinion", "supporters opposed neutral undecided_weight",
     "weighted = supporters + opposed + neutral * undecided_weight; "
     "(supporters - opposed) / weighted if weighted > 0 else 0",
     "Signed approval balance from -1 to 1. Neutral voters carry a fractional weight and empty polls score zero.",
     "Increase neutral weight to dampen small vocal factions.",
     [(6, 2, 4, 0, .5), (2, 6, 4, .5, -.4), (0, 0, 0, 1, 0)]),
    ("population", "civil-unrest", "tension unmet scandals relief calm_decay",
     "shock = 2 * unmet + 5 * scandals; "
     "delta = shock - relief if shock > 0 else -calm_decay - relief; "
     "min(100, max(0, tension + delta))",
     "Next unrest points from 0 to 100. Each unmet need adds two and each scandal five. Calm decay applies only without shocks.",
     "Raise relief points to offset persistent shortages.",
     [(20, 3, 1, 2, 4, 29), (3, 0, 0, 1, 4, 0), (99, 1, 0, 0, 3, 100)]),
    ("population", "refugee-intake", "arrivals beds food daily_ration reserve_days host_cap",
     "need = daily_ration * reserve_days; "
     "supported = floor(food / need) if need > 0 else arrivals; "
     "min(min(arrivals, beds), min(host_cap, supported))",
     "Guests accepted with beds and whole game rations for the reserve period. Zero reserve cost removes the food constraint.",
     "Raise reserve days for longer relief missions.",
     [(10, 8, 20, 2, 3, 9, 3), (10, 8, 20, 2, 0, 9, 8), (5, 6, 5, 2, 3, 9, 0)]),
    ("population", "rationing", "food people usual minimum",
     "share = floor(food / people) if people > 0 else 0; "
     "min(usual, share) if share >= minimum else 0",
     "Equal whole rations per resident, holding stock when even the minimum cannot be met. Minimum must not exceed usual.",
     "Lower the minimum to release small stockpiles sooner.",
     [(18, 5, 4, 2, 3), (9, 5, 4, 2, 0), (22, 5, 4, 2, 4), (0, 0, 4, 2, 0)]),
    ("population", "food-variety", "grain fruit dairy portions",
     "a = 1 if grain >= portions else 0; "
     "b = 1 if fruit >= portions else 0; "
     "c = 1 if dairy >= portions else 0; "
     "a + b + c if portions > 0 else 0",
     "Food groups with enough servings for an entire meal. Zero requested portions gives zero.",
     "Set portions to household size for shared meal bonuses.",
     [(4, 3, 6, 4, 2), (4, 4, 4, 4, 3), (1, 2, 3, 0, 0)]),
    ("population", "needs-system", "rest food social basic_weight",
     "basic = min(rest, food); "
     "basic * basic_weight + social * (1 - basic_weight)",
     "Satisfaction fraction blending the weaker basic need with social contact. All inputs are fractions and rest weight covers both basics.",
     "Raise basic weight to make shortages dominate luxury bonuses.",
     [(.5, 1, 1, .5, .75), (1, 0, 1, 1, 0), (.5, .5, 1, 0, 1)]),
    ("population", "mood-system", "mood target gain loss shock",
     "goal = max(0, target - shock); "
     "mood + min(gain, goal - mood) if goal >= mood else mood - min(loss, mood - goal)",
     "Next mood fraction moving toward a shock-adjusted target. All inputs are fractions per update or current fractions.",
     "Set loss above gain for slow recovery after bad events.",
     [(.5, 1, .25, .5, 0, .75), (.75, .5, .25, .5, .25, .25), (.5, .5, 0, .5, 0, .5)]),
    ("population", "education-level", "basic advanced expert population",
     "weighted = basic + 2 * advanced + 3 * expert; "
     "weighted / population if population > 0 else 0",
     "Mean education tier from zero to three. Counts are mutually exclusive and total at most population.",
     "Compare districts using the same graduation milestones.",
     [(4, 2, 0, 8, 1), (0, 0, 4, 4, 3), (0, 0, 0, 0, 0)]),
    ("population", "property-tax", "assessed exemption rate_per_thousand occupied vacancy_fee",
     "base = max(0, assessed - exemption * occupied); "
     "floor(base * rate_per_thousand / 1000) + vacancy_fee * (1 - occupied)",
     "Period tax coins with an owner-occupancy exemption and empty-property fee. Use whole coin values and integer rate per thousand.",
     "Raise the vacancy fee to discourage vacant holdings.",
     [(1000, 200, 25, 1, 5, 20), (1000, 200, 25, 0, 5, 30), (100, 200, 25, 1, 5, 0)]),
    ("population", "sales-tax", "total exempt rate_percent included",
     "base = max(0, total - exempt); "
     "divisor = 100 + rate_percent if included > 0 else 100; "
     "floor(base * rate_percent / divisor)",
     "Sales tax coins from whole receipt and exempt amounts quoted on the same basis. Set included for tax-inclusive prices. Use a whole nonnegative percent.",
     "Round once per receipt to reduce losses on small items.",
     [(120, 0, 20, 1, 20), (120, 0, 20, 0, 24), (120, 120, 20, 1, 0)]),
    ("population", "budget-deficit", "spending revenue reserves protected_funds",
     "shortage = max(0, spending - revenue); "
     "draw = max(0, reserves - protected_funds); "
     "max(0, shortage - draw)",
     "Unfunded budget coins after drawing only unprotected reserves.",
     "Raise protected funds to preserve cash for emergencies.",
     [(30, 10, 12, 4, 12), (30, 40, 12, 4, 0), (30, 10, 2, 4, 20)]),
    ("population", "subsidy", "applicants budget coins_each minimum_group",
     "places = min(applicants, floor(budget / coins_each)) if coins_each > 0 else applicants; "
     "places if places >= minimum_group else 0",
     "Applicants funded at a fixed coin grant if the program reaches its minimum cohort. Free enrollment covers all applicants.",
     "Reduce grant size when enrollment routinely misses the minimum.",
     [(10, 20, 4, 5, 5), (10, 19, 4, 5, 0), (10, 0, 0, 5, 10)]),
    ("population", "rumor-system", "informed contacts population receptivity",
     "aware = min(informed, population); "
     "reach = min(contacts, population - aware); "
     "aware + reach * receptivity if aware > 0 else 0",
     "Expected informed residents after distinct uninformed contacts with a source. Receptivity is a fraction. Round before storing a whole resident count.",
     "Limit contacts per day to slow news in remote towns.",
     [(5, 8, 10, .5, 7.5), (0, 8, 10, 1, 0), (8, 2, 10, 1, 10)]),
    # Agriculture
    ("agriculture", "sowing", "prepared seeds seeds_each spacing",
     "plots = ceil(prepared / spacing) if spacing > 0 else 0; "
     "min(plots, floor(seeds / seeds_each)) if seeds_each > 0 else 0",
     "Planted cells in one prepared row starting at cell zero. Spacing is pitch in cells. Zero pitch or seed cost disables sowing.",
     "Increase pitch for sprawling crops.",
     [(9, 8, 2, 3, 3), (10, 5, 2, 3, 2), (9, 8, 2, 0, 0)]),
    ("agriculture", "planting-season", "day first last year_days",
     "offset = day - first; "
     "span = last - first; "
     "age = offset + year_days if offset < 0 else offset; "
     "end_day = span + year_days if span < 0 else span; "
     "1 if year_days > 0 and age <= end_day else 0",
     "Planting flag for an inclusive season that may wrap year end. Use zero-based days below year length. Empty calendars disable planting.",
     "Move the last day earlier for long-maturing plants.",
     [(0, 8, 2, 10, 1), (2, 8, 2, 10, 1), (3, 8, 2, 10, 0), (8, 8, 2, 10, 1)]),
    ("agriculture", "soil-moisture", "moisture rain irrigation capacity evaporation uptake",
     "wet = min(capacity, moisture + rain + irrigation); "
     "max(0, wet - evaporation - uptake)",
     "Closing soil water in mm after immediate runoff, evaporation and plant use. Use nonnegative depths.",
     "Raise capacity for moisture-retaining soils.",
     [(6, 8, 1, 10, 2, 3, 5), (1, 0, 0, 10, 2, 0, 0), (2, 1, 3, 10, 1, 1, 4)]),
    ("agriculture", "irrigation", "current target tank efficiency_percent pump_cap",
     "gap = max(0, target - current); "
     "need = ceil(100 * gap / efficiency_percent) if efficiency_percent > 0 else 0; "
     "min(need, min(tank, pump_cap))",
     "Whole liters pumped to approach target root water with integer delivery percent from 0 to 100. Zero efficiency disables pumping.",
     "Debit the full pumped amount and apply only delivered water.",
     [(2, 7, 20, 50, 15, 10), (2, 7, 20, 50, 6, 6), (2, 7, 20, 0, 6, 0)]),
    ("agriculture", "soil-fertility", "fertility harvest_cost compost runoff_percent",
     "remaining = max(0, fertility - harvest_cost); "
     "floor(remaining * (100 - runoff_percent) / 100) + compost",
     "Soil points after crop depletion and runoff followed by fresh compost. Use integer points and runoff percent from 0 to 100.",
     "Apply compost after storms to avoid losing new nutrients.",
     [(12, 4, 3, 25, 9), (3, 5, 2, 25, 2), (6, 0, 0, 100, 0)]),
    ("agriculture", "fertilization", "fertility desired dose_points bags toxicity_limit",
     "gap = max(0, min(desired, toxicity_limit) - fertility); "
     "safe = max(0, toxicity_limit - fertility); "
     "min(bags, min(ceil(gap / dose_points), floor(safe / dose_points))) if dose_points > 0 else 0",
     "Whole bags needed to reach desired game fertility without crossing the point limit. Use whole points per bag.",
     "Use smaller doses near the limit for finer control.",
     [(3, 8, 3, 5, 10, 2), (3, 8, 3, 5, 8, 1), (8, 8, 3, 5, 10, 0)]),
    ("agriculture", "crop-rotation", "previous current streak penalty legume_id bonus",
     "-streak * penalty if previous == current else (bonus if previous == legume_id else 0)",
     "Signed fertility adjustment for integer crop IDs. Streak counts consecutive prior seasons of the previous crop. Use nonnegative point values.",
     "Raise repeat penalty to discourage monocultures.",
     [(2, 2, 3, 2, 2, 4, -6), (2, 3, 3, 2, 2, 4, 4), (1, 3, 1, 2, 2, 4, 0)]),
    ("agriculture", "fallow-field", "fertility maximum rest_days half_days",
     "gap = max(0, maximum - fertility); "
     "maximum - gap * pow(.5, rest_days / half_days) if half_days > 0 else (maximum if rest_days > 0 else min(fertility, maximum))",
     "Fertility points recovering toward a ceiling over rest days. Zero half-life restores fully after any rest.",
     "Increase half-life to make field rotation more important.",
     [(4, 12, 4, 2, 10), (4, 12, 0, 0, 4), (4, 12, 1, 0, 12)]),
    ("agriculture", "pollination", "flowers visits compatible_percent hives visits_each",
     "contacts = min(flowers, min(visits, hives * visits_each)); "
     "floor(contacts * compatible_percent / 100)",
     "Fruit set from distinct flower visits capped by hive activity and integer compatibility percent from 0 to 100.",
     "Place compatible varieties together before adding hives.",
     [(12, 10, 75, 2, 4, 6), (12, 10, 100, 0, 4, 0), (5, 10, 100, 2, 4, 5)]),
    ("agriculture", "greenhouse", "outside_c sunlight_gain target_c heat_cap vent_cap",
     "passive = outside_c + sunlight_gain; "
     "passive + min(heat_cap, target_c - passive) if passive < target_c else passive - min(vent_cap, passive - target_c)",
     "Interior temperature for signed outside and target Celsius values with nonnegative solar gain and capped heating and cooling in degrees. One-step game approximation.",
     "Expand vent capacity for bright seasons.",
     [(5, 3, 15, 4, 2, 12), (20, 5, 15, 4, 2, 23), (12, 3, 15, 4, 2, 15)]),
    ("agriculture", "weed-control", "weeds empty_tiles seeds removed mulch_percent",
     "left = max(0, weeds - removed); "
     "room = empty_tiles + weeds - left; "
     "left + min(room, floor(seeds * (100 - mulch_percent) / 100))",
     "Next weed tiles after clearing and reseeding. Empty tiles exclude current weeds and mulch is an integer percent from 0 to 100.",
     "Increase mulch to slow regrowth on newly cleared cells.",
     [(5, 3, 6, 2, 50, 6), (5, 0, 9, 2, 0, 5), (5, 0, 9, 5, 100, 0)]),
    ("agriculture", "crop-disease", "affected lost isolated resistant_fraction",
     "standing = max(0, affected - lost); "
     "exposed = max(0, standing - isolated); "
     "exposed * (1 - resistant_fraction)",
     "Expected crop tiles needing blight treatment after losses and isolation. Resistance is a fraction of the remaining exposed crop.",
     "Increase resistance for hardy cultivars and retain fractional estimates for forecasts.",
     [(10, 2, 2, .5, 3), (10, 2, 8, 0, 0), (10, 0, 0, 0, 10)]),
    ("agriculture", "crop-regrowth", "harvested perennial cooldown days_passed uprooted",
     "-1 if uprooted > 0 or perennial == 0 else (max(0, cooldown - days_passed) if harvested > 0 else 0)",
     "Days until a mature plant can be picked again. A -1 requires replanting. Harvested marks the start of regrowth.",
     "Give perennial crops longer cooldowns to offset saved seed costs.",
     [(1, 1, 5, 2, 0, 3), (1, 1, 5, 5, 0, 0), (1, 0, 5, 2, 0, -1)]),
    ("agriculture", "harvest-yield", "mature units_each water_percent nutrient_percent bonus_units",
     "potential = mature * units_each; "
     "factor = min(water_percent, nutrient_percent); "
     "floor(potential * factor / 100) + (bonus_units if factor == 100 and mature > 0 else 0)",
     "Whole produce limited by the scarcer input plus a perfect-field bonus. Use integer percentages from 0 to 100.",
     "Increase the bonus to reward maintaining both supplies.",
     [(5, 4, 75, 50, 3, 10), (5, 4, 100, 100, 3, 23), (0, 4, 100, 100, 3, 0)]),
    ("agriculture", "seed-saving", "harvest food_commitment future_plots seeds_each seeds_per_crop",
     "spare = max(0, harvest - food_commitment); "
     "need = future_plots * seeds_each; "
     "min(spare, ceil(need / seeds_per_crop)) if seeds_per_crop > 0 else 0",
     "Harvest units to reserve for next planting after protecting food orders.",
     "Increase seeds per crop for varieties that spread quickly.",
     [(12, 4, 5, 2, 3, 4), (7, 5, 5, 2, 3, 2), (7, 5, 5, 2, 0, 0)]),
    ("agriculture", "livestock-grazing", "grass animals bite reserve recovery maximum",
     "eaten = min(max(0, grass - reserve), animals * bite); "
     "min(maximum, grass - eaten + recovery)",
     "Pasture points after one day of grazing above a reserve and overnight recovery. Bite counts points per animal.",
     "Increase the reserve to protect regrowth at the cost of supplemental feed.",
     [(20, 4, 5, 6, 3, 25, 9), (20, 1, 5, 6, 3, 25, 18), (20, 0, 5, 6, 8, 25, 25)]),
    ("agriculture", "carrying-capacity", "daily_growth fodder winter_days daily_feed stalls",
     "summer = floor(daily_growth / daily_feed) if daily_feed > 0 else stalls; "
     "winter = floor(fodder / (winter_days * daily_feed)) if winter_days * daily_feed > 0 else stalls; "
     "min(stalls, min(summer, winter))",
     "Sustainable herd size under daily pasture regrowth and separate winter stores. Feed uses whole units per animal-day and zero need removes feed limits.",
     "Build winter stores before expanding stalls.",
     [(20, 60, 10, 2, 15, 3), (20, 60, 0, 2, 15, 10), (20, 60, 0, 0, 15, 15)]),
    ("agriculture", "incubation", "progress warmth target tolerance hours required",
     "gap = abs(warmth - target); "
     "earned = hours if gap <= tolerance else 0; "
     "min(required, progress + earned)",
     "Accumulated incubation hours under constant warmth points within an inclusive tolerance. Required caps progress.",
     "Widen tolerance for forgiving hatchery upgrades.",
     [(3, 6, 8, 2, 4, 10, 7), (3, 5, 8, 2, 4, 10, 3), (9, 8, 8, 2, 4, 10, 10)]),
    ("agriculture", "crop-growth", "progress mean_c baseline_c ceiling_c days water_fraction",
     "heat = max(0, min(mean_c, ceiling_c) - baseline_c); "
     "progress + heat * days * water_fraction",
     "Growth degree-days over a constant period with signed Celsius temperatures, ordered base and ceiling and fractional water availability.",
     "Increase the base temperature for warm-season varieties.",
     [(4, 20, 10, 18, 2, .5, 12), (4, 5, 10, 18, 2, 1, 4), (0, 15, 10, 18, 3, 1, 15)]),
    ("agriculture", "automatic-harvesting", "ripe reach fuel fuel_per_tile bin_space units_each",
     "powered = floor(fuel / fuel_per_tile) if fuel_per_tile > 0 else ripe; "
     "room = floor(bin_space / units_each) if units_each > 0 else 0; "
     "min(min(ripe, reach), min(powered, room))",
     "Whole ripe tiles harvested in a pass limited by reachable ripe tiles, integer fuel tokens and produce space. Zero yield skips harvest.",
     "Increase bin space to avoid repeated unloading stops.",
     [(10, 8, 12, 2, 10, 2, 5), (10, 8, 12, 2, 20, 2, 6), (10, 8, 0, 0, 0, 2, 0)]),
    ("agriculture", "orchard-shade", "tree_height shadow_ratio row_gap canopy_width",
     "extent = tree_height * shadow_ratio + canopy_width / 2; "
     "min(1, max(0, extent - row_gap) / canopy_width) if canopy_width > 0 else 0",
     "Fraction of an adjacent canopy strip shaded in a side view. Use nonnegative lengths, shadow length per height and gap to the near edge from the trunk.",
     "Increase row gaps for sun-loving fruit.",
     [(4, 1, 4, 2, .5), (4, 1, 5, 2, 0), (4, 1, 2, 2, 1)]),
    ("agriculture", "frost-cover", "plots blankets cover_each hardy cold_snap",
     "vulnerable = max(0, plots - hardy); "
     "max(0, vulnerable - blankets * cover_each) if cold_snap > 0 else 0",
     "Plots losing a growth turn during a cold snap after protecting susceptible plots first.",
     "Increase blanket coverage to reduce winter chores.",
     [(10, 2, 3, 1, 1, 3), (10, 2, 3, 1, 0, 0), (10, 3, 3, 1, 1, 0)]),
    ("agriculture", "compost-mix", "greens browns green_parts brown_parts bin_space",
     "a = floor(greens / green_parts) if green_parts > 0 else 0; "
     "b = floor(browns / brown_parts) if brown_parts > 0 else 0; "
     "size = green_parts + brown_parts; "
     "min(min(a, b), floor(bin_space / size)) * size if size > 0 else 0",
     "Total waste units added in complete green and brown bundles. Both integer recipe parts must be positive to load.",
     "Set bin space to a multiple of bundle size to avoid stranded room.",
     [(9, 6, 2, 1, 10, 9), (9, 2, 2, 1, 10, 6), (9, 2, 0, 1, 10, 0)]),
    ("agriculture", "animal-husbandry", "animals fed groomed base_yield bonus_yield",
     "healthy = min(animals, fed); "
     "pampered = max(0, healthy + min(animals, groomed) - animals); "
     "healthy * base_yield + pampered * bonus_yield",
     "Conservative daily produce when only counts of fed and groomed animals are known. Bonus uses their minimum guaranteed overlap.",
     "Track individual care if players need precise bonuses for favored animals.",
     [(10, 8, 7, 2, 3, 31), (10, 6, 4, 2, 3, 12), (0, 0, 0, 2, 3, 0)]),
]
