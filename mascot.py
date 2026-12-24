"""น้องออม มาสคอตในวงแหวนหน้ารายการ: สีหน้าตามเงินเดือนคงเหลือ ชุดตามเทศกาล (ไม่แตะ DB)"""
from datetime import date

# เทศกาลที่วันเลื่อนทุกปี: เพิ่มปีใหม่ต่อท้ายได้เลย ปีที่ไม่มีในรายการจะใส่ชุดปกติ
CHINESE_NEW_YEAR = [date(2027, 2, 6), date(2028, 1, 26), date(2029, 2, 13), date(2030, 2, 3), date(2031, 1, 23)]
LOY_KRATHONG = [date(2027, 11, 14), date(2028, 11, 2), date(2029, 11, 21), date(2030, 11, 10)]

INK = 'stroke="#17443c" stroke-linecap="round" fill="none"'


def festival(d):
    """ชุดของวันที่ d หรือ None ถ้าเป็นวันธรรมดา"""
    md = (d.month, d.day)
    if md >= (12, 28) or md <= (1, 3):
        return "newyear"
    if (12, 18) <= md <= (12, 27):
        return "xmas"
    if any(-3 <= (d - x).days <= 2 for x in CHINESE_NEW_YEAR):       # ก่อนวาเลนไทน์ เพราะบางปีชนกัน
        return "cny"
    if (2, 12) <= md <= (2, 14):
        return "valentine"
    if (4, 11) <= md <= (4, 16):
        return "songkran"
    if (10, 29) <= md <= (10, 31):
        return "halloween"
    if any(-3 <= (d - x).days <= 1 for x in LOY_KRATHONG):           # เผื่อวันประกาศจริงคลาดไป 1 วัน
        return "krathong"
    return None


def _flower(x, y, r, petal, core="#ffd45e"):
    dots = ((0, -1), (.95, -.31), (.59, .81), (-.59, .81), (-.95, -.31))
    return "".join(f'<circle cx="{x + a * r:.1f}" cy="{y + b * r:.1f}" r="{r * .72:.1f}" fill="{petal}"/>' for a, b in dots) \
        + f'<circle cx="{x}" cy="{y}" r="{r * .6:.1f}" fill="{core}"/>'


# หมวกเอียงไปทางซ้าย ให้ใบบนหัวยังเห็นครบทุกอารมณ์ ของถืออยู่ช่วงพุง ไม่บังปาก
OUTFIT = {
    "newyear": '<g transform="rotate(-24 22 22)"><path d="M13 23L22 3L31 23z" fill="#7c6cf0"/>'
               '<path d="M18.4 11L25 9.7M15.6 17.2L28.5 14.6" stroke="#ffd45e" stroke-width="2.4"/>'
               '<circle cx="22" cy="3" r="3" fill="#ff8fa8"/></g>'
               '<g><path d="M3 22l3 2M58 13l3-2M5 36l-3 2" stroke="#ff8fa8" stroke-width="2" stroke-linecap="round"/>'
               '<circle cx="55" cy="21" r="1.6" fill="#ffd45e"/><circle cx="7" cy="12" r="1.6" fill="#5aa9f5"/>'
               '<circle cx="60" cy="31" r="1.6" fill="#7c6cf0"/></g>',
    "xmas": '<g transform="rotate(-22 22 22)"><path d="M12 22C13 10 20 5 30 4Q27 12 32 22z" fill="#e0454f"/>'
            '<rect x="10" y="19.5" width="24" height="6" rx="3" fill="#fff"/><circle cx="31" cy="4.5" r="3.4" fill="#fff"/></g>'
            '<path d="M12.5 49Q32 57 51.5 49" stroke="#e0454f" stroke-width="5" fill="none"/>'
            '<path d="M41 52l3 9" stroke="#e0454f" stroke-width="5"/><path d="M42.2 57.5l3.6-1.2" stroke="#fff" stroke-width="1.6"/>',
    "cny": '<g transform="rotate(-20 22 22)"><path d="M12 22Q12 9 22 9T32 22z" fill="#d93a3a"/><rect x="10" y="19.5" width="24" height="4.5" rx="2.2" fill="#f5c04a"/>'
           '<circle cx="22" cy="8.5" r="2.4" fill="#f5c04a"/></g>'
           '<g transform="rotate(8 32 54)"><rect x="25.5" y="47" width="13" height="15" rx="1.8" fill="#d93a3a"/>'
           '<path d="M25.5 49.5L32 54l6.5-4.5" stroke="#a82424" stroke-width="1.2" fill="none"/><circle cx="32" cy="55" r="2.6" fill="#f5c04a"/></g>',
    "valentine": '<path d="M32 62C20 54 22 46.5 27 46.5Q30.5 46.5 32 50Q33.5 46.5 37 46.5C42 46.5 44 54 32 62z" fill="#f0567d"/>'
                 '<path d="M26 50.5q.5-1.5 2-1.5" stroke="#fff" stroke-width="1.4" stroke-linecap="round" fill="none"/>'
                 '<path d="M56 20c-4-3-3.2-5.5-1.6-5.5q1.2 0 1.6 1.2q.4-1.2 1.6-1.2c1.6 0 2.4 2.5-1.6 5.5z" fill="#ff8fa8"/>',
    "songkran": _flower(20, 21, 4, "#ff8fa8")
                + "".join(_flower(x, y, 2.3, c) for x, y, c in ((15, 50, "#fff"), (21, 53.5, "#ffb347"), (28, 55.5, "#fff"),
                                                               (36, 55.5, "#ffb347"), (43, 53.5, "#fff"), (49, 50, "#ffb347")))
                + '<path d="M5 26q3.5 4.5 0 6q-3.5-1.5 0-6zM59 30q3.5 4.5 0 6q-3.5-1.5 0-6zM56 17q2.8 3.6 0 4.8q-2.8-1.2 0-4.8z" fill="#5aa9f5"/>',
    "halloween": '<g transform="rotate(-20 22 22)"><path d="M14 21L23 2L30 21z" fill="#5b4a8a"/><ellipse cx="22" cy="21.5" rx="14" ry="3.4" fill="#5b4a8a"/>'
                 '<path d="M15 18.7h14" stroke="#ff9a3c" stroke-width="2.8"/></g>'
                 '<ellipse cx="28" cy="55" rx="5" ry="6" fill="#f58a2e"/><ellipse cx="36" cy="55" rx="5" ry="6" fill="#f58a2e"/>'
                 '<ellipse cx="32" cy="55" rx="4.5" ry="6.4" fill="#ffa54d"/><path d="M32 49v-2.5" stroke="#4b8b4f" stroke-width="2" stroke-linecap="round"/>',
    "krathong": _flower(20, 21, 3.4, "#fff")
                + '<path d="M32 51v5" stroke="#f2c14e" stroke-width="2.2"/><path d="M32 46.5q2.4 3 0 4.6q-2.4-1.6 0-4.6z" fill="#ff8c2e"/>'
                  '<path d="M19 53l5 5l2.5-7l5.5 6l5.5-6l2.5 7l5-5l-3 8H22z" fill="#f78fb3"/>'
                  '<path d="M17 57.5h30Q44 64 32 64T17 57.5z" fill="#3f9d5d"/>',
}


def mascot_html(left, base, today=None):
    """ยิ้ม (เหลือ 20% ขึ้นไป) · กังวล (น้อยกว่า 20%) · ร้องไห้ (ใช้เกิน) + ชุดเทศกาลของวันที่ today"""
    left = round(float(left), 2)
    dots = '<circle cx="24" cy="37" r="2.6" fill="#17443c"/><circle cx="40" cy="37" r="2.6" fill="#17443c"/>'
    if left < 0:
        tilt, mouth = 62, "M28.5 45q3.5-3.5 7 0"
        face = (f'<path d="M20.5 36q3.5 3.5 7 0M36.5 36q3.5 3.5 7 0" stroke-width="2.2" {INK}/>'
                '<path d="M23 41q3 5 0 6.5q-3-1.5 0-6.5zM41 41q3 5 0 6.5q-3-1.5 0-6.5z" fill="#6bb8f2"/>')
    elif base > 0 and left / base < 0.2:
        tilt, mouth = 14, "M29 43.5h6"
        face = (dots + f'<path d="M20 31l6-1.5M44 31l-6-1.5" stroke-width="1.8" {INK}/>'
                '<path d="M49 24q4 5 0 7q-4-2 0-7z" fill="#6bb8f2"/>')
    else:
        tilt, mouth, face = 0, "M28 41.5q4 4.5 8 0", dots
    outfit = OUTFIT.get(festival(today), "") if today else ""
    return ('<div class="om"><svg width="50" height="50" viewBox="0 0 64 64" aria-hidden="true">'
            f'<g transform="rotate({tilt} 32 17)"><path d="M32 19V11" stroke="#3f9d5d" stroke-width="2.6"/>'
            '<path d="M32 12Q22 12 20 3Q31 2 32 12z" fill="#5cbf74"/><path d="M32 12Q33 4 43 5Q42 13 32 12z" fill="#84d68f"/></g>'
            '<ellipse cx="25" cy="59" rx="5" ry="3" fill="#4fae96"/><ellipse cx="39" cy="59" rx="5" ry="3" fill="#4fae96"/>'
            '<path d="M32 17C45 17 54 29 54 41C54 53 45 59 32 59S10 53 10 41C10 29 19 17 32 17z" fill="#8fdcc6"/>'
            '<ellipse cx="32" cy="50" rx="11" ry="7" fill="#d9f5ec"/>'
            '<circle cx="18" cy="42" r="3" fill="#ff9e8f" opacity=".75"/><circle cx="46" cy="42" r="3" fill="#ff9e8f" opacity=".75"/>'
            f'{outfit}{face}<path d="{mouth}" stroke-width="2.2" {INK}/></svg></div>')
