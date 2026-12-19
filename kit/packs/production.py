"""Standalone production game rules. Supply prior state on each step.

Counts and tick durations are nonnegative integers unless stated otherwise.
Use 0/1 flags and fractions in [0, 1]. Keep integer intermediates below 2**53.
Each example ends with the expected return value.
"""

from ._rounding import boundary

RULES = [
    # Manufacturing
    ("manufacturing", "batch-production", "queued lot_size oldest_ticks timeout_ticks",
     "lot = min(queued, lot_size); "
     "lot if queued >= lot_size or oldest_ticks >= timeout_ticks else 0",
     "Units to start together, allowing a short lot on timeout.",
     "Raise the timeout to favor full batches.",
     [(3, 4, 4, 5, 0), (3, 4, 5, 5, 3), (6, 4, 0, 5, 4)]),
    ("manufacturing", "continuous-production", "carry_ml ml_per_tick ticks bottle_ml",
     "total = carry_ml + ml_per_tick * ticks; "
     "bottles = total / bottle_ml if bottle_ml > 0 else 0; "
     f"max(0, total - {boundary('bottles', 'floor')} * bottle_ml)",
     "Liquid left in ml after sealing all possible bottles. Fractional ml are allowed and zero size pauses sealing.",
     "Store the remainder to preserve low flow rates.",
     [(2, 3, 2, 4, 0), (2, 3, 3, 4, 3), (2, 3, 2, 0, 8),
      (0, 0.3, 1, 0.1, 0), (0, 0.299, 1, 0.1, 0.099)]),
    ("manufacturing", "setup-time", "old_recipe new_recipe hot clean_ticks warm_ticks",
     "0 if old_recipe == new_recipe else clean_ticks + (0 if hot > 0 else warm_ticks)",
     "Changeover ticks for integer recipe IDs on a shared press.",
     "Increase cleaning time to reward grouping similar orders.",
     [(1, 1, 0, 4, 3, 0), (1, 2, 1, 4, 3, 4), (1, 2, 0, 4, 3, 7)]),
    ("manufacturing", "production-quota", "quota completed ticks_left lanes",
     "gap = max(0, quota - completed); "
     "ceil(gap / (ticks_left * lanes)) if ticks_left * lanes > 0 else (-1 if gap > 0 else 0)",
     "Required units per lane per remaining tick, or -1 if no capacity remains for an open quota.",
     "Compare with rated speed before paying for extra lanes.",
     [(20, 8, 5, 2, 2), (10, 10, 0, 1, 0), (10, 1, 3, 0, -1)]),
    ("manufacturing", "make-to-order", "ordered delivered started lot",
     "needed = max(0, ordered - delivered - started); "
     "ceil(needed / lot) if lot > 0 else 0",
     "New fixed lots to cover confirmed orders. Started units exclude deliveries.",
     "Pool compatible orders before rounding to reduce leftovers.",
     [(17, 4, 2, 5, 3), (9, 6, 3, 4, 0), (8, 0, 0, 0, 0)]),
    ("manufacturing", "make-to-stock", "available pending low target run_cap",
     "position = available + pending; "
     "min(run_cap, max(0, target - position)) if position <= low else 0",
     "Units to release when projected stock hits the low mark.",
     "Widen the gap between low and target for longer runs.",
     [(3, 2, 5, 12, 6, 6), (3, 3, 5, 12, 6, 0), (1, 4, 5, 8, 6, 3)]),
    ("manufacturing", "just-in-time-production", "due_tick transit_ticks setup_ticks units ticks_each now_tick",
     "max(0, due_tick - now_tick - transit_ticks - setup_ticks - units * ticks_each)",
     "Ticks to wait before launching a serial order. Zero means launch now.",
     "Include dock delays in transit to start earlier.",
     [(30, 3, 2, 4, 5, 1, 4), (25, 3, 2, 4, 5, 0, 0), (5, 1, 1, 0, 2, 1, 2)]),
    ("manufacturing", "work-in-progress", "tokens active returned waiting",
     "live = max(0, active - returned); "
     "live + min(waiting, max(0, tokens - live))",
     "Live jobs after returning tokens and admitting waiting jobs. Lower caps grandfather active jobs.",
     "Increase tokens until the bottleneck stays busy.",
     [(5, 4, 2, 6, 5), (2, 4, 1, 2, 3), (5, 1, 1, 0, 0)]),
    ("manufacturing", "buffer-storage", "stock arrivals requests capacity bypass",
     "served = min(requests, stock + arrivals) if bypass > 0 else min(stock, requests); "
     "min(capacity, stock + arrivals - served)",
     "Closing stock with excess discarded. Bypass permits same-tick pickup of arrivals.",
     "Disable bypass for a mandatory staging tick.",
     [(2, 5, 4, 6, 1, 3), (2, 5, 4, 6, 0, 5), (2, 8, 0, 6, 1, 6)]),
    ("manufacturing", "machine-utilization", "scheduled_ticks planned_stop_ticks idle_ticks fault_ticks",
     "window = max(0, scheduled_ticks - planned_stop_ticks); "
     "max(0, window - idle_ticks - fault_ticks) / window if window > 0 else 0",
     "Busy fraction of scheduled time excluding planned stops. Count disjoint intervals.",
     "Track faults separately to distinguish repairs from starvation.",
     [(10, 2, 1, 1, .75), (5, 5, 0, 0, 0), (6, 2, 0, 0, 1)]),
    ("manufacturing", "cycle-time", "load_ticks process_ticks unload_ticks overlap_ticks",
     "handling = load_ticks + unload_ticks; "
     "handling + process_ticks - min(overlap_ticks, min(handling, process_ticks))",
     "Steady ticks per cycle with handling overlapping another part's processing.",
     "Raise overlap for automated loaders.",
     [(2, 6, 2, 0, 10), (2, 6, 2, 8, 6), (3, 1, 1, 2, 4)]),
    ("manufacturing", "takt-time", "shift_ticks break_ticks demand",
     "floor(max(0, shift_ticks - break_ticks) / demand) if demand > 0 else -1",
     "Maximum whole ticks per unit to meet demand. No orders give -1 and zero requires parallel work.",
     "Set station cycle times below this budget for slack.",
     [(50, 5, 8, 5), (4, 2, 3, 0), (4, 0, 0, -1)]),
    ("manufacturing", "line-balancing", "heavy light movable",
     "after = max(heavy - movable, light + movable); "
     "max(heavy, light) - after if movable <= heavy else 0",
     "Signed cycle ticks saved moving an indivisible task between two stations. Oversized tasks stay put and save zero.",
     "Move only positive savings and recompute loads.",
     [(10, 4, 3, 3), (10, 4, 6, 0), (10, 4, 8, -2),
      (10, 4, 7, -1), (10, 4, 11, 0)]),
    ("manufacturing", "bottleneck", "rate_a rate_b parts_a parts_b",
     "left = rate_a * parts_b; "
     "right = rate_b * parts_a; "
     "0 if left == right else (1 if left < right else 2)",
     "Limiting feeder ID, zero for a tie. Use integer parts per tick and positive recipe counts.",
     "Upgrade the returned feeder before increasing assembly speed.",
     [(4, 4, 2, 1, 1), (4, 2, 2, 1, 0), (6, 2, 2, 1, 2)]),
    ("manufacturing", "production-chain", "units stage_a stage_b stage_c",
     "first = stage_a + stage_b + stage_c; "
     "first + (units - 1) * max(stage_a, max(stage_b, stage_c)) if units > 0 else 0",
     "Ticks to finish an empty three-stage pipeline with unlimited buffers and fixed ticks per stage.",
     "Shorten the longest stage to improve long runs.",
     [(0, 2, 4, 3, 0), (1, 2, 4, 3, 9), (4, 2, 4, 3, 21)]),
    ("manufacturing", "byproduct", "runs waste_each waste_space vented",
     "room = floor(waste_space / waste_each) if waste_each > 0 else runs; "
     "runs if vented > 0 else min(runs, room)",
     "Runs possible before byproduct storage blocks production. Venting discards excess.",
     "Reduce waste space to make recycling more urgent.",
     [(4, 3, 8, 0, 2), (4, 3, 8, 1, 4), (4, 3, 0, 0, 0)]),
    ("manufacturing", "quality-control", "inspected defects allowed_percent minimum_sample",
     "0 if inspected < max(1, minimum_sample) else (-1 if 100 * defects > inspected * allowed_percent else 1)",
     "Lot decision with defects within inspected count and integer tolerance 0 to 100. Hold 0, reject -1, accept 1.",
     "Increase the minimum sample for costly lots.",
     [(9, 2, 10, 10, 0), (10, 1, 10, 10, 1), (10, 2, 10, 10, -1)]),
    ("manufacturing", "maintenance", "age_ticks wear_limit ticks_next spare_kits",
     "0 if age_ticks + ticks_next <= wear_limit else (1 if spare_kits > 0 else -1)",
     "Preflight action for the next run. Continue 0, service 1, wait for parts -1. Run length must fit a new tool.",
     "Reduce the wear limit to increase pressure on spare supply.",
     [(7, 10, 3, 0, 0), (8, 10, 3, 0, -1), (8, 10, 3, 1, 1)]),
    ("manufacturing", "machine-warmup", "heat powered gain loss target",
     "next_heat = heat + gain if powered > 0 else heat - loss; "
     "min(target, max(0, next_heat))",
     "Next heat points with nonnegative point rates per tick and target cap.",
     "Reduce cooling loss to allow short power interruptions.",
     [(3, 1, 4, 2, 6, 6), (3, 0, 4, 2, 6, 1), (1, 0, 4, 2, 6, 0)]),
    ("manufacturing", "tool-change-count", "cuts remaining fresh_life",
     "extra = max(0, cuts - remaining); "
     "ceil(extra / fresh_life) if fresh_life > 0 else (-1 if extra > 0 else 0)",
     "Fresh blades needed beyond the loaded blade, or -1 for impossible work. Life counts cuts.",
     "Reserve this many blades before unattended runs.",
     [(4, 4, 5, 0), (10, 4, 5, 2), (6, 4, 0, -1)]),
    ("manufacturing", "cutting-stock", "bar_mm piece_mm kerf_mm trim_mm",
     "pitch = piece_mm + kerf_mm; "
     "floor((max(0, bar_mm - trim_mm) + kerf_mm) / pitch) if piece_mm > 0 else 0",
     "Equal pieces per bar in whole mm with total end trim and kerf only between pieces.",
     "Increase trim for lower-grade bars.",
     [(11, 5, 1, 0, 2), (10, 5, 1, 0, 1), (10, 0, 1, 0, 0)]),
    ("manufacturing", "sheet-nesting", "width height part_w part_h",
     "a = floor(width / part_w) * floor(height / part_h) if part_w * part_h > 0 else 0; "
     "b = floor(width / part_h) * floor(height / part_w) if part_w * part_h > 0 else 0; "
     "max(a, b)",
     "Best single-orientation grid count in integer cells. Mixed rotations may fit more.",
     "Allow rotation only for grain-free stock.",
     [(6, 4, 2, 3, 4), (5, 5, 2, 3, 2), (5, 5, 0, 3, 0)]),
    ("manufacturing", "alloy-correction", "mass grade target additive_grade",
     "gap = target - grade; "
     "gain = additive_grade - target; "
     "0 if gap <= 0 or mass == 0 else (ceil(mass * gap / gain) if gain > 0 else -1)",
     "Whole additive units to raise a nonempty blend to integer grade points, or -1 if unreachable.",
     "Use richer additives to save vat space.",
     [(10, 4, 6, 8, 10), (7, 6, 6, 8, 0), (7, 4, 6, 6, -1)]),
    # Conveyors
    ("conveyors", "conveyor-belt", "position_mm speed_mm_tick ticks leader_mm gap_mm",
     "stop = max(position_mm, leader_mm - gap_mm); "
     "min(stop, position_mm + speed_mm_tick * ticks)",
     "Next position on a straight lane in whole mm using the leader's updated position. Never reverses.",
     "Update front to back and include item length in the gap.",
     [(2, 3, 2, 12, 2, 8), (2, 3, 2, 8, 2, 6), (2, 3, 2, 3, 2, 2)]),
    ("conveyors", "belt-splitter", "incoming left_share total_shares carry",
     "credit = incoming * left_share + carry; "
     "floor(credit / total_shares) if total_shares > 0 else 0",
     "Left output count with integer shares from zero to total and carry below total. Zero total sends all right with zero carry.",
     "Retain unused credit after charging total shares per left item.",
     [(5, 1, 2, 0, 2), (5, 1, 2, 1, 3), (4, 0, 3, 0, 0)]),
    ("conveyors", "priority-merger", "high low streak burst_limit",
     "yield_turn = 1 if low > 0 and streak >= burst_limit else 0; "
     "1 if high > 0 and yield_turn == 0 else (2 if low > 0 else 0)",
     "Lane 1 for priority, 2 for ordinary, 0 idle. Streak counts consecutive priority grants.",
     "Reset streak on ordinary grants and raise the burst limit for urgent cargo.",
     [(2, 3, 1, 2, 1), (2, 3, 2, 2, 2), (2, 0, 5, 2, 1), (0, 0, 0, 2, 0)]),
    ("conveyors", "item-filter", "item_id wanted_id invert min_grade grade",
     "match = 1 if item_id == wanted_id else 0; "
     "1 if match != invert and grade >= min_grade else 0",
     "Pass flag for an integer item ID with optional inverted match and mandatory grade floor.",
     "Invert to exclude one contaminant without relaxing quality.",
     [(3, 3, 0, 2, 2, 1), (3, 3, 1, 2, 3, 0), (4, 3, 1, 2, 1, 0), (4, 3, 1, 2, 2, 1)]),
    ("conveyors", "overflow-diverter", "incoming main_space side_space reserve",
     "main = min(incoming, max(0, main_space - reserve)); "
     "min(side_space, incoming - main)",
     "Items routed sideways after leaving reserved places on the main line.",
     "Raise reserve to admit more downstream injections.",
     [(6, 6, 4, 2, 2), (6, 9, 4, 2, 0), (6, 1, 4, 2, 4)]),
    ("conveyors", "belt-jam", "blocked_ticks occupied moved alarm_ticks",
     "age = blocked_ticks + 1 if occupied > 0 and moved == 0 else 0; "
     "age if age < alarm_ticks else (-1 if age > 0 else 0)",
     "Next stationary tick count or -1 to latch a jam alarm. Restart at zero after clearing.",
     "Set alarm above normal pickup delays.",
     [(2, 1, 0, 4, 3), (3, 1, 0, 4, -1), (3, 1, 1, 4, 0)]),
    ("conveyors", "belt-loop", "position speed ticks length",
     "travel = position + speed * ticks; "
     "travel - length * floor(travel / length) if length > 0 else 0",
     "Loop cell after moving at signed whole cells per tick. Empty loops return zero.",
     "Vary signed speed to reverse carousel direction.",
     [(7, 3, 2, 8, 5), (1, -2, 1, 8, 7), (3, 5, 1, 0, 0)]),
    ("conveyors", "inserter-reach", "dx dy inner outer diagonal",
     "r2 = dx * dx + dy * dy; "
     "1 if r2 >= inner * inner and r2 <= outer * outer and (diagonal > 0 or dx * dy == 0) else 0",
     "Reach flag for signed cell offsets inside an inclusive annulus with optional off-axis grabs.",
     "Increase the inner radius to require transfer stations.",
     [(3, 4, 1, 5, 1, 1), (3, 4, 1, 5, 0, 0), (0, 1, 2, 5, 0, 0)]),
    ("conveyors", "inserter-cycle", "phase elapsed outbound dwell inbound",
     "period = outbound + dwell + inbound; "
     "t = phase + elapsed; "
     "x = t - floor(t / period) * period if period > 0 else 0; "
     "1 if x < outbound else (2 if x < outbound + dwell else (3 if period > 0 else 0))",
     "Arm state from integer ticks. Outbound 1, unloading 2, returning 3, disabled 0.",
     "Extend dwell for slow receivers and keep phase separately.",
     [(0, 2, 3, 2, 3, 1), (0, 3, 3, 2, 3, 2), (1, 4, 3, 2, 3, 3), (0, 1, 0, 0, 0, 0)]),
    ("conveyors", "lane-balancer", "left right transfer_cap",
     "delta = left - right; "
     "shift = min(transfer_cap, floor(abs(delta) / 2)); "
     "shift if delta >= 0 else -shift",
     "Signed item transfer from left to right leaving odd surplus in place.",
     "Lower the cap to let lane congestion persist.",
     [(8, 3, 4, 2), (2, 8, 1, -1), (4, 5, 2, 0)]),
    ("conveyors", "belt-loading", "free_mm item_mm spacing_mm upstream",
     "pitch = item_mm + spacing_mm; "
     "min(upstream, floor(free_mm / pitch)) if item_mm > 0 else 0",
     "Items admitted into a clear stretch in whole mm, including a front gap per item.",
     "Increase spacing to leave room for merges.",
     [(14, 3, 2, 8, 2), (15, 3, 2, 1, 1), (5, 0, 1, 3, 0)]),
    ("conveyors", "sensor-pulse", "previous current sensor reset_flag",
     "1 if reset_flag == 0 and previous < sensor and current >= sensor else 0",
     "One forward crossing flag for signed linear coordinates. Set reset flag on teleports.",
     "Place the sensor upstream by the actuator's travel distance.",
     [(2, 8, 8, 0, 1), (8, 9, 8, 0, 0), (2, 9, 8, 1, 0)]),
    ("conveyors", "sorter-exit", "item_code first_code outlets fallback",
     "index = item_code - first_code; "
     "index + 1 if index >= 0 and index < outlets else fallback",
     "One-based chute for consecutive integer item codes. Fallback is a valid chute or zero to hold.",
     "Reserve a fallback chute for unclassified goods.",
     [(7, 7, 3, 0, 1), (9, 7, 3, 0, 3), (10, 7, 3, 0, 0)]),
    ("conveyors", "pipe-equalization", "left_ml right_ml left_area right_area valve_ml",
     "area = left_area + right_area; "
     "diff = left_ml * right_area - right_ml * left_area; "
     "flow = min(valve_ml, floor(abs(diff) / area)) if left_area * right_area > 0 else 0; "
     "flow if diff >= 0 else -flow",
     "Signed whole ml sent left to right this tick to approach equal levels in two open tanks of integer area. Zero area disconnects.",
     "Throttle the valve to delay leveling.",
     [(12, 0, 2, 1, 9, 4), (0, 12, 2, 1, 3, -3), (6, 3, 2, 1, 9, 0)]),
    # Scheduling
    ("scheduling", "job-priority", "base waited_ticks aging_ticks bonus cap",
     "raises = floor(waited_ticks / aging_ticks) if aging_ticks > 0 else 0; "
     "base + min(cap, raises * bonus)",
     "Job rank with a capped waiting bonus in points. Zero interval disables aging.",
     "Set cap above typical base rank differences to prevent starvation.",
     [(2, 9, 5, 3, 8, 5), (2, 20, 5, 3, 8, 10), (2, 20, 0, 3, 8, 2)]),
    ("scheduling", "critical-ratio", "due_tick now_tick work_ticks",
     "slack = due_tick - now_tick; "
     "slack / work_ticks if work_ticks > 0 else 0",
     "Time available per tick of remaining work. Skip finished jobs, which return zero.",
     "Schedule the lowest ratio first and flag values below one.",
     [(10, 4, 3, 2), (3, 5, 4, -.5), (8, 2, 0, 0)]),
    ("scheduling", "response-ratio", "waited service incumbent_wait incumbent_service",
     "1 if service > 0 and (incumbent_service == 0 or waited * incumbent_service > incumbent_wait * service) else 0",
     "Replace flag for higher wait per service tick. Zero service is ineligible and ties keep the incumbent.",
     "Include setup in service to discourage costly switches.",
     [(4, 2, 6, 4, 1), (3, 2, 6, 4, 0), (3, 0, 2, 1, 0)]),
    ("scheduling", "preemption", "urgent_due now remaining urgent_work switch_ticks",
     "late = now + remaining + urgent_work; "
     "early = now + switch_ticks + urgent_work; "
     "1 if late > urgent_due and early <= urgent_due else 0",
     "Interrupt flag when switching now uniquely saves the urgent deadline. All times in ticks.",
     "Include lost setup in switch time to reduce interruptions.",
     [(10, 3, 6, 3, 1, 1), (10, 3, 4, 3, 1, 0), (10, 3, 6, 3, 5, 0)]),
    ("scheduling", "queue-abandonment", "patience waited ahead ticks_each locked",
     "1 if locked == 0 and waited + ahead * ticks_each > patience else 0",
     "Leave flag for an unlocked order whose predicted wait exceeds patience in ticks.",
     "Lock orders once custom materials are cut.",
     [(8, 2, 2, 3, 0, 0), (7, 2, 2, 3, 0, 1), (7, 2, 2, 3, 1, 0)]),
    ("scheduling", "queue-capacity", "slots regular urgent reserved is_urgent",
     "free = max(0, slots - regular - urgent); "
     "free if is_urgent > 0 else max(0, free - max(0, reserved - urgent))",
     "Open queue places for the incoming class. Existing urgent jobs consume reserves first.",
     "Reserve more places during delivery rushes.",
     [(10, 4, 1, 3, 0, 3), (10, 4, 1, 3, 1, 5), (10, 4, 4, 3, 0, 2)]),
    ("scheduling", "waiting-time", "ahead busy_ticks servers job_ticks",
     "waves = floor(ahead / servers) if servers > 0 else 0; "
     "busy_ticks + waves * job_ticks if servers > 0 else -1",
     "Ticks until service for equal jobs with synchronized servers. No servers gives -1.",
     "Stagger arrivals to avoid just missing a wave.",
     [(2, 3, 3, 4, 3), (3, 3, 3, 4, 7), (1, 0, 0, 4, -1)]),
    ("scheduling", "order-batching", "oldest_due now_ticks transit_ticks pack_ticks limit_ticks",
     "max(0, min(limit_ticks, oldest_due - now_ticks - transit_ticks - pack_ticks))",
     "Extra ticks available to collect orders before packing for the earliest deadline.",
     "Shorten the limit during quiet periods.",
     [(30, 5, 4, 3, 10, 10), (15, 5, 4, 3, 10, 3), (10, 5, 4, 3, 10, 0)]),
    ("scheduling", "rush-production", "work_left free_work coins fee coins_per_work",
     "gap = max(0, work_left - free_work); "
     "bill = fee + gap * coins_per_work; "
     "bill if gap > 0 and bill <= coins else (-1 if gap > 0 else 0)",
     "Coin cost to finish after free work, zero when complete and -1 if unaffordable.",
     "Raise the flat fee to discourage rushing small jobs.",
     [(8, 3, 12, 2, 2, 12), (8, 3, 11, 2, 2, -1), (3, 3, 0, 2, 2, 0)]),
    ("scheduling", "parallel-dispatch", "ready_a ready_b work_a work_b setup_a setup_b",
     "finish_a = ready_a + work_a + setup_a; "
     "finish_b = ready_b + work_b + setup_b; "
     "1 if finish_a < finish_b or (finish_a == finish_b and setup_a <= setup_b) else 2",
     "Machine ID with earliest finish in ticks. Ties minimize setup then favor 1.",
     "Include outstanding reservations in ready times.",
     [(1, 4, 3, 2, 1, 0, 1), (1, 3, 3, 2, 1, 0, 2), (2, 2, 2, 2, 1, 1, 1)]),
    # Inventory
    ("inventory", "safety-stock", "peak_daily peak_days mean_daily mean_days",
     "max(0, peak_daily * peak_days - mean_daily * mean_days)",
     "Extra units covering peak demand over peak lead time above normal usage. Use whole daily counts.",
     "Use moderate peaks to avoid tying up scarce storage.",
     [(6, 5, 4, 3, 18), (4, 3, 4, 3, 0), (5, 0, 3, 0, 0)]),
    ("inventory", "lead-time", "queue_ticks units lot ticks_per_lot shipping_ticks",
     "runs = ceil(units / lot) if lot > 0 else 0; "
     "0 if units == 0 else (queue_ticks + runs * ticks_per_lot + shipping_ticks if lot > 0 else -1)",
     "Ticks from order to receipt for serial fixed lots shipped together. Missing lot capacity gives -1 on demand.",
     "Reduce lot size only if processing time also falls.",
     [(8, 7, 3, 2, 4, 18), (8, 0, 3, 2, 4, 0), (8, 7, 0, 2, 4, -1)]),
    ("inventory", "backorder", "backlog cancelled demand available credit_limit",
     "claims = max(0, backlog - cancelled) + demand; "
     "min(credit_limit, max(0, claims - available))",
     "Unfilled units carried forward after old cancellations and service. Excess claims are lost.",
     "Increase the limit for patient customers.",
     [(6, 2, 4, 3, 9, 5), (1, 3, 2, 2, 9, 0), (6, 0, 4, 1, 5, 5)]),
    ("inventory", "stockout", "streak requested shipped closed",
     "streak if closed > 0 else (streak + 1 if requested > shipped else 0)",
     "Consecutive trading days with unmet demand. Closed days freeze the streak.",
     "Trigger substitution after several misses to ignore isolated delays.",
     [(3, 6, 5, 0, 4), (3, 6, 6, 0, 0), (3, 0, 0, 1, 3)]),
    ("inventory", "inventory-turnover", "opening closing issued",
     "total = opening + closing; "
     "2 * issued / total if total > 0 else (-1 if issued > 0 else 0)",
     "Period turns using average endpoint stock. A -1 marks unmeasured pass-through stock.",
     "Sample shorter periods when deliveries are lumpy.",
     [(8, 4, 12, 2), (0, 0, 3, -1), (0, 0, 0, 0)]),
    ("inventory", "cycle-counting", "recorded counted tolerance lock_flag",
     "delta = counted - recorded; "
     "delta if abs(delta) > tolerance and lock_flag == 0 else 0",
     "Signed ledger correction outside tolerance unless a transfer locks the bin.",
     "Lower tolerance for rare components.",
     [(8, 5, 2, 0, -3), (5, 8, 2, 0, 3), (5, 7, 2, 0, 0), (5, 8, 2, 1, 0)]),
    ("inventory", "first-in-first-out", "older current requested",
     "through = min(requested, older + current); "
     "max(0, through - older)",
     "Units picked from this lot given total older stock and original demand.",
     "Break arrival ties by stable lot ID before computing older stock.",
     [(4, 5, 4, 0), (4, 5, 7, 3), (4, 5, 12, 5)]),
    ("inventory", "first-expired-first-out", "life_a life_b transit minimum_life",
     "need = transit + minimum_life; "
     "1 if life_a >= need and (life_b < need or life_a <= life_b) else (2 if life_b >= need else 0)",
     "Lot ID with least remaining life meeting delivery requirements in ticks. Zero means neither qualifies.",
     "Increase minimum life for customers far from consumption points.",
     [(4, 7, 2, 2, 1), (3, 7, 2, 2, 2), (3, 2, 2, 2, 0)]),
    ("inventory", "warehouse-slotting", "near_steps far_steps near_picks far_picks move_steps",
     "saving = (far_steps - near_steps) * (far_picks - near_picks); "
     "2 * saving - move_steps",
     "Net walking steps saved by swapping two bins for forecast round trips. Move cost includes both bins.",
     "Require a positive margin before rearranging shelves.",
     [(2, 6, 3, 8, 10, 30), (2, 6, 8, 3, 10, -50), (2, 2, 3, 8, 0, 0)]),
    ("inventory", "picking-list", "ordered packed substitutes substitute_ratio",
     "min(ordered, packed + floor(substitutes / substitute_ratio)) if substitute_ratio > 0 else min(ordered, packed)",
     "Primary units covered by packed goods and substitute groups. Zero ratio disables substitution.",
     "Increase the ratio for weaker substitutes.",
     [(8, 3, 7, 2, 6), (8, 3, 7, 0, 3), (4, 3, 7, 2, 4)]),
    ("inventory", "stockpile", "pile target local_need arrivals haul_cap",
     "surplus = pile + arrivals - local_need - target; "
     "min(haul_cap, surplus) if surplus > 0 else max(-haul_cap, surplus)",
     "Signed haul request after local consumption. Positive exports and negative imports aim for target stock.",
     "Set haul cap to the fleet's available capacity.",
     [(10, 5, 2, 1, 3, 3), (3, 5, 1, 1, 4, -2), (5, 5, 0, 0, 4, 0)]),
    ("inventory", "stack-compaction", "items occupied stack_size locked_slots",
     "movable = max(0, occupied - locked_slots); "
     "max(0, movable - ceil(items / stack_size)) if stack_size > 0 else 0",
     "Slots freed by repacking identical movable items. Exclude locked contents from items.",
     "Run before reserving new shelves and keep quest stacks locked.",
     [(11, 5, 5, 1, 1), (6, 4, 3, 2, 0), (0, 3, 4, 1, 2)]),
    ("inventory", "stack-split", "count requested keep_min split_even",
     "goal = floor(count / 2) if split_even > 0 else requested; "
     "min(goal, max(0, count - keep_min))",
     "Units transferred to a new stack while keeping a minimum in the source.",
     "Enable even split for quick handoffs with odd surplus retained.",
     [(7, 1, 0, 1, 3), (7, 6, 3, 0, 4), (3, 2, 3, 0, 0)]),
    ("inventory", "bin-fit", "free_a free_b incoming",
     "a = free_a - incoming; "
     "b = free_b - incoming; "
     "0 if incoming == 0 or max(a, b) < 0 else (1 if a >= 0 and (b < 0 or a <= b) else 2)",
     "Tightest single bin for an indivisible shipment. Zero means skip or no fit.",
     "Use tight fits to preserve large spaces for bulky orders.",
     [(5, 7, 5, 1), (4, 7, 5, 2), (4, 4, 5, 0)]),
    ("inventory", "quarantine-release", "age_ticks hold_ticks tested failed quantity",
     "0 if age_ticks < hold_ticks or tested == 0 else (-quantity if failed > 0 else quantity)",
     "Signed lot disposition. Positive releases, negative discards, zero waits for hold and test.",
     "Extend hold to increase inspection storage pressure.",
     [(4, 5, 1, 0, 8, 0), (5, 5, 1, 0, 8, 8), (5, 5, 1, 1, 8, -8)]),
    ("inventory", "container-deposit", "returned outstanding deposit damaged fee",
     "valid = min(returned, outstanding); "
     "valid * deposit - min(valid, damaged) * min(fee, deposit)",
     "Coins refunded for tracked crates, counting damaged returns first.",
     "Raise deposits to encourage return trips.",
     [(5, 4, 3, 1, 2, 10), (3, 3, 2, 3, 4, 0), (3, 0, 2, 0, 1, 0)]),
    ("inventory", "economic-order-quantity", "demand setup_cost holding_cost",
     "square = 2 * demand * setup_cost / holding_cost if holding_cost > 0 else 0; "
     "base = floor(sqrt(square)); "
     "lot = base + 1 if base * base < square else base; "
     "demand if holding_cost == 0 else max(min(1, demand), lot)",
     "Rounded-up lot estimate for steady period demand, coins per order and coins held per unit per period. Free storage buys the period.",
     "Increase holding costs to favor smaller deliveries.",
     [(100, 2, 4, 10), (20, 0, 2, 1), (20, 2, 0, 20), (0, 2, 2, 0),
      (4503599761588226, 1, 2, 67108866), (4503599761588225, 1, 2, 67108865), (4503599761588224, 1, 2, 67108865)]),
    ("inventory", "days-of-cover", "stock reserved daily_use delivery_days",
     "usable = max(0, stock - reserved); "
     "floor(usable / daily_use) - delivery_days if daily_use > 0 else 0",
     "Signed whole days of stock beyond next delivery. Zero use reports neutral slack.",
     "Expedite lots when slack turns negative.",
     [(20, 2, 4, 3, 1), (10, 2, 4, 3, -1), (0, 0, 0, 5, 0)]),
    ("inventory", "shelf-life-discount", "remaining full_price_ticks floor_percent coins",
     "span = max(1, full_price_ticks); "
     "pct = min(100, floor_percent); "
     "floor(coins * (pct * span + (100 - pct) * min(span, remaining)) / (100 * span)) if remaining > 0 else 0",
     "Sale coins fading linearly toward an integer floor percent before expiry. Full price threshold is at least one tick.",
     "Raise the threshold to start discounts earlier.",
     [(2, 4, 50, 20, 15), (4, 4, 50, 20, 20), (0, 4, 50, 20, 0)]),
    ("inventory", "inventory-puzzle", "grid_width grid_height x y item_width item_height rotated",
     "w = item_height if rotated > 0 else item_width; "
     "h = item_width if rotated > 0 else item_height; "
     "1 if min(x, y) >= 0 and min(w, h) > 0 and x + w <= grid_width and y + h <= grid_height else 0",
     "Bounds flag for a rectangular item at signed top-left cell coordinates. Check occupied cells separately.",
     "Allow quarter turns to ease packing long items.",
     [(4, 3, 2, 0, 3, 2, 0, 0), (4, 3, 2, 0, 3, 2, 1, 1), (4, 3, -1, 0, 3, 2, 1, 0)]),
    # Logistics
    ("logistics", "cross-docking", "incoming outgoing dock_slots unload_tick cutoff_tick sorted_flag",
     "min(incoming, min(outgoing, dock_slots)) if sorted_flag > 0 and unload_tick <= cutoff_tick else 0",
     "Units sent straight to a matching outbound order without storage.",
     "Move cutoff earlier to allow more loading time.",
     [(9, 7, 5, 4, 4, 1, 5), (9, 7, 5, 5, 4, 1, 0), (9, 7, 5, 4, 4, 0, 0)]),
    ("logistics", "transshipment", "arrival first_departure interval handling",
     "ready = arrival + handling; "
     "missed = max(0, ready - first_departure); "
     "first_departure if missed == 0 else (first_departure + ceil(missed / interval) * interval if interval > 0 else -1)",
     "Next connecting departure tick after handling. Zero interval is a one-off trip and -1 means missed.",
     "Shorten handling to catch tighter connections.",
     [(6, 8, 5, 2, 8), (7, 8, 5, 2, 13), (7, 8, 0, 2, -1)]),
    ("logistics", "freight-consolidation", "load_a load_b capacity detour_cost trip_cost",
     "1 if min(load_a, load_b) > 0 and load_a + load_b <= capacity and detour_cost < trip_cost else 0",
     "Combine flag when one vehicle suffices and detour coins cost less than a saved trip.",
     "Include late fees in detour cost to protect urgent goods.",
     [(4, 6, 10, 3, 4, 1), (4, 7, 10, 3, 4, 0), (4, 6, 10, 4, 4, 0)]),
    ("logistics", "backhaul", "capacity returns orders rate detour_fee",
     "load = min(orders, max(0, capacity - returns)); "
     "load if load * rate > detour_fee else 0",
     "Paid units accepted on the return leg after mandatory returns. Rate is net coins per unit.",
     "Set detour fee to include extra handling.",
     [(8, 3, 7, 2, 9, 5), (8, 3, 7, 2, 10, 0), (4, 4, 2, 5, 0, 0)]),
    ("logistics", "empty-running", "outbound_km return_km outbound_load return_load",
     "empty = (outbound_km if outbound_load == 0 else 0) + (return_km if return_load == 0 else 0); "
     "total = outbound_km + return_km; "
     "empty / total if total > 0 else 0",
     "Fraction of nonnegative route distance traveled empty, zero for stationary vehicles.",
     "Offer return contracts when this stays high.",
     [(6, 2, 4, 0, .25), (6, 2, 0, 0, 1), (0, 0, 2, 1, 0)]),
    ("logistics", "cargo-load-factor", "mass mass_cap volume volume_cap",
     "a = mass / mass_cap if mass_cap > 0 else (2 if mass > 0 else 0); "
     "b = volume / volume_cap if volume_cap > 0 else (2 if volume > 0 else 0); "
     "min(2, max(a, b))",
     "Dominant capacity ratio capped at two. Positive cargo with no matching capacity scores two. Use nonnegative quantities.",
     "Pair dense freight with bulky freight to balance constraints.",
     [(3, 6, 6, 8, .75), (5, 4, 1, 4, 1.25), (1, 0, 0, 0, 2), (0, 0, 0, 0, 0)]),
    ("logistics", "delivery-window", "arrival opening closing grace",
     "wait = max(0, opening - arrival); "
     "late = max(0, arrival - closing - grace); "
     "wait - late",
     "Signed delivery ticks. Positive waits, negative penalized lateness, zero accepted. Opening must precede or equal closing.",
     "Increase grace for routes with irregular travel.",
     [(3, 5, 8, 1, 2), (9, 5, 8, 1, 0), (11, 5, 8, 1, -2)]),
    ("logistics", "last-mile-delivery", "stops route_ticks stop_ticks shift_ticks",
     "budget = max(0, shift_ticks - route_ticks); "
     "min(stops, floor(budget / stop_ticks)) if stop_ticks > 0 else (stops if route_ticks <= shift_ticks else 0)",
     "Stops served on a fixed loop with equal handling times and optional skipped stops.",
     "Bundle nearby deliveries to lower stop time.",
     [(8, 10, 3, 20, 3), (8, 10, 0, 10, 8), (8, 10, 0, 9, 0)]),
    ("logistics", "freight-allocation", "supply claim_a claim_b",
     "total = claim_a + claim_b; "
     "pool = min(supply, total); "
     "floor((2 * pool * claim_a + total) / (2 * total)) if total > 0 else 0",
     "Units assigned to customer A in a proportional two-way split. Half-unit ties favor A.",
     "Give B the remaining claimed pool and rotate tie priority between shipments.",
     [(5, 4, 4, 3), (9, 2, 3, 2), (8, 0, 0, 0), (4, 1, 4, 1)]),
    ("logistics", "logistics-network", "supply direct_cap relay_in relay_out shared_cap",
     "via = min(relay_in, relay_out); "
     "min(supply, min(shared_cap, direct_cap + via))",
     "Maximum units per tick across direct and two-hop paths sharing a final link. Assume steady flow without latency.",
     "Upgrade the weaker relay link only when the shared link has spare room.",
     [(20, 3, 4, 6, 9, 7), (20, 3, 4, 6, 5, 5), (0, 3, 4, 6, 5, 0)]),
    ("logistics", "dock-appointment", "start_a duration_a start_b duration_b",
     "max(0, min(start_a + duration_a, start_b + duration_b) - max(start_a, start_b))",
     "Conflicting dock ticks for two appointments with exclusive end times.",
     "Stagger starts by at least the overlap when the later slot ends last.",
     [(2, 6, 4, 2, 2), (2, 6, 8, 2, 0), (2, 6, 6, 4, 2)]),
    ("logistics", "pallet-loading", "cases per_layer layers fragile spare_layers",
     "height = max(0, layers - spare_layers) if fragile > 0 else layers; "
     "size = per_layer * height; "
     "ceil(cases / size) if size > 0 else (-1 if cases > 0 else 0)",
     "Pallets required with top layers left empty for fragile freight. Impossible loads return -1.",
     "Reserve more layers for delicate cargo.",
     [(13, 4, 4, 0, 1, 1), (13, 4, 4, 1, 1, 2), (1, 4, 2, 1, 2, -1)]),
    ("logistics", "delivery-penalty", "late_ticks grace base increment invoice",
     "steps = max(0, late_ticks - grace); "
     "min(invoice, base * steps + increment * steps * (steps - 1) / 2)",
     "Coins forfeited with escalating per-tick fines capped at invoice value.",
     "Raise increment to punish long delays without harsh first misses.",
     [(2, 2, 3, 2, 20, 0), (5, 2, 3, 2, 20, 15), (6, 2, 3, 2, 20, 20)]),
    ("logistics", "import-quota", "requested used quota exempt_units",
     "free = min(requested, exempt_units); "
     "free + min(requested - free, max(0, quota - used))",
     "Units admitted including exemptions outside the period quota.",
     "Charge only the nonexempt portion to quota usage.",
     [(9, 7, 10, 2, 5), (2, 7, 10, 3, 2), (4, 10, 10, 0, 0)]),
    ("logistics", "import-tariff", "value allowance percent minimum",
     "taxable = max(0, value - allowance); "
     "max(minimum, ceil(taxable * percent / 100)) if taxable > 0 and percent > 0 else 0",
     "Duty coins above the allowance with whole percentage and minimum positive assessment when enabled.",
     "Raise allowance to favor small traders.",
     [(100, 50, 5, 2, 3), (49, 50, 5, 2, 0), (51, 50, 5, 2, 2)]),
    ("logistics", "freight-quote", "grams cubic_cm density_divisor block_grams coins_per_block",
     "weight = max(grams, ceil(cubic_cm / density_divisor)) if density_divisor > 0 else grams; "
     "ceil(weight / block_grams) * coins_per_block if block_grams > 0 else -1",
     "Shipping coins using integer dimensions and cm cubed per gram. Zero divisor disables volume pricing and zero block size gives -1.",
     "Lower the divisor to charge more for bulky shipments.",
     [(5, 100, 10, 4, 2, 6), (5, 100, 0, 4, 2, 4), (5, 100, 10, 0, 2, -1)]),
    ("logistics", "dispatch-radius", "x y depot_x depot_y range_cells return_cells",
     "budget = max(0, range_cells - return_cells); "
     "1 if range_cells >= return_cells and abs(x - depot_x) + abs(y - depot_y) <= budget else 0",
     "Reach flag for signed grid cells on open orthogonal roads with a reserved return distance.",
     "Increase return reserve for depots with few chargers.",
     [(3, 4, 0, 0, 10, 3, 1), (3, 4, 0, 0, 10, 4, 0), (0, 0, 0, 0, 1, 2, 0)]),
    ("logistics", "milk-run-load", "onboard deliver collect capacity",
     "after = onboard - deliver; "
     "after + collect if after >= 0 and after + collect <= capacity else -1",
     "Departure load after unloading then picking up at one stop. A -1 rejects the entire stop.",
     "Visit large drop-offs before large pickups.",
     [(8, 5, 7, 10, 10), (8, 4, 7, 10, -1), (2, 3, 1, 10, -1)]),
    ("logistics", "returnable-pool", "daily_ship round_days wash_days spare_percent",
     "circulating = daily_ship * (round_days + wash_days); "
     "circulating + ceil(circulating * spare_percent / 100)",
     "Reusable crates needed for a steady daily dispatch with whole spare percent and whole days out of service.",
     "Shorten wash time before buying extra crates.",
     [(4, 3, 2, 10, 22), (3, 1, 0, 1, 4), (0, 3, 2, 10, 0)]),
    ("logistics", "route-savings", "depot_a depot_b between toll_steps",
     "saving = depot_a + depot_b - between - toll_steps; "
     "max(0, saving)",
     "Travel steps saved joining two round trips on symmetric routes. Distances are nonnegative and tolls use equivalent steps.",
     "Merge the largest savings first after checking vehicle space.",
     [(8, 6, 4, 2, 8), (4, 3, 7, 0, 0), (2, 2, 3, 4, 0)]),
    # Crafting
    ("crafting", "ingredient-substitution", "needed primary alternate per_missing",
     "gap = max(0, needed - primary); "
     "cost = gap * per_missing; "
     "cost if gap == 0 or (per_missing > 0 and cost <= alternate) else -1",
     "Alternate units to consume to finish one recipe. Zero ratio forbids substitution and -1 means blocked.",
     "Raise the ratio to keep primary ingredients valuable.",
     [(5, 3, 6, 3, 6), (5, 3, 5, 3, -1), (5, 5, 0, 0, 0)]),
    ("crafting", "shapeless-crafting", "a b wild need_a need_b",
     "gap = max(0, need_a - a) + max(0, need_b - b); "
     "1 if gap <= wild and a + b + wild == need_a + need_b else 0",
     "Exact unordered match flag for two ingredient types and flexible tokens. Excess items invalidate the recipe.",
     "Restrict wildcard drops to preserve ingredient hunts.",
     [(1, 2, 1, 2, 2, 1), (3, 1, 0, 2, 2, 0), (2, 2, 1, 2, 2, 0)]),
    ("crafting", "shaped-crafting", "left center right first middle last mirror",
     "normal = 1 if left == first and right == last else 0; "
     "1 if center == middle and (normal > 0 or (mirror > 0 and left == last and right == first)) else 0",
     "Three-cell recipe match with integer item IDs and zero for empty cells.",
     "Enable mirroring for reversible patterns.",
     [(1, 0, 2, 1, 0, 2, 0, 1), (2, 0, 1, 1, 0, 2, 0, 0), (2, 0, 1, 1, 0, 2, 1, 1)]),
    ("crafting", "catalyst", "charges cycles wear_every offset",
     "wear = floor((offset + cycles) / wear_every) if wear_every > 0 else 0; "
     "max(0, charges - wear)",
     "Remaining catalyst charges after completed cycles. Offset counts prior cycles since wear, below the positive interval. Zero interval disables wear.",
     "Carry the cycle remainder to prevent free short batches.",
     [(4, 3, 4, 1, 3), (4, 3, 4, 0, 4), (1, 10, 4, 1, 0)]),
    ("crafting", "material-grade", "grade_a grade_b skill skill_cap",
     "weak = min(grade_a, grade_b); "
     "gap = abs(grade_a - grade_b); "
     "weak + min(floor(gap / 2), min(skill, skill_cap))",
     "Craft grade starting from the weaker part and limited by average grade and skill points.",
     "Increase skill cap to make mixed materials more useful.",
     [(2, 8, 4, 2, 4), (7, 2, 5, 5, 4), (3, 3, 5, 5, 3)]),
    ("crafting", "crafting-station", "station_tier required_tier portable penalty unlocked",
     "tier = max(0, station_tier - penalty * portable); "
     "1 if unlocked > 0 and tier >= required_tier else 0",
     "Recipe access flag after a portable station's tier penalty and recipe unlock check.",
     "Lower the penalty to support field crafting.",
     [(4, 3, 1, 1, 1, 1), (4, 3, 1, 2, 1, 0), (4, 3, 0, 2, 0, 0)]),
    ("crafting", "blueprint", "known fragments required research_points cost",
     "1 if known > 0 or (fragments >= required and research_points >= cost) else 0",
     "Next permanent unlock flag after checking both fragments and research points.",
     "Deduct costs only on the transition from unknown to known.",
     [(0, 4, 5, 8, 4, 0), (0, 5, 5, 4, 4, 1), (1, 0, 5, 0, 4, 1)]),
    ("crafting", "item-upgrade", "level max_level shards base_cost step_cost",
     "price = base_cost + level * step_cost; "
     "level + 1 if level < max_level and shards >= price else level",
     "Level after one upgrade attempt with linearly rising shard cost.",
     "Charge the quoted price only when the level advances.",
     [(2, 5, 4, 2, 1, 3), (2, 5, 3, 2, 1, 2), (5, 5, 9, 2, 1, 5)]),
    ("crafting", "cooking-system", "elapsed ideal tolerance burn_ticks",
     "error = abs(elapsed - ideal); "
     "excess = max(0, error - tolerance); "
     "1 if excess == 0 else (max(0, 1 - excess / burn_ticks) if burn_ticks > 0 else 0)",
     "Timing quality fraction with symmetric undercook and overcook penalties in ticks.",
     "Widen tolerance to make perfect dishes easier.",
     [(8, 10, 2, 4, 1), (14, 10, 2, 4, .5), (13, 10, 2, 0, 0)]),
    ("crafting", "alchemy", "acid base neutralizer potency",
     "imbalance = max(0, abs(acid - base) - neutralizer); "
     "max(0, min(acid, base) * potency - imbalance * imbalance)",
     "Potion points from matched reagent pairs with a quadratic penalty for unbuffered excess. Potency is nonnegative points per pair.",
     "Add neutralizer to forgive uneven mixes.",
     [(4, 4, 0, 3, 12), (7, 4, 1, 3, 8), (8, 2, 1, 3, 0)]),
    ("crafting", "recipe-discovery", "seen success insight threshold novelty",
     "gain = novelty if seen == 0 else (1 if success > 0 else 0); "
     "min(threshold, insight + gain)",
     "Next insight points. New combinations grant novelty even on failure, repeats reward only success.",
     "Make novelty exceed one to favor experimentation.",
     [(0, 0, 2, 8, 4, 6), (1, 0, 2, 8, 4, 2), (1, 1, 7, 8, 4, 8)]),
    ("crafting", "disassembly-return", "installed intact guaranteed chance roll",
     "pool = min(installed, intact); "
     "safe = min(pool, guaranteed); "
     "safe + (pool - safe if roll < chance else 0)",
     "Recovered parts with one shared bonus roll in [0, 1) for all intact parts beyond the guarantee. Chance is a fraction.",
     "Raise the guarantee to reduce variance without changing jackpot size.",
     [(6, 5, 2, .5, .5, 2), (6, 5, 2, .5, .4, 5), (6, 1, 2, 0, 0, 1)]),
    ("crafting", "recipe-scaling", "servings base_servings ingredient pack_size",
     "den = base_servings * pack_size; "
     "ceil(servings * ingredient / den) if den > 0 else (-1 if servings * ingredient > 0 else 0)",
     "Whole ingredient packs to buy for scaled servings, or -1 for invalid nonempty requirements.",
     "Round after combining requests to reduce waste.",
     [(5, 2, 3, 4, 2), (0, 2, 3, 4, 0), (2, 0, 3, 4, -1)]),
    ("crafting", "mold-wear", "defects streak limit polished",
     "age = 0 if polished > 0 else streak; "
     "min(limit, age + defects) if defects > 0 else max(0, age - 1)",
     "Next mold fault points. Polishing clears old points before inspection and clean runs remove one point.",
     "Disable the mold at the limit until polished.",
     [(2, 4, 5, 0, 5), (2, 4, 5, 1, 2), (0, 4, 5, 0, 3)]),
    ("crafting", "kiln-soak", "progress heat lower upper ticks decay",
     "gain = ticks if heat >= lower and heat <= upper else -ticks * decay; "
     "max(0, progress + gain) if heat <= upper else 0",
     "Next soak ticks at constant heat points with ordered limits. Cold loses progress at a nonnegative rate and overheating resets it.",
     "Narrow the band for advanced ceramics.",
     [(4, 6, 5, 7, 3, 2, 7), (4, 4, 5, 7, 1, 2, 2), (4, 8, 5, 7, 1, 2, 0)]),
]
