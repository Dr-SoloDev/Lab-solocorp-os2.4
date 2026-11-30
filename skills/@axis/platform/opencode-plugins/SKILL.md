---
name: "@axis/platform/opencode-plugins"
description: Install and control OpenCode plugins, including local plugin directories, hooks, and desktop GUI panels.
version: 0.1.0
category: platform
platforms: [opencode]
---

# Plugins — OpenCode platform skill

## 🎯 Purpose
ต่อยอด OpenCode ด้วย plugin (tools/hooks/integrations/GUI/TUI) โดยไม่ fork

## ติดตั้ง
```jsonc
"plugins": [
  "opencode-acme-plugin@1.2.0",
  "./plugins/local",
  { "package": "@acme/plugin", "options": { "strict": true } }
]
```
- discovery อัตโนมัติ: `.opencode/plugins/*.ts|js` และโฟลเดอร์ package
- global: `~/.config/opencode/plugins/`
- CLI: `opencode plugin add|list|check|update|remove`
- ปิดบางตัว: `"-acme.reviewer"` หรือ `"-opencode.provider.*"`

## hook ที่มีประโยชน์
- ดักก่อน/หลัง tool call (เช่น audit, redact, format)
- เพิ่ม tool ใหม่ให้ agent เรียก
- Desktop: plugin ที่ export `./gui-experimental` เพิ่ม panel/commands
- TUI plugin แยกใน `cli.json` → `plugins`

## ข้อควรระวัง
1. plugin คือโค้ดที่รันด้วยสิทธิ์ user — ตรวจ source ก่อนติดตั้ง
2. `opencode.config.policy` และ `opencode.provider.opencode` ปิดไม่ได้ (กันองค์กรถูก bypass)
3. plugin ที่ pin version จะไม่อัปเดตเอง; range/branch อัปเดตทุก 24 ชม.
4. หลังเพิ่ม local plugin ที่ unwatched อาจต้อง `opencode service restart`

## ตรวจ
```bash
opencode plugin list --builtin
opencode plugin check
```
