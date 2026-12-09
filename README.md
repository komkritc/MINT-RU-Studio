**ภาษา:** **ไทย** | [English](README.en.md)

# MINT RU - Studio

โปรแกรมเดสก์ท็อป (PyQt6) รวม 3 งานจำลองด้านวัสดุแม่เหล็กและการบันทึกแบบ HAMR ไว้ในหน้าต่างเดียว
มีแถบเมนูด้านข้าง แผงควบคุมด้านซ้าย และพื้นที่แสดงผลด้านขวา รองรับธีมสว่าง/มืด

| ภาพ | |
|---|---|
| ![Grain Structure](docs/screenshot_grain.png) | ![HAMR Writing](docs/screenshot_hamr.png) |

### ตัวอย่างแอนิเมชัน HAMR Writing

เลเซอร์เคลื่อนที่ไปตามแทร็กให้ความร้อนแก่เกรน แล้วหัวเขียนกลับทิศแมกนีไทเซชันเป็นบิตสลับสี
(เกรน 8 nm, กระจาย 0.18, อุณหภูมิสูงสุด 760 K, สนาม 0.8 T, ความเร็ว 20 nm/ns, ความกว้างแทร็ก 25 nm)

![HAMR Writing animation](docs/hamr_writing.gif)

### ตัวอย่างแอนิเมชัน HAMR One-bit

เกรน Voronoi ถูกเลเซอร์ให้ความร้อนจนแมกนีไทเซชันลดลง แล้วกลับทิศตามสนามเขียน (ลูกศรแสดงทิศของแต่ละเกรน)
(เกรน 4 nm, กระจาย 0.15, อุณหภูมิสูงสุด 800 K, สนาม 1.0 T, เวลาเขียน 600 ps)

![HAMR One-bit animation](docs/hamr_onebit.gif)

## งานทั้ง 3 ส่วน

| หน้า | ทำอะไร | พารามิเตอร์ที่ปรับได้ |
|---|---|---|
| **Grain Structure** | สร้างโครงสร้างเกรนแบบ Voronoi ด้วย [VAMPIRE](https://vampire.york.ac.uk/) แล้วเรนเดอร์ด้วย POV-Ray แสดงมุมมอง 3D และมุมมองด้านบน | ขนาดเกรน (2–15 nm) |
| **HAMR Writing** | แอนิเมชันการเขียนต่อเนื่องตามแทร็ก (เกรน 2D) แสดงแผนที่อุณหภูมิและสถานะแมกนีไทเซชัน | ขนาดเกรน, การกระจาย, อุณหภูมิสูงสุด, FWHM เลเซอร์, สนามเขียน, ความเร็ว, ความยาวบิต, ความกว้างแทร็ก |
| **HAMR One-bit** | แอนิเมชันการเขียน 1 บิตบนเกรน Voronoi พร้อมลูกศรแมกนีไทเซชัน | ขนาดเกรน, การกระจาย, อุณหภูมิสูงสุด, สนามเขียน, เวลาเขียน |

**การใช้งานหน้า Grain Structure:** หมุนล้อเมาส์เพื่อซูม, ลากเพื่อเลื่อนภาพ, ดับเบิลคลิกหรือกด "Reset zoom" เพื่อรีเซ็ต
มีแถบความคืบหน้า (%) ขณะเรนเดอร์ (โหมดเร็วเป็นค่าเริ่มต้น)

## สิ่งที่ต้องมี

| ระบบ | HAMR Writing / One-bit | Grain Structure |
|---|---|---|
| **macOS (Apple Silicon M1 ขึ้นไป)** | Python 3.9+ | Python 3.9+ และ POV-Ray (`brew install povray`) |
| **Windows** | Python 3.9+ | ต้องมี WSL + `python3` + `povray` ใน WSL |
| **Linux** | Python 3.9+ | `povray` (`sudo apt install povray`) |

> ไบนารี VAMPIRE ที่แถมมาใน `Grain_structure/bin/` เป็นรุ่น **macOS arm64** และ **Linux x86-64**
> Mac รุ่น Intel ยังใช้หน้า Grain Structure ไม่ได้ (ต้องคอมไพล์ VAMPIRE เอง) แต่หน้า HAMR ทั้งสองใช้ได้ตามปกติ

## วิธีติดตั้งและรัน

### macOS

```bash
git clone https://github.com/komkritc/MINT-RU-Studio.git
cd MINT-RU-Studio
chmod +x run_mac.command
./run_mac.command
```

การรันครั้งแรกจะสร้าง virtual environment และติดตั้งแพ็กเกจให้อัตโนมัติ (ต้องต่ออินเทอร์เน็ต)
ถ้าจะใช้หน้า Grain Structure ให้ติดตั้ง POV-Ray ก่อน:

```bash
brew install povray
```

ถ้า macOS บล็อกไฟล์ ให้ไปที่ System Settings → Privacy & Security → Allow

### Windows

ดับเบิลคลิก `run_windows.bat` (หรือรันใน Terminal) สำหรับหน้า HAMR ใช้ได้ทันที
ถ้าจะใช้ Grain Structure ให้ติดตั้ง WSL ก่อน (เปิด PowerShell แบบ Admin):

```powershell
wsl --install
```

จากนั้นภายใน WSL:

```bash
sudo apt update && sudo apt install python3 povray
```

### ติดตั้งเองด้วย pip (ทุกระบบ)

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

## โครงสร้างโปรเจกต์

```
.
├── app.py                          # แอปหลัก (PyQt6): เมนูข้าง + แผงควบคุม + พื้นที่แสดงผล
├── mint_logo.png                   # โลโก้
├── requirements.txt
├── run_mac.command / run_windows.bat
├── Grain_structure/
│   ├── grain_backend.py            # รัน VAMPIRE → vdc → POV-Ray และส่งความคืบหน้ากลับ
│   ├── System_set_full_base.py     # ฟังก์ชันสร้างฉาก POV-Ray
│   ├── input, material.mat         # ไฟล์ตั้งค่า VAMPIRE
│   └── bin/{mac,linux}/            # ไบนารี vampire-serial และ vdc
├── HAMR_write/                     # โมเดลการเขียนต่อเนื่อง (สคริปต์เดี่ยวรันแยกได้)
├── HAMR_onebit/                    # โมเดลการเขียน 1 บิต (สคริปต์เดี่ยวรันแยกได้)
└── docs/                           # ภาพตัวอย่าง
```

สคริปต์ใน `HAMR_write/` และ `HAMR_onebit/` ยังรันแยกได้เหมือนเดิม เช่น
`python HAMR_write/HAMR_writing_2D_flat_grains.py --no-prompt` และ `python HAMR_onebit/HAMR_onebit_write.py`

## แก้ปัญหาเบื้องต้น

| อาการ | วิธีแก้ |
|---|---|
| กด Run ในหน้า Grain Structure แล้วขึ้น "Setup needed" | ติดตั้ง POV-Ray (และ WSL บน Windows) ตามหัวข้อด้านบน |
| ไม่มีหน้าต่างขึ้นบน Linux | ติดตั้งไลบรารี Qt: `sudo apt install libxcb-cursor0` |
| Mac รุ่น Intel ขึ้นข้อความว่าไบนารีรองรับเฉพาะ Apple Silicon | ใช้หน้า HAMR ได้ตามปกติ หรือคอมไพล์ VAMPIRE จากซอร์ส |

## เครดิต

- [VAMPIRE](https://github.com/richard-evans/vampire) – atomistic spin dynamics simulator
- [POV-Ray](https://www.povray.org/) – ray tracer
- โมเดล HAMR ในโปรเจกต์นี้เป็นแบบ illustrative (ไม่ใช่ผลลัพธ์ MARS/LLB)
