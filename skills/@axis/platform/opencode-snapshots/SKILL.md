---
name: "@axis/platform/opencode-snapshots"
description: Undo/redo conversation and file changes with OpenCode snapshots, including scope and safety limits.
version: 0.1.0
category: platform
platforms: [opencode]
---

# Snapshots — OpenCode platform skill

## 🎯 Purpose
ใช้ `/undo` + `/redo` เพื่อย้อนทั้งบทสนทนาและไฟล์ที่ agent แก้ — ตาข่ายกันพลาดก่อน commit

## วิธีใช้
```
/undo          # stage การย้อน (คืน prompt กลับมาแก้ได้)
/redo          # ยกเลิก staged rollback
```
หรือเลือกข้อความเก่า → **Revert**

## ขอบเขตที่คืนได้
| เก็บ | ไม่เก็บ |
|:--|:--|
| ไฟล์ tracked ใน active directory | gitignored files |
| untracked ที่ไม่ถูก ignore และ ≤ 2 MiB/ไฟล์ | ไฟล์ใหญ่กว่า 2 MiB |
| | ไฟล์นอก active directory |
| | git metadata, branches, DB, process |

- ต้องอยู่ใน git repo (ไม่งั้นย้อนได้แค่บทสนทนา)
- snapshot ต่อ **model step** — ถ้า capture พลาด step นั้นอาจย้อนไฟล์ไม่ได้
- เก็บใน data dir แยก → **ถือเป็นข้อมูลอ่อนไหว**

## ก่อนใช้
1. commit/backup งานสำคัญ (snapshot ไม่ใช่ backup)
2. `git diff --stat` ดูของจริงหลัง restore
3. ระวัง shell command ที่แก้ service/DB — snapshot ย้อนไม่ได้

## ปิด/เปิด
```jsonc
{ "snapshots": false }
```
ปิดแล้วไม่ลบของเก่า แต่ rollback ไฟล์จะไม่มีข้อมูล
