# PARKED — SOL Treasury Experiment (Owner idea, 2026-11-30)

> **Status:** **PARKED** — ไอเดียของ Owner ถูกบันทึกไว้ แต่ **ยังไม่อนุมัติ ยังไม่เริ่ม**
> **จะหยิบมาทำเมื่อ:** CFO ผ่าน D4 (runbook) และระบบนิ่งตามที่ Owner กำหนด
> **เจ้าของไอเดีย:** Owner (Dr.solodev) · **ผู้บันทึก:** CEO

## ไอเดีย

สร้าง wallet บน Solana ถือ **SOL เป็นงบกลางขององค์กร** ให้ CFO/COO บริหารจากกระเป๋าเดียวกัน
ทดลองด้วยเงินที่ **พร้อมสละ ~3,000 บาทไทย** — ถ้าถูกแฮ็ก/ถูกยึด/รั่วไหล ถือว่าเป็นค่าทดลอง

## ทำไมยังไม่ทำตอนนี้

| เหตุผล | สถานะ |
|:--|:--|
| CFO ยังไม่ผ่าน D4 — data contract/runbook ยังไม่นิ่ง | กำลังทำ D2 |
| ยังไม่มี ADR เรื่อง **key custody** (ใครถือ private key, เก็บที่ไหน, rotate อย่างไร) | ยังไม่มี |
| ยังไม่มี threat model จาก CyberSec + legal/tax review | ยังไม่มี |
| Owner ระบุเอง: "ไว้ระบบนิ่งกว่านี้หน่อย ฉันทดลองแน่ ๆ" | รอ |

## ข้อกำหนดแข็ง (ถ้าเริ่มทำ)

1. **Devnet ก่อน** — mainnet เฉพาะหลังมี ADR + threat model + incident plan
2. **เพดาน 3,000 THB** มูลค่าเทียบเท่า · ถือว่าสูญได้ทั้งหมด · ห้ามเติมเพิ่มระหว่างทดลอง
3. **Private key ห้ามอยู่ใน repo / แชท / agent memory / ไฟล์ที่ commit** — ใช้ hardware wallet หรือ OS keystore แยก และสำรองแบบ offline
4. **คนอนุมัติทุกธุรกรรม** — v0 ไม่มี autonomous spending; agent เตรียม transaction ให้คนเซ็น
5. **wallet แยกจากเงินจริง** — ไม่ผูกกับรายได้/บัญชีธนาคาร/บัตร
6. **เริ่มจาก transfer เท่านั้น** — ยังไม่แตะ DeFi/สัญญา/ lending
7. **มี incident plan** — ถ้าคีย์รั่ว: ย้ายเงินที่เหลือทันที + revoke + บันทึกบทเรียน

## สิ่งที่อยากเรียนรู้ (ถ้าทำ)

- on-chain budget accounting เทียบกับ `finance/` แบบไฟล์: reconciliation ตรงไหม
- ค่าธรรมเนียม/เวลา confirm มีผลต่อ daily ops แค่ไหน
- การเปิดเผยยอดบน chain ช่วยความโปร่งใส แต่กระทบ privacy ขององค์กรหรือไม่

## สิ่งที่ **ไม่** อนุมัติโดยเอกสารนี้

- ไม่มีการสร้าง wallet
- ไม่มีการซื้อ SOL
- ไม่มีการเก็บ private key
- ไม่มีการเชื่อม payment/chain ใด ๆ เข้ากับ MCP ปัจจุบัน

> เมื่อ Owner สั่งเริ่มจริง: เขียน ADR-042 (custody) + threat model + ทดลอง devnet ก่อนเสมอ
