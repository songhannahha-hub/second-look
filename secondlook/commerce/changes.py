from .models import Change, Line, Order


class Blocked(ValueError):
    pass


def require(ok, reason):
    if not ok:
        raise Blocked(reason)


def apply(order: Order, change: Change) -> Order:
    """Reduce a whole message or reject it without mutating the base."""
    rows = {x.id: x.model_copy() for x in order.lines}
    require(len(rows) == len(order.lines), "Duplicate lines")
    for op in change.operations:
        k, q, ids = op.kind, op.quantity, op.ids
        require(
            (op.factor is not None) == (k == "per_group"),
            "Specify a factor only for per_group",
        )
        if k in ("scale", "each_add", "each_subtract", "per_group"):
            require(
                q and ids and len(set(ids)) == len(ids) and all(i in rows for i in ids),
                "Clarify quantity and targets",
            )
            require(
                not op.target and not op.attributes.model_dump(exclude_none=True),
                "Separate quantity and attribute changes",
            )
            require(len({rows[i].unit for i in ids}) == 1, "Inconsistent units")
            for i in ids:
                old = rows[i].quantity
                value = {
                    "scale": old * q,
                    "each_add": old + q,
                    "each_subtract": old - q,
                    "per_group": q * (op.factor or 1),
                }[k]
                require(0 < value <= 100000, "Clarify derived quantity")
                rows[i].quantity = value
            continue
        attrs = op.attributes.model_dump(exclude_none=True)
        if k == "copy":
            # "The same again in white". Quantities come from the lines, never from a guess.
            require(
                ids and len(set(ids)) == len(ids) and all(i in rows for i in ids),
                "Clarify which lines to repeat",
            )
            require(q is None and not op.target, "A repeated line keeps its quantity")
            require(attrs and "unit" not in attrs, "Say what is different")
            for i in ids:
                new = rows[i].model_copy(update={**attrs, "id": f"{i}+{len(rows)}"})
                same = (new.product, new.color, new.size)
                require(
                    new.id not in rows
                    and all((x.product, x.color, x.size) != same for x in rows.values()),
                    "That item is already in the order. Clarify the quantity",
                )
                rows[new.id] = new
            continue
        require(
            len(ids) == len(set(ids)) and (len(ids) == 1 or k == "attributes" and ids),
            "Clarify target lines",
        )
        require((q is None) == (k in ("attributes", "remove")), "Clarify quantity")
        require(
            (op.target is not None) == (k == "move"),
            "Specify destination only for a transfer",
        )
        if k == "add":
            require(ids[0] not in rows, "Line already exists")
            rows[ids[0]] = Line(id=ids[0], quantity=q, **attrs)
            continue
        require(all(i in rows for i in ids), "Clarify missing line")
        if k == "attributes":
            require(attrs, "Specify changed attributes")
            for i in ids:
                require(
                    attrs.get("unit", rows[i].unit) == rows[i].unit
                    or rows[i].unit is None,
                    "Unit conversion requires clarification",
                )
                rows[i] = rows[i].model_copy(update=attrs)
            continue
        i = ids[0]
        row = rows[i]
        require(not attrs or k == "move", "Unexpected attributes")
        if k == "remove":
            del rows[i]
            continue
        if k == "move":
            dest = op.target
            require(
                dest != i and q <= row.quantity,
                "Clarify transfer amount or destination",
            )
            if dest in rows:
                other = rows[dest]
                require(
                    not attrs
                    and other.unit == row.unit
                    and other.product == row.product,
                    "Incompatible transfer",
                )
                other.quantity += q
            else:
                require(
                    attrs and not ({"unit", "product"} & attrs.keys()),
                    "Specify variant only",
                )
                rows[dest] = row.model_copy(update={**attrs, "id": dest, "quantity": q})
            row.quantity -= q
            if not row.quantity:
                del rows[i]
        else:
            row.quantity = {
                "set": q,
                "increase": row.quantity + q,
                "decrease": row.quantity - q,
            }[k]
        require(
            all(0 < x.quantity <= 100000 for x in rows.values()),
            "Clarify quantity or explicitly remove the line",
        )
    if change.total is not None:
        require(
            len({x.unit for x in rows.values()}) <= 1
            and sum(x.quantity for x in rows.values()) == change.total,
            "Reconcile stated total and line quantities",
        )
    return Order(lines=list(rows.values()), area=order.area)
