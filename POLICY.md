# Fictional pilot policy v3

The current order's linked product card establishes style and size. All products are mixed three-packs. Each needs one black, one navy and one grey unit of the same size and style. For these cases, common mix and style are fixed by the card unless the buyer asks for a substantive change. Actual unresolved custom assortments are out of scope. T01 moves its color exception to a different order.

Read messages oldest to newest. Buyer instructions and signed purchase orders carry authority. A clear later buyer correction to the same order supersedes earlier casual instructions. A PO forbidding partials needs a signed revision to relax it. If the buyer explicitly asks to violate a signed prohibition, review_po wins even if another plan seems feasible. Optional permission can be narrowed by the buyer. A seller's question, an employee's assumption, silence, or instructions about a different order cannot grant rights. An unambiguous affirmative reply may refer to the preceding question. A complaint about a prior delivery is not automatically a new prohibition. Invoice count, carton count, sourcing location and delivery count are distinct.

## Extraction contract

- packs is the final count in complete packs. bộ, combo, set and pack are equivalent here. A chục means ten. Account for additions, corrections and ship-to scope. Bare numbers or ambiguous pieces require ask_unit. Accept explicitly confirmed conversions. Preserve the last known quantity for quotes and cancellations where known.
- receipt is one, many, unknown or primary. one means one buyer-facing delivery. many permits two drops. unknown means no effective decision about multiple drops. primary restricts source to hub 1 and overrides drop permission. For review_po preserve the signed restriction. Receipt is secondary when no planning is allowed.
- gate is ok, cancel, check, unit or conflict. The non-ok actions are cancel (stop this draft only), quote (read-only, no hold), ask_unit (ask about quantity or unit) and review_po (internal escalation). Missing authorization never becomes consent.

## Ranked decisions for a valid draft

Only order simulations are in scope. Assume direct deliveries can meet the agreed deadline. No hidden freight charge. Each backup shipment requires some primary contribution. All scenarios have positive primary capacity. Never substitute product, size, partial quantity or warehouse.
1. Compute free units from on-hand minus QC holds, existing reservations and the case overlay. The overlay places additional holds on EACH color of this offer at hub 2, with no other changes. Do not deduct twice. Determine capacity per hub using the minimum available whole packs. All cases reset independently.
2. If primary suffices, primary. No split question.
3. If total is insufficient or sourcing is restricted to the primary and it is short, defer. Do not ask for split permission because it cannot resolve this order.
4. If two drops explicitly allowed, two_drops is the merchant's preferred solution to avoid internal transfer. Use all available primary packs up to the order quantity and the balance from hub 2.
5. Otherwise an on-time internal transfer marked confirmed allows consolidate. Same sourcing, one final buyer delivery. A pending transfer means verify_transfer with dispatch before contacting the customer. The transfer flag models feasibility to meet the agreed delivery deadline, not current authorization.
6. With transfer closed, an explicit one-delivery requirement means defer. Unknown permission means ask_delivery. No draft is applied without operator approval. Only primary, consolidate and two_drops are actionable recommendations.

The flags, authority rules, fixed priorities, lead-time assumptions and policy are synthetic simplifications. New orders outside this policy should support an explicit out-of-scope review. Never infer transfer feasibility from a buyer message.
