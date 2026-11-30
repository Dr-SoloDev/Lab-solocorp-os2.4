# P0 Hardening — Setup (feat/p0-hardening-render)

> คู่มือตั้ง worktree สดให้ render P0 ได้ ก่อน merge/run test
> รายละเอียด render เต็ม: `docs/runbooks/CONTENT-LOCAL-MEDIA-RENDER.md` (§Installed Engines)

## 1. tools/pdoom-video มาจากไหน

- sparse checkout ของ upstream music-video `pdoom-video` ที่ `tools/pdoom-video/`, revision `fa164b7`
- SoloCorp ใช้เฉพาะ `app/` (renderer TypeScript + three.js) ฉาก campaign เป็นโค้ด original ทั้งหมด
- ทั้งโฟลเดอร์ถูก gitignore (`.gitignore:126`) **จงใจไม่ vendor เข้า git**
- worktree สดจึงไม่มี `tools/pdoom-video/` — ต้อง copy จาก checkout หลักด้วยมือ

## 2. copy / create อย่างไร

```bash
# จาก repo root ของ worktree สด
cp -a /data/projects/Lab-solocorp-os2.4/tools/pdoom-video tools/pdoom-video
cp -a /data/projects/Lab-solocorp-os2.4/tools/piper/models tools/piper/models

# ตรวจ: app + node_modules ต้องมา
ls tools/pdoom-video/app/package.json tools/piper/models/th_TH-tsync2-medium.onnx
```

ห้าม `git add tools/pdoom-video` / `tools/piper/models` — ต้องคงสถานะ ignored

## 3. node_modules / playwright-core 131M

- `tools/pdoom-video/app/node_modules/` = **131M** (รวม `playwright-core` **14M** v1.64.1, `three` 0.186.1)
- มากับ `cp -a` ข้างบน ไม่ต้อง install ซ้ำ
- ถ้า copy มาโดยไม่มี node_modules ให้ install ใหม่:

```bash
cd tools/pdoom-video/app && bun install   # หรือ npm ci
du -sh node_modules node_modules/playwright-core
```

- ตรวจเวอร์ชัน: Node `24.14.1`, npm `11.18.0`+, TS `7.0.2`, three `0.186.1`, playwright-core `1.64.1`
- render script เรียกผ่าน `tools/pdoom-video/app/package.json` (`require('playwright-core')`) ไม่ใช่ global install

## 4. Binary pins (CHROME / PIPER / FFMPEG)

| ตัวแปร | ค่า default / pin | ตรวจ |
|:-------|:-----------------|:-----|
| `CHROME_BIN` | `/usr/bin/google-chrome` | `"$CHROME_BIN" --version` ต้องมี `158.0.8127.88` |
| `CHROME_VERSION_PIN` | `158.0.8127.88` | override ได้เฉพาะหลัง verify update |
| `CHROME_SHA256_PIN` | `aea09d69ce7f24d5901f6bfb15dd44d0c856e793e0a498f8d8393ec7d2c308ec` | ดู §5 |
| `PIPER_BIN` | `$PIPER_BIN` → `/data/venvs/tts/bin/piper` → `which piper` | wrapper python `piper.__main__`, model `tools/piper/models/th_TH-tsync2-medium.onnx` (61M, 22.05 kHz, CC BY-NC-SA 3.0 — internal draft) |
| `FFMPEG_BIN` | `ffmpeg` (`/home/drsolodev/.local/bin/ffmpeg`, `7.0.2-static` johnvansickle) + `ffprobe` คู่กัน | `ffmpeg -version`, `ffprobe -version` |
| `REQUIRED_THAI_FONT` | `Noto Sans Thai` (override เป็นชื่ออื่นเฉพาะ negative test) | ดู §6 |

สคริปต์ `render_pdoom_scenes.mjs` / `render_model_health_frames.mjs` มี `verifyChromeBin()`:
version + sha + ห้ามรันเป็น root โดยไม่มี userns (`--no-sandbox` ถูกถอดออกใน P0)

## 5. verify sha

```bash
sha256sum /usr/bin/google-chrome
# ต้องได้ aea09d69ce7f24d5901f6bfb15dd44d0c856e793e0a498f8d8393ec7d2c308ec

google-chrome --version
# ต้องมี 158.0.8127.88
```

render จะพิมพ์ `chrome check: <version> sha256=<12 ตัวแรก>… bin=<path>` ลง stderr ทุกครั้ง —
ถ้า version/sha ไม่ตรง = fail fast พร้อมข้อความ override ด้วย `CHROME_*_PIN` หลัง verify update เท่านั้น

## 6. font check

```bash
fc-list "Noto Sans Thai" family file | head -n 5
# ต้องได้ ≥1 บรรทัด (host นี้มี NotoSansThai-*.ttf ใต้ /usr/share/fonts/truetype/noto/)
```

- renderer `_verify_thai_font()` รันก่อน render ทุกครั้ง: `fc-list` ว่าง = fail fast (กัน libass fallback เป็น tofu แบบเงียบ)
- ถ้ามี `fontTools` จะตรวจเพิ่มว่าไฟล์ `.ttf/.otf` มี Thai block glyphs (U+0E00–U+0E7F) ไม่มี = fail
- ไม่มี `fontTools` ก็ผ่านได้ด้วย `fc-list` อย่างเดียว (`fonttools_available: False` ถูกบันทึกใน report)
