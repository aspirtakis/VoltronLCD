# VoltronLCD

Custom LCD/Dashboard system for VOLTON EM-100 EEC L6e Electric Car using Raspberry Pi 4.

## Target Vehicle
- **VOLTON EM-100** EEC L6e Electric Quadricycle
- **Controllers**: FarDriver (Bluetooth) + VOTOL EM-150 (USB Serial)

## Hardware

| Component | Details |
|-----------|---------|
| **Raspberry Pi 4B** | 4GB RAM, Debian 13 (Trixie), IP: 192.168.1.68 |
| **Screen** | HDMI touchscreen (connected via Cage/Wayland kiosk) |
| **FarDriver Controller** | Bluetooth dongle (BT connection) |
| **VOTOL EM-150 Controller** | USB Serial (PL2303 adapter, 9600 baud) |
| **Reverse Camera** | Analog camera → USB capture dongle |

## Features (Scope)

### Phase 1 - Core Dashboard
- [ ] Install system dependencies (Bluetooth, audio, serial, display libs)
- [ ] VOTOL EM-150 serial decoder (protocol already documented)
  - Battery Voltage (B5-B6)
  - Battery Current (B7-B8)
  - Motor RPM (B14-B15)
  - Controller Temp (B16, value - 50 = °C)
  - External Temp (B17)
  - Fault Codes (B10-B13)
  - Status/Gear (B20-B21)
- [ ] FarDriver Bluetooth decoder
  - Sniff protocol from Pi's built-in Bluetooth
  - Decode voltage, current, RPM, temp
- [ ] Dashboard GUI (PyQt5 or Pygame on Wayland)
  - Speed / RPM gauge
  - Battery voltage + SOC % bar
  - Current draw (amps)
  - Power (watts)
  - Controller & motor temperature
  - Fault code display
  - Gear indicator (Forward / Neutral / Reverse)

### Phase 2 - Reverse Camera
- [ ] USB video capture integration (OpenCV)
- [ ] Auto-switch to camera when reverse gear detected (VOTOL B20 status bit)
- [ ] Overlay voltage/battery info on camera view
- [ ] Auto-switch back to dashboard on forward gear

### Phase 3 - Audio & Alerts
- [ ] Install audio drivers / USB sound card support
- [ ] Audio alerts: low battery, overtemp, fault codes
- [ ] Reverse beep sound
- [ ] Optional: music playback

### Phase 4 - Apple CarPlay
- [ ] Install OpenAuto Pro or Carlinkit dongle support
- [ ] CarPlay integration (maps, music, calls, Siri)
- [ ] Tab switching: Dashboard / CarPlay / Camera
- [ ] Bottom status bar always visible (voltage, amps, temp, SOC%)

### Phase 5 - Polish
- [ ] Auto-start on boot (systemd service)
- [ ] Auto-shutdown on power loss
- [ ] Trip computer (distance, Wh/km, trip time)
- [ ] Trip history logging + CSV export
- [ ] Settings screen (units, brightness, alerts config)
- [ ] OTA update support

## VOTOL EM-150 Protocol Reference

### Serial: 9600 baud, 24-byte frames

**Request (host → controller):**
```
C9 14 02 53 48 4F 57 00 00 00 00 00 AA 00 00 00 1E AA 04 67 00 F3 52 0D
```

**Response (controller → host, 24 bytes):**

| Bytes | Data | Conversion |
|-------|------|------------|
| B0-B1 | Header | Always `C0 14` |
| B5-B6 | Battery Voltage | Fixed-point decimal |
| B7-B8 | Battery Current | Fixed-point decimal |
| B10-B13 | Fault Codes | 32-bit |
| B14-B15 | Motor RPM | Integer |
| B16 | Controller Temp | value - 50 = °C |
| B17 | External Temp | value - 50 = °C |
| B20 | Status | Gear, brakes, regen, antitheft |
| B21 | State | IDLE/INIT/START/RUN/STOP/BRAKE/WAIT/FAULT |
| B22 | Checksum | XOR of bytes 0-21 |

## FarDriver Protocol Reference

- Connection: Bluetooth (via built-in Pi BT or USB dongle)
- Baud: 19200 (over BT serial)
- Protocol: **To be sniffed and decoded** from Pi

## Raspberry Pi Setup

- **SSH**: `ssh root@192.168.1.68` (password: `a224935a`)
- **OS**: Debian 13 (Trixie), aarch64
- **Python**: 3.13.5
- **Display**: Wayland (Cage kiosk compositor)
- **Storage**: 58GB SD (43GB free)

## Architecture

```
┌─────────────────────────────────────────────┐
│              Raspberry Pi 4                  │
│                                              │
│  ┌──────────┐  ┌──────────┐  ┌───────────┐  │
│  │ VOTOL    │  │ FarDriver│  │ Camera    │  │
│  │ Serial   │  │ Bluetooth│  │ USB       │  │
│  │ Decoder  │  │ Decoder  │  │ Capture   │  │
│  └────┬─────┘  └────┬─────┘  └─────┬─────┘  │
│       │              │              │        │
│       └──────┬───────┘              │        │
│              │                      │        │
│       ┌──────▼──────┐        ┌──────▼──────┐ │
│       │  Dashboard  │◄──────►│   Camera    │ │
│       │    GUI      │ switch │    View     │ │
│       └──────┬──────┘        └─────────────┘ │
│              │                               │
│       ┌──────▼──────┐                        │
│       │  CarPlay    │                        │
│       │  (Phase 4)  │                        │
│       └─────────────┘                        │
│              │                               │
│       ┌──────▼──────┐                        │
│       │ HDMI Output │──────► Touchscreen     │
│       └─────────────┘                        │
│       ┌─────────────┐                        │
│       │ Audio Out   │──────► Speakers        │
│       └─────────────┘                        │
└─────────────────────────────────────────────┘
```

## Resources
- [VOTOL Serial Protocol - Endless Sphere](https://endless-sphere.com/sphere/threads/votol-serial-communication-protocol.112970/)
- [VOTOL EM-100/150 Discussion](https://endless-sphere.com/sphere/threads/votol-em-100-em-150-controllers.95969/)
- [VOTOL Wiring Diagram - SiAECOSYS](https://www.siaecosys.com/show/?id=258)
