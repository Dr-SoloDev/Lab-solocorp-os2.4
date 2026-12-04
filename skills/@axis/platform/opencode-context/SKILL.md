---
name: "@axis/platform/opencode-context"
description: Manage long sessions: compaction settings, kept tokens, background summaries, and cache warming costs.
version: 0.1.0
category: platform
platforms: [opencode]
---

# Context — OpenCode platform skill

## 🎯 Purpose
คุมความจำและต้นทุนของ session ยาว — compaction (สรุปอดีต) และ warming (ต่ออายุ cache)

## Compaction
```jsonc
"compaction": {
  "auto": true,
  "keep": { "tokens": 15000 },
  "buffer": "15%"
}
```
- เริ่มเมื่อ conversation ถึง (window − buffer)
- `keep.tokens` = บทสนทนาล่าสุดที่เก็บตรง ๆ (ยิ่งมาก ยิ่งละเอียด แต่ที่ว่างน้อยลง)
- `background: true` เขียนสรุปล่วงหน้า (ถ้าไม่ได้ใช้ก็ยังเสีย token)
- `agents.compaction.model` ใช้โมเดลอื่นสรุปได้
- manual: `opencode api post /api/session/<id>/compact --data '{}'`
- **lossy** — งานที่ต้องละเอียดให้ commit/บันทึกนอก session

## Warming
```jsonc
"warming": false                     // default
"warming": { "interval": "4 minutes", "duration": "30 minutes" }
```
- ยิง request จริงเพื่อรักษา prompt cache
- มีค่าใช้จ่าย/rate limit — เปิดเมื่อ cache คุ้มจริง
- subagent ไม่ถูก warm

## ตรวจ
- `/api/session/<id>` → `tokens`, `cost`
- token ledger ของเรา: `bus/system/token-ledger.jsonl`
