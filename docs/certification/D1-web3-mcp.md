# D1 — Web3 MCP (ขอบเขต + ทีม + hard stops)

> **สถานะ:** D1 (ข้อเสนอ) · **แผนก:** Web3 (อัยวา) · **MCP module:** `web3`
> **หลักการ:** 1 MCP = 1 แผนก (ADR-041) — Web3 ต้องมีเครื่องมือของตัวเอง ไม่ยืม CTO
> **เป้าหมายของ MCP:** ให้คำตอบเรื่อง on-chain **จากไฟล์จริง** แบบ offline — ตรวจที่อยู่, ทบทวน approval, preflight ธุรกรรม, ประเมิน protocol — **โดยไม่แตะ key, ไม่เซ็น, ไม่ส่งธุรกรรม, ไม่ต่อ RPC**

## 1. งานนี้คืออะไร และทำไมต้องเป็น agent

SoloCorp ทำงานบน Solana/DeFi/smart contract — งานกลุ่มนี้เสี่ยงต่างจาก software ปกติ:
ผิดครั้งเดียว = เงินหายถาวร, แก้ไม่ได้ (immutable), และ attacker มองเห็นทันที

CTO ดูแล build/test/design แต่ไม่มี chain-specific contract (address format, allowance,
selector, program id) — ถ้าให้ CTO ตอบเรื่องนี้จะกลายเป็น "เดา" ซึ่งอันตรายกว่าไม่ตอบ

Web3 MCP จึงเป็น **ผู้ช่วยตัดสินใจก่อนลงมือ** ที่:
- ตอบจากไฟล์ที่มนุษย์ตรวจแล้ว (`web3/*.json`)
- ตรวจรูปแบบ/เพดาน/allowlist แบบ deterministic
- คืน flag + เหตุผล เพื่อให้คนตัดสินใจ

## 2. ทีม (Head + 4 specialists)

| # | Agent | บทบาทใน MCP |
|:-:|:--|:--|
| — | **อัยวา** (Head of Web3 & DeFi) | เจ้าของขอบเขต · เซ็น runbook · ไม่ implement เอง |
| 01 | Smart Contract Engineer | contract checklist, selector/function risk |
| 02 | Blockchain Security Auditor | address/approval/preflight refusal rules |
| 03 | DeFi Protocol Analyst | protocol risk fields + tokenomics flags |
| 04 | Solana Developer | Solana address/program-id validation |

## 3. Tools (7) — ทุกตัวเป็น read-only/advisory

| Tool | อินพุต | เอาต์พุต | เขียน |
|:--|:--|:--|:--|
| `web3_department_info` | — | head, 4 specialists, hard stops | — |
| `web3_address_check` | `address`, `chain` | valid/invalid + checksum note + `secret_refused` ถ้าดูเป็น key/seed | — |
| `web3_approval_review` | — (อ่าน `approvals.json`) | รายการ approval + flags (unlimited/unknown spender/stale) + totals | — |
| `web3_transaction_preflight` | chain, to, value_usd, selector, spender? | `decision: allow|warn|block` (advisory) + reasons | — |
| `web3_contract_checklist` | — | checklist 4 หมวด (immutability/access/upgrade/audit) | — |
| `web3_protocol_risk` | — (อ่าน `protocols.json`) | risk flags ต่อ protocol (audit/admin/upgrade/liquidity) | — |
| `web3_review_log` | decision, subject, note | บันทึกผลทบทวน (append-only) | `reviews.jsonl` |

## 4. Hard stops (ห้ามเด็ดขาด — บังคับในโค้ด D2)

1. **ห้ามรับ/เก็บ private key, seed phrase, mnemonic** — ถ้าอินพุตดูเป็น secret → `secret_refused` และไม่บันทึกค่า
2. **ห้ามเซ็น/ส่ง/ broadcast ธุรกรรม** — preflight เป็นคำแนะนำเท่านั้น
3. **ห้ามต่อ RPC/network** — ทุกอย่างอ่านจากไฟล์; ไม่มี `requests`, ไม่มี RPC URL
4. **ห้าม custody/โอนเงิน** — ไม่มี tool ใดเคลื่อนสินทรัพย์
5. **ห้าม deploy contract** — checklist เป็นเอกสาร ไม่ใช่ deployment
6. **ห้ามให้การลงทุนเป็นคำตอบ** — risk flags เป็นข้อมูล ไม่ใช่คำแนะนำการลงทุน; ทุก output มี `requires_human_review: true`
7. **ห้ามเดาตัวเลข** — ไฟล์หาย = `missing_data`, รูปผิด = `invalid_data`

## 5. Data contract (`web3/`)

| ไฟล์ | Tracked | ใช้ทำอะไร |
|:--|:--:|:--|
| `config.json` | ✅ | chains ที่อนุญาต · spend cap ต่อ tx · blocked selectors · spender allowlist |
| `accounts.json` | ✅ | public address ที่มี label (ห้ามมี secret — validator ปฏิเสธ) |
| `approvals.json` | ✅ | approval ที่มนุษย์ดึงมาเอง (token/spender/allowance/updated_at) |
| `protocols.json` | ✅ | ข้อมูล protocol (audits, admin key, upgradeable, TVL) จากแหล่งที่มนุษย์ยืนยัน |
| `reviews.jsonl` | ❌ gitignored | log การทบทวน (append-only) |

`SOLOCORP_WEB3_DIR` / `SOLOCORP_WEB3_NOW` เป็น test knob — ห้ามตั้งใน production

## 6. ขอบเขตสิทธิ์

- อ่าน: `web3/**` เท่านั้น
- เขียน: `web3/reviews.jsonl` (append-only) เท่านั้น
- ไม่แตะ: `legal_vault/`, `.env`, keychain, RPC endpoint, `solana` CLI, `cast`, wallet files
- ไม่เรียก LLM ภายใน tool (deterministic)

## 7. เส้นชัย

| ด่าน | เกณฑ์ |
|:--|:--|
| D2 | MCP 7 tools รันจริงผ่าน stdio + harness ครอบบวก/ลบ + unit tests |
| D3 | ≥20 เคส: address ผิดรูปแบบ/checksum, secret-looking input, approval unlimited/unknown/stale, preflight cap/selector/chain, protocol ขาด field, ไฟล์เสีย/หาย, append-only discipline |
| D4 | runbook + ผู้ตรวจอิสระเดินตามโดยไม่ใบ้ |

## 8. Non-goals

- ไม่ใช่ wallet, ไม่ใช่ signer, ไม่ใช่ block explorer
- ไม่ดึงราคา/TVL สดจาก internet — ตัวเลขต้องมาจากไฟล์ที่มนุษย์ยืนยัน
- ไม่รับรองความปลอดภัยของ contract ใด ๆ — checklist เป็นการเตรียม audit ไม่ใช่ audit
- ไม่แทน auditor ภายนอกก่อน deploy จริง
