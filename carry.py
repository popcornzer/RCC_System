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
    """ยอดใช้จ่ายจริง โดยนับบิลแบ่งจ่ายครั้งเดียว: นับทุกแถว ยกเว้นแถวแบ่งรายคนที่จับคู่กับแถวยอดบัตรได้"""
    rows = list(rows)
    pairs = pair_bills(rows)
    return round(sum(float(r["amount"]) for r in rows if r["id"] not in pairs), 2)


def _fits(rows, i, room):
    """แถวรายคนที่ id ต่อกันตั้งแต่ rows[i] รวมกันได้เท่ายอดบัตรที่เหลือพอดีไหม (เผื่อปัดเศษ 1 บาท)"""
    blank = lambda v: (v or "").strip() in ("", "-")
    total = 0.0
    for j in range(i, len(rows)):
        r = rows[j]
        if not blank(r["type"]) or blank(r["name"]) or (j > i and r["id"] != rows[j - 1]["id"] + 1):
            return False
        total += float(r["amount"])
        if abs(total - room) <= 1:
            return True
        if total > room:
            return False
    return False


def pair_bills(rows):
    """จับคู่แถวแบ่งรายคนกับแถวยอดบัตรของบิลเดียวกัน ใช้รวมเป็นแถวเดียวตอนแสดงผล -> {id แถวแบ่ง: id แถวยอดบัตร}
    แถวแบ่งต้องมีชื่อรายการและวันที่ตรงกับแถวยอดบัตร หรือถ้าไม่ตรง (พิมพ์ต่างกัน) ต้องบันทึกต่อกันและรวมได้เท่ายอดบัตรพอดี
    ไม่อย่างนั้นรายการคนละอันที่บันทึกต่อกันจะถูกรวมเป็นบิลเดียว · บอทมีสำเนาฟังก์ชันนี้ แก้ต้องแก้ทั้งสองที่"""
    blank = lambda v: (v or "").strip() in ("", "-")
    pairs, room, prev, heads, taken = {}, 0.0, None, [], False      # heads = [(key, id)]
    rows = sorted(rows, key=lambda x: x["id"])
    for i, r in enumerate(rows):
        amt = float(r["amount"])
        card, person = not blank(r["type"]), not blank(r["name"])
        key = (r["item"], str(r["date"]))
        known, follows = key in [k for k, _ in heads], prev is not None and r["id"] == prev + 1
        near = known or follows
        if card and not person:
            if not (near and heads and not taken):
                room, heads = 0.0, []
            room, taken, prev = room + amt, False, r["id"]
            heads.append((key, r["id"]))
        elif person and not card and amt <= room + 1 and (known or (follows and _fits(rows, i, room))):
            same = [hid for k, hid in heads if k == key]
            pairs[r["id"]] = (same or [heads[-1][1]])[-1]
            room, taken, prev = room - amt, True, r["id"]
        else:
            room, prev, heads = 0.0, None, []
    return pairs
