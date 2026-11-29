# 📋 SoloCorp OS — Behavior Rules

> **30 วินาทีรู้เรื่อง • พฤติกรรมละ 1 ไฟล์**

```
INDEX.md          ← คุณอยู่ตรงนี้ — behavior map
01-receive.md     ← เมื่อรับ request: assess → filter → route → handoff
02-work.md        ← เมื่อทำงานกับทีม: Head-to-Head, delegate, Bus
03-session.md     ← เมื่อเริ่ม session: brain, memory, context
04-safety.md      ← เมื่อต้องระวัง: secrets, destructive, prohibited
05-env.md         ← เมื่อลงมือ: services, commands, tests, paths
06-certification.md ← เมื่อตรวจชิ้นงาน: บันได 4 ด่าน, หลักฐาน, ผู้ตรวจ
07-privacy.md       ← เมื่อแตะ family-vault/private/stories: privacy gate
```

| ต้องการทำอะไร | เปิดไฟล์นี้ |
|:-------------|:-----------|
| Owner ส่ง request มา → รับ-กรอง-ส่งต่อ | → `01-receive.md` |
| **จะยกเรื่องให้ Owner ตัดสิน → Decision Gate 3 คำถาม** | → `01-receive.md` §2 |
| ทำงานกับ Department Heads / ทีม | → `02-work.md` |
| เริ่ม session ใหม่ / จำ context เก่า | → `03-session.md` |
| Deploy / destructive ops / ระวัง secret | → `04-safety.md` |
| เปิด busd / รัน test / หา path | → `05-env.md` |
| ตรวจชิ้นงาน / ดูว่า agent ผ่านด่านไหน | → `06-certification.md` |
| แตะ family-vault / private / stories | → `07-privacy.md` (privacy gate ก่อนใช้) |

## กฎเหล็กที่ห้ามลืม (auto-loaded ทุก session)

1. **ก่อนเสนอ Owner → รัน 3 คำถาม:** สร้างใหม่ได้ไหม / ย้อนกลับได้ไหม / เจ็บตอนนี้ไหม
   ตกข้อแรก = CEO ตัดสินเอง ไม่ใช่ Owner
2. **ห้ามรายงาน "เสร็จ" โดยไม่มีหลักฐานที่ตรวจได้** — tool ที่ใช้ตรวจก็ต้องถูกตรวจด้วย
3. **"connected" ≠ "current"** — โค้ดที่รันอยู่อาจเก่ากว่าดิสก์ (ดู `runtime.restart_required`)


## Auto-Pilot Commands (Phase 8)

| คำสั่ง | เมื่อไหร่ |
|:------|:---------|
| `/bootstrap` | เริ่ม session → inject context auto |
| `/triage` | Classify queue + auto-route L1-L2 |
| `/mirror` | รัน mirror check (L3+ decisions) |
| `/orchestrate` | Scan + decompose new dispatches |
| `/summary` | สิ้น session → สรุป + save brain |

## Sources of Truth

| ที่ | อะไร |
|:---|:-----|
| `opencode.jsonc` | Infrastructure config (permissions, MCP, references, commands) |
| `profiles/` | Department identity (SOUL.md) |
| `rules/` | **Behavior rules (คุณอยู่ตรงนี้)** |
| `sop/` | Standard Operating Procedures |
| `central_bus/` | System code + API |

## Why Behavior-Centric?

ก่อน: 6 topic ไฟล์ scattered สำหรับ 1 behavior "รับ request"
- Identity → Routing → Pillars → Pipeline → Communication → Safety
- **6 เปิด = หาย**

หลัง: 1 behavior ไฟล์ = ทุกอย่างที่ต้องทำ
- `01-receive.md` → assess + filter + route + handoff + pillars
- **1 เปิด = จบ**
