---
name: "@axis/platform/opencode-references"
description: Give agents named access to external directories or Git repositories via OpenCode references.
version: 0.1.0
category: platform
platforms: [opencode]
---

# References — OpenCode platform skill

## 🎯 Purpose
ให้ agent อ่าน docs/repo ภายนอกแบบมีชื่อ โดยไม่ copy เข้า project

## Config
```jsonc
"references": {
  "docs": { "path": "../product-docs", "description": "product behavior" },
  "sdk":  { "repository": "example/sdk", "branch": "main" }
}
```
- local: `path` (relative ต่อ config file / absolute / `~/`)
- git: `repository` + `branch?`
- `hidden: true` = ซ่อนจาก picker (ยังใช้ได้)
- `description` = สิ่งที่ทำให้ agent รู้ว่าเมื่อไหร่ควรใช้

## พฤติกรรม
- alias attach แล้วได้ listing ระดับ root (ไม่ recursive)
- git checkout เก็บที่ `~/.local/share/opencode/repos/<host>/<path>` และ refresh background (≥24 ชม.)
- **ไม่ให้สิทธิ์เพิ่ม** — การอ่านนอก project ยังต้องผ่าน `external_directory` + `read`
- ห้ามแก้ไฟล์ใน cached checkout (refresh จะ reset)

## ใช้เมื่อ
- อ่าน spec ของ library/org โดยไม่ vendor
- เทียบ behavior กับ repo อีกตัว
- แชร์ docs ข้ามโปรเจกต์
