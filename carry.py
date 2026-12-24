from collections import Counter


def prev_period(p):
    """'2026-01' -> '2025-12'"""
    y, m = map(int, p.split("-"))
    return f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"


def plan_carry(src_rows, existing_keys):
    """รายการจากงวดก่อนที่ต้องยกมา: ผ่อน/เก็บต่อเนื่อง (งวดที่ +1 ข้ามถ้าครบแล้ว) และรายการประจำ
    ข้ามรายการที่งวดนี้มีอยู่แล้ว (เทียบ item+type+name) จึงกดซ้ำได้โดยไม่ซ้ำซ้อน"""
    remaining = Counter(existing_keys)
    out = []
    for r in src_rows:
        no, tot = r.get("inst_no"), r.get("inst_total")
        new_no = no + 1 if no is not None else None
        if new_no is not None and tot is not None and new_no > tot:
            continue                      # ผ่อนครบแล้ว
        key = (r["item"], r["type"], r["name"])
        if remaining[key] > 0:
            remaining[key] -= 1           # มีอยู่แล้วในงวดนี้
            continue
        out.append(dict(date=r["date"], item=r["item"], type=r["type"], name=r["name"],
                        amount=r["amount"], description=r["description"],
                        inst_no=new_no, inst_total=tot, recurring=r["recurring"]))
    return out


def period_for(d, bill_day, fallback):
    """งวดที่รายการนี้ควรอยู่ตามวันตัดบัตร: ใช้ก่อน/ในวันตัด -> เดือนนี้, หลังวันตัด -> เดือนถัดไป"""
    if not bill_day:
        return fallback
    y, m = d.year, d.month
    if d.day > bill_day:
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return f"{y}-{m:02d}"


def split_amounts(amount, n):
    """แบ่งยอดเท่า ๆ กัน n คน ให้ผลรวมตรงยอดเดิมพอดี (เศษสตางค์ไปที่คนสุดท้าย)"""
    base = round(amount / n, 2)
    return [base] * (n - 1) + [round(amount - base * (n - 1), 2)]


def spend_total(rows):
    """ยอดใช้จ่ายจริง โดยนับบิลแบ่งจ่ายครั้งเดียว
    บิลแบ่ง = แถวยอดบัตร (ไม่มีชื่อคน) แล้วตามด้วยแถวแบ่งรายคน (ไม่มีบัตร) ที่บันทึกต่อกัน
    นับแถวยอดบัตร ข้ามแถวแบ่งที่ตามมา ตราบที่ผลรวมไม่เกินยอดบัตร"""
    blank = lambda v: (v or "").strip() in ("", "-")
    total, room, prev, heads = 0.0, 0.0, None, set()
    for r in sorted(rows, key=lambda x: x["id"]):
        amt = float(r["amount"])
        card, person = not blank(r["type"]), not blank(r["name"])
        key = (r["item"], str(r["date"]))
        near = prev is not None and (r["id"] == prev + 1 or key in heads)
        if card and not person:                          # แถวยอดบัตร
            if not (near and heads and not taken):
                room, heads = 0.0, set()
            room, taken = room + amt, False
            heads.add(key)
            total += amt
            prev = r["id"]
        elif person and not card and near and amt <= room + 1:   # แถวแบ่งของบิลก่อนหน้า (เผื่อปัดเศษ 1 บาท)
            room, taken, prev = room - amt, True, r["id"]
        else:
            total += amt
            room, prev, heads = 0.0, None, set()
    return round(total, 2)


def pair_bills(rows):
    """จับคู่แถวแบ่งรายคนกับแถวยอดบัตรของบิลเดียวกัน ใช้รวมเป็นแถวเดียวตอนแสดงผล -> {id แถวแบ่ง: id แถวยอดบัตร}
    เงื่อนไขต้องตรงกับ spend_total(): แถวที่จับคู่ได้คือแถวที่ spend_total() ไม่นับ"""
    blank = lambda v: (v or "").strip() in ("", "-")
    pairs, room, prev, heads, taken = {}, 0.0, None, [], False      # heads = [(key, id)]
    for r in sorted(rows, key=lambda x: x["id"]):
        amt = float(r["amount"])
        card, person = not blank(r["type"]), not blank(r["name"])
        key = (r["item"], str(r["date"]))
        near = prev is not None and (r["id"] == prev + 1 or key in [k for k, _ in heads])
        if card and not person:
            if not (near and heads and not taken):
                room, heads = 0.0, []
            room, taken, prev = room + amt, False, r["id"]
            heads.append((key, r["id"]))
        elif person and not card and near and amt <= room + 1:
            same = [i for k, i in heads if k == key]
            pairs[r["id"]] = (same or [heads[-1][1]])[-1]
            room, taken, prev = room - amt, True, r["id"]
        else:
            room, prev, heads = 0.0, None, []
    return pairs
