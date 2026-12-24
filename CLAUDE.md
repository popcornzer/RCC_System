# RCC Tracker (เว็บแอป)

แอปจดรายจ่ายบัตรเครดิตส่วนตัว ใช้คนเดียว (เจ้าของคือ Pop) เป็น Streamlit รันบน Streamlit Community Cloud
**push ขึ้น `main` = ขึ้นเว็บจริงทันที** ให้ทำงานบน branch แล้วให้เจ้าของตรวจก่อนรวม
คุยกับเจ้าของเป็นภาษาไทย ข้อความในแอปเป็นภาษาไทย

## ระบบทั้งหมด
- เว็บ: repo นี้ → Streamlit Cloud
- บอท Telegram + ตัวเลขให้วิดเจ็ต iPhone: repo `popcornzer/rcc-bot` → Vercel
- ฐานข้อมูล: Neon Postgres ตัวเดียว **เว็บกับบอทใช้ร่วมกัน** แก้ตารางหรือความหมายของคอลัมน์ต้องเช็กบอทด้วย

## ไฟล์
- `app.py` หน้าตา (CSS อยู่ในตัวแปร `CSS`), ต่อฐานข้อมูล, 5 แท็บ: รายการ / ภาพรวม / ส่งออก / แผนปี / ตั้งค่า
- `carry.py` ตรรกะล้วน ไม่แตะ DB: `prev_period`, `plan_carry`, `period_for`, `split_amounts`, `spend_total`
- `export.py` สร้าง Excel/PDF (PDF ใช้ฟอนต์ Sarabun จาก `fonts/` ถ้าไม่มีจะดาวน์โหลดเอง)

## ตาราง
- `expenses`: id, period, date (ว่างได้), item, type (= ชื่อบัตร), name (= ผู้จ่าย), amount, description, inst_no, inst_total, recurring
- `expense_types`: name, bill_day · `period_salary`: period, salary
- `settings`: key/value เช่น `current_period`, `last_add`, `plan_seed_2026`, `tg_last_<chat>` (ของบอท)
- `yearly_plan`: year, kind (income/expense), grp, item, amount, note
- `trash`: src, data (JSONB ทั้งแถว), deleted_at · `tg_updates`: ของบอท ใช้กันข้อความซ้ำ

`init_db()` สร้างเฉพาะ `settings`, `period_salary`, `yearly_plan`, `trash` และคอลัมน์ `bill_day`
ส่วน `expenses` กับ `expense_types` ต้องมีอยู่ก่อนแล้ว

## กติกาที่ห้ามทำพัง
1. **งวด (`period`, "YYYY-MM") คือรอบบิล ไม่ใช่เดือนของวันที่จ่าย** วันที่ > `bill_day` → งวดเดือนถัดไป
   บัตรที่ไม่มีวันตัดใช้งวดที่เปิดอยู่
2. **บิลแบ่งจ่ายมีหลายแถว:** แถวยอดบัตร (มี type ไม่มี name) ตามด้วยแถวรายคน (มี name ไม่มี type) บันทึก id ต่อกัน
   ห้ามใช้ `SUM(amount)` ทั้งงวดเป็นยอดใช้จ่าย เพราะจะนับซ้ำ ให้ใช้ `spend_total()`
3. ยอดตามบัตร = แถวที่มี type · ยอดรายคน = แถวที่มี name · ค่าว่างเป็นได้ทั้ง `''` และ `'-'`
4. **เงินเดือนคงเหลือ = ฐานเงินเดือนของงวด − ผลรวมแถว name='Pop'** งวดที่ยังไม่ล็อกใช้ฐานของงวดก่อนหน้าล่าสุด
   บอทและวิดเจ็ตใช้สูตรเดียวกัน แก้แล้วต้องแก้ให้ตรงกัน
5. ฐานเงินเดือนล็อกแยกรายงวด แก้งวดหนึ่งต้องไม่เปลี่ยนงวดอื่นที่ล็อกแล้ว
6. ยกรายการข้ามงวด: ผ่อน +1 งวด, ผ่อนครบไม่ยก, กดซ้ำต้องไม่เกิดรายการซ้ำ
7. ลบผ่าน `move_to_trash()` เท่านั้น ห้าม `DELETE` ตรง
8. วันนี้ใช้ `today_th()` ห้ามใช้ `date.today()` เพราะเซิร์ฟเวอร์เป็น UTC
9. `NAMES` ซ้ำกันอยู่ในเว็บและบอท แก้ต้องแก้ทั้งสองที่

## เขียนโค้ด
- ทุก query ผ่าน `run()`: อ่านใช้ `fetch=True` (แคช 20 วินาที) เขียนแล้วแคชล้างเอง ใส่ค่าผ่าน `%s` เสมอ
- `tx_list()`, `fab()`, `plan_sim()` เป็น `@st.fragment` เพื่อไม่ให้วาดใหม่ทั้งหน้า
- ข้อมูลที่ใส่ใน HTML ต้องผ่าน `h()` (html.escape)

## หน้าตา
- ฟอนต์ Inter + Noto Sans Thai · พื้น `#f5f7fb` · การ์ดขาวขอบ `#e8ecf4` มุม 16–22px · สีหลัก `#2563eb` · ตัวหนังสือ `#0f172a`
- จัดสไตล์ผ่าน `st.container(key="x")` → class `.st-key-x` แถวรายการคือ `st-key-row_<id>`, แผนปี `st-key-row_p<id>`
- จุดตัดจอคอม 1000px: คอมเป็นสองคอลัมน์และรายการเป็นตาราง มือถือเป็นการ์ดคอลัมน์เดียว
- เจ้าของใช้มือถือเป็นหลัก ตรวจทั้ง 390px และ 1440px ทุกครั้ง
- สิ่งที่เจ้าของขอไว้: เลื่อนดูรายการได้ยาวไม่แบ่งหน้า, ปุ่มเพิ่มรายการลอยกดง่าย, จำนวนเงินมีลูกน้ำ
- อย่าลบ `margin-bottom:0` ของ `stMarkdownContainer` ในแถวรายการ (Streamlit ใส่ margin ติดลบ ทำให้ข้อความเบี้ยว)
- งานหน้าตาใหญ่ๆ ให้ส่งภาพตัวอย่างให้เจ้าของดูก่อนลงมือ

## รันและทดสอบ
```
pip install -r requirements.txt
DATABASE_URL=postgresql://... streamlit run app.py
```
ทดสอบกับ Postgres ในเครื่องหรือ Neon branch **ห้ามทดสอบกับฐานข้อมูลจริง**

## ความลับ
- `DATABASE_URL` และ `APP_PASSWORD` อยู่ใน Secrets ของ Streamlit Cloud ห้ามใส่ในโค้ด commit หรือแชต
- ถ้าไม่ได้ตั้ง `APP_PASSWORD` แอปจะไม่ถามรหัสผ่าน
- ห้ามใส่เลขบัตร (รวมเลขท้าย) เงินเดือน หรือข้อมูลรายจ่ายจริงใน repo
