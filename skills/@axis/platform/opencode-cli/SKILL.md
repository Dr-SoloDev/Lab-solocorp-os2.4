---
name: "@axis/platform/opencode-cli"
description: Drive OpenCode headlessly: run, session, models, service, api, stats, ACP, and CI recipes.
version: 0.1.0
category: platform
platforms: [opencode]
---

# Cli — OpenCode platform skill

## 🎯 Purpose
ใช้ OpenCode จาก terminal/CI โดยไม่ต้องเปิด UI

## คำสั่งหลัก
```bash
opencode run --agent plan --model <provider/model> "prompt"   # one-shot
opencode run -c "ต่อจาก session ล่าสุด"
opencode models                       # รายชื่อโมเดลจริง
opencode session list                 # ดู session
opencode service status|restart        # background service
opencode api get /api/config           # เรียก API พร้อม auth
opencode stats                         # usage
opencode acp                           # Agent Client Protocol server
```

## ใน CI/automation
- ใช้ `--agent plan` หรือ agent ที่ไม่มี shell/write เพื่อกัน permission prompt ค้าง
- non-interactive: `ask` จะถูก **auto-reject** (fail-closed) — ต้องออกแบบคำสั่งให้ไม่ต้องถาม
- ตรวจ exit code เสมอ; อย่าอ่านแค่ข้อความ

## Version note (2026-11-30)
บ้านนี้มีหลาย binary: Desktop bundle 2.4.3 · PATH `~/.opencode/bin/opencode` 2.2.2 · nvm 1.19.5
→ ตั้ง `OPENCODE_BIN` หรือ symlink ให้ชี้ตัวเดียว ก่อนเชื่อผลทดสอบ

## ตัวอย่าง PR gate
```bash
opencode run --agent plan "review the diff and list risks only" > review.txt
```
