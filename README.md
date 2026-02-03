# Eltek Flatpack2 Voltage Control

A Python utility for monitoring and controlling Eltek Flatpack2 power supply units via CAN bus using an innomaker USB2CAN adapter.

## Features

- **Real-time monitoring** — View voltage, current, temperature, and status
- **Voltage control** — Set custom output voltage (centivolts precision)
- **Auto-discovery** — Detect PSUs and their serial numbers automatically
- **Alarm/warning reporting** — Decode and display fault conditions
- **Periodic login** — Maintains communication with the PSU

## Requirements

### Hardware
- Eltek Flatpack2 power supply unit
- innomaker USB2CAN adapter (or compatible gs_usb device)
- Proper CAN bus termination (120Ω resistor)

### Software
- Windows 10/11
- Python 3.11+
- libusb-win32 driver (install via [Zadig](https://zadig.akeo.ie/))

## Installation

1. **Install the libusb driver:**
   - Download and run [Zadig](https://zadig.akeo.ie/)
   - Select your USB2CAN device
   - Install the **libusb-win32** driver (v1.2.7.3 or later)

2. **Install Python dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

## Usage

### Monitor with known serial number
```bash
python power_supply_monitor.py --serial 175050038757
```

### Auto-discover PSU and monitor
```bash
python power_supply_monitor.py --discover
```

### Set voltage and exit
```bash
python power_supply_monitor.py --set-voltage-only 48.0
```
> Voltage takes effect after the PSU logs out (~15 seconds)

### Set voltage and continue monitoring
```bash
python power_supply_monitor.py --set-voltage 48.0
```

### Verbose mode (show all CAN messages)
```bash
python power_supply_monitor.py --verbose
```

## Command-Line Options

| Option | Description |
|--------|-------------|
| `--serial`, `-s` | PSU serial number (hex, 6 bytes). Default: `175050038757` |
| `--psu-id`, `-i` | PSU ID to assign (0x01–0x3F). Default: `0x01` |
| `--discover`, `-d` | Wait for PSU to broadcast its serial number |
| `--set-voltage` | Set output voltage (V) and continue monitoring |
| `--set-voltage-only` | Set output voltage (V) and exit |
| `--verbose`, `-v` | Print all raw CAN messages |
| `--interval` | Login interval in seconds. Default: `5.0` |

## Protocol

This implementation follows the [Flatpack2 protocol documentation](https://github.com/the6p4c/Flatpack2/blob/master/Protocol.md).

### CAN Bus Settings
- **Bitrate:** 125 kbps
- **Frame format:** Extended CAN (29-bit IDs)

### Message Types
| ID Pattern | Description |
|------------|-------------|
| `0x0500XXXX` | CAN bus introduction (broadcast every ~2s) |
| `0x05XX4400` | Login request (broadcast every ~15s) |
| `0x05XX40YY` | Status message (`YY` = state code) |
| `0x05XXBFFC` | Alarm/warning details |
| `0x050048XX` | Login message (`XX` = PSU ID × 4) |
| `0x05XX9C00` | Voltage set command |

### Status Codes
| Code | State |
|------|-------|
| `0x04` | Normal |
| `0x08` | Warning |
| `0x0C` | Alarm |
| `0x10` | Walk-in |

## Troubleshooting

**"Cannot find gs_usb device"**
- Ensure the USB2CAN adapter is connected
- Verify the libusb-win32 driver is installed via Zadig
- Check that `libusb-1.0.dll` exists in `C:\Windows\System32`

**No responses from PSU**
- Verify CAN bus wiring (CANH, CANL, GND)
- Ensure proper 120Ω termination at both ends
- Check that the serial number matches your PSU

**Voltage doesn't change**
- The PSU must log out for voltage changes to take effect
- Stop monitoring or wait ~15 seconds after sending the command

## License

MIT
