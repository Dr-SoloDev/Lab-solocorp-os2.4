---
name: "@axis/platform/opencode-attachments"
description: Feed images, PDFs, and files to the model correctly (read tool limits vs composer attachments vs references).
version: 0.1.0
category: platform
platforms: [opencode]
---

# Attachments — OpenCode platform skill

## 🎯 Purpose
ส่งภาพ/PDF/ไฟล์ให้โมเดลอ่านอย่างถูกช่องทาง

## สามช่องทาง
| ช่อง | ใช้เมื่อ | ข้อจำกัด |
|:--|:--|:--|
| `read` tool | อ่านไฟล์ในโปรเจกต์/นอกโปรเจกต์ | PNG/JPEG/GIF/WebP/PDF ≤ 20 MiB |
| composer attachment | ผู้ใช้แนบไฟล์เข้า prompt | ต้องแนบตอนสั่ง command (template ไม่ขยาย `@path`) |
| references | โฟลเดอร์/repo ภายนอกแบบมีชื่อ | ต้องมีสิทธิ์ `external_directory` |

## แนวปฏิบัติ
- screenshot/UI bug → แนบภาพ ไม่ต้องอธิบายยาว
- PDF สัญญา/spec → `read` แล้วอ้างหน้า/หัวข้อ
- ไฟล์ใหญ่ > 20 MiB → แปลง/ตัดตอนก่อน
- อย่าแนบ `.env`/secret — permission `read` ยังถาม/บล็อก

## ตรวจ
```bash
file <path>; ls -lh <path>
```
