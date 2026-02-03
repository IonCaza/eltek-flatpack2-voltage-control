#############################################################################################################################################################################
##
## Description :  Flatpack2 Power Supply CAN Bus Monitor
##                Communicates with Eltek Flatpack2 power supply units via CAN bus using innomaker USB2CAN device
##                Based on gs-usb 0.3.0 and Flatpack2 protocol documentation
##
## Protocol Ref:  https://github.com/the6p4c/Flatpack2/blob/master/Protocol.md
##
## Serial Number: 175050038757
## Serial Number: 175050038381
##
## Environment :  Hardware            ----------------------  Computer and innomaker usb2can module
##                System              ----------------------  Windows 11/10
##                Version of Python   ----------------------  Python 3.11+ 64bit
##
## reference   :  gs-usb              ----------------------  pip install gs-usb==0.3.0
##                libusb              ----------------------  libusb-win32 (v1.2.7.3) install by zadig
##
#############################################################################################################################################################################

import time
import struct

from gs_usb.gs_usb import GsUsb
from gs_usb.gs_usb_frame import GsUsbFrame
from gs_usb.constants import (
    CAN_EFF_FLAG,
    CAN_ERR_FLAG,
    CAN_RTR_FLAG,
)

# Constants
GS_USB_NONE_ECHO_ID = 0xFFFFFFFF

# CAN Mode flags (for gs_usb 0.3.0+)
GS_CAN_MODE_NORMAL = 0
GS_CAN_MODE_LISTEN_ONLY = (1 << 0)
GS_CAN_MODE_LOOP_BACK = (1 << 1)
GS_CAN_MODE_ONE_SHOT = (1 << 3)
GS_CAN_MODE_HW_TIMESTAMP = (1 << 4)

# CAN Baud Rate - 125 KBPS as per Flatpack2 protocol
CAN_BITRATE = 125000

# Flatpack2 CAN Message IDs (Extended CAN, 29-bit)
# TX: Login message - 0x050048XX where XX = PSU_ID * 4
# RX: CAN bus introduction - 0x0500XXXX (XXXX related to serial number)
# RX: Status message - 0x05XX40YY (XX = PSU ID, YY = state)
# RX: Login request - 0x05XX4400
# TX: Set default voltage - 0x05XX9C00
# TX/RX: Alarms/warnings - 0x05XXBFFC

# Default PSU ID to assign (valid range: 0x01 to 0x3F)
DEFAULT_PSU_ID = 0x01

# Alarm/Warning string definitions per Flatpack2 protocol
ALARMS_0_STRINGS = [
    "OVS_LOCK_OUT", "MOD_FAIL_PRIMARY", "MOD_FAIL_SECONDARY", "HIGH_MAINS",
    "LOW_MAINS", "HIGH_TEMP", "LOW_TEMP", "CURRENT_LIMIT"
]

ALARMS_1_STRINGS = [
    "INTERNAL_VOLTAGE", "MODULE_FAIL", "MOD_FAIL_SECONDARY", "FAN1_SPEED_LOW",
    "FAN2_SPEED_LOW", "SUB_MOD1_FAIL", "FAN3_SPEED_LOW", "INNER_VOLT"
]

# Serial number: 175050038757 interpreted as hex bytes: 17 50 50 03 87 57
SERIAL_NUMBER = bytes([0x17, 0x50, 0x50, 0x03, 0x83, 0x81])
#SERIAL_NUMBER = bytes([0x17, 0x50, 0x50, 0x03, 0x87, 0x57])

class PowerSupplyMonitor:
    # Login interval in seconds (PSU logs out after ~15 sec, so 5 sec is safe)
    LOGIN_INTERVAL = 5.0
    
    def __init__(self, serial_number=SERIAL_NUMBER, psu_id=DEFAULT_PSU_ID, verbose=False):
        self.serial_number = serial_number
        self.psu_id = psu_id  # PSU ID to assign (0x01 - 0x3F)
        self.serial_number_received = False
        self.detected_serial_number = None
        self.last_login_time = 0
        self.dev = None
        self.verbose = verbose  # Print all raw messages
        self.login_count = 0
        
    def connect(self):
        """Connect to USB2CAN device"""
        devs = GsUsb.scan()
        if len(devs) == 0:
            print("Cannot find gs_usb device")
            print("Make sure:")
            print("  1. USB2CAN device is connected")
            print("  2. libusb driver is installed (use Zadig)")
            print("  3. libusb-1.0.dll is in C:\\Windows\\System32")
            return False
        
        # Use first device (change index if you have multiple devices)
        self.dev = devs[0]
        print(f"Found device: {self.dev}")
        
        # Stop device first in case it wasn't properly stopped
        try:
            self.dev.stop()
        except:
            pass
        
        # Set bitrate to 125 KBPS
        if not self.dev.set_bitrate(CAN_BITRATE):
            print(f"Cannot set bitrate to {CAN_BITRATE}")
            return False
        
        print(f"Bitrate set to {CAN_BITRATE} bps")
        
        # Start in normal mode for actual CAN bus communication
        self.dev.start(GS_CAN_MODE_NORMAL)
        print("Device started in NORMAL mode")
        
        return True
    
    def disconnect(self):
        """Disconnect from USB2CAN device"""
        if self.dev:
            try:
                self.dev.stop()
                print("Device stopped")
            except:
                pass
    
    def print_message(self, can_id, data, prefix="RX"):
        """Print raw CAN message (only when verbose)"""
        if self.verbose:
            data_str = " ".join([f"0x{b:02X}" for b in data])
            print(f"{prefix} ID: 0x{can_id:08X} Len: {len(data)} Data: {data_str}")
    
    def send_login(self):
        """
        Send login message to power supply.
        
        Per Flatpack2 protocol (https://github.com/the6p4c/Flatpack2/blob/master/Protocol.md):
        - Message ID: 0x050048XX where XX = PSU_ID * 4
        - Bytes 0-5: Power supply's serial number
        - Bytes 6-7: 0x00
        
        The PSU will log out after ~15 seconds if no login message is received.
        """
        # Create 8-byte buffer: serial number in bytes 0-5, zeros in bytes 6-7
        tx_data = bytearray(8)
        for i in range(min(6, len(self.serial_number))):
            tx_data[i] = self.serial_number[i]
        # Bytes 6-7 are already 0x00
        
        # Login message ID: 0x050048XX where XX = PSU_ID * 4
        login_id = 0x05004800 | (self.psu_id * 4)
        
        frame = GsUsbFrame(can_id=login_id | CAN_EFF_FLAG, data=bytes(tx_data))
        
        if self.dev.send(frame):
            self.login_count += 1
            if self.verbose:
                print(f"TX Login #{self.login_count}: 0x{login_id:08X}")
            elif self.login_count == 1:
                print(f"Sent first login to PSU (ID: 0x{self.psu_id:02X})")
            # Print a dot to show we're still alive (every 5 logins = 25 sec)
            elif self.login_count % 5 == 0:
                print(".", end="", flush=True)
        else:
            print("Failed to send login message")
    
    def process_can_introduction(self, can_id, data):
        """
        Process CAN bus introduction message (0x0500XXXX).
        
        Per Flatpack2 protocol:
        - Sent every ~2 seconds by PSU
        - XXXX are usually last 4 digits of serial number
        - Byte 0: 0x1B
        - Bytes 1-6: Serial number
        - Byte 7: 0x00
        """
        if len(data) < 7 or data[0] != 0x1B:
            return  # Not a valid introduction message
        
        # Extract serial number from bytes 1-6
        self.detected_serial_number = bytes(data[1:7])
        serial_str = "".join([f"{b:02X}" for b in self.detected_serial_number])
        
        # Only print if this is the first time we see this PSU
        if not self.serial_number_received:
            print(f"[INTRO] Found PSU with serial: {serial_str}")
            # Use detected serial number for future logins
            self.serial_number = self.detected_serial_number
            self.serial_number_received = True
    
    def process_login_request(self, can_id, data):
        """
        Process login request message (0x05XX4400).
        
        Per Flatpack2 protocol:
        - Sent every ~15 seconds by PSU
        - XX is the PSU's ID
        - Bytes 0-5: Serial number
        - Bytes 6-7: 0x00
        """
        # Extract PSU ID from message ID
        detected_psu_id = (can_id >> 16) & 0xFF
        
        # Extract serial number from bytes 0-5
        self.detected_serial_number = bytes(data[0:6])
        serial_str = "".join([f"{b:02X}" for b in self.detected_serial_number])
        
        # Only print if this is the first time or verbose mode
        if not self.serial_number_received or self.verbose:
            print(f"[LOGIN REQ] PSU ID: 0x{detected_psu_id:02X}, Serial: {serial_str}")
        
        # Use detected serial number for future logins
        self.serial_number = self.detected_serial_number
        self.serial_number_received = True
    
    def process_status_message(self, can_id, data):
        """
        Process status message from power supply (0x05XX40YY).
        
        Per Flatpack2 protocol:
        - XX is the PSU's ID
        - YY indicates state: 0x04=Normal, 0x08=Warning, 0x0C=Alarm, 0x10=Walk-in
        - Data format (little-endian):
          - Byte 0: Intake temperature (°C)
          - Bytes 1-2: Current (deciamps, e.g., 212 = 21.2A)
          - Bytes 3-4: Output voltage (centivolts, e.g., 4852 = 48.52V)
          - Bytes 5-6: Input voltage (volts)
          - Byte 7: Output temperature (°C)
        """
        if len(data) < 8:
            return
        
        # Extract PSU ID and state from message ID
        psu_id = (can_id >> 16) & 0xFF
        state = can_id & 0xFF
        
        # Parse data (little-endian)
        intake_temp = data[0]
        current = 0.1 * (data[1] | (data[2] << 8))  # deciamps to amps
        output_voltage = 0.01 * (data[3] | (data[4] << 8))  # centivolts to volts
        input_voltage = data[5] | (data[6] << 8)  # volts
        output_temp = data[7]
        
        # Decode state
        state_str = {
            0x04: "OK",
            0x08: "WARN",
            0x0C: "ALARM",
            0x10: "WALK-IN"
        }.get(state, f"0x{state:02X}")
        
        # Print compact status line
        print(f"[STATUS] {output_voltage:.2f}V {current:.1f}A | In:{input_voltage}V | Temp:{intake_temp}/{output_temp}°C | {state_str}")
        
        has_warning = (state == 0x08)
        has_alarm = (state == 0x0C)
        
        # If warning or alarm, request details
        if has_warning or has_alarm:
            # Request alarm/warning info: 0x05XXBFFC
            request_id = 0x05000000 | (psu_id << 16) | 0xBFFC
            tx_data = bytes([0x08, 0x04 if has_warning else 0x08, 0x00])
            frame = GsUsbFrame(can_id=request_id | CAN_EFF_FLAG, data=tx_data)
            self.dev.send(frame)
    
    def process_warning_or_alarm_message(self, can_id, data):
        """
        Process warning/alarm information response (0x05XXBFFC).
        
        Per Flatpack2 protocol:
        - Byte 0: 0x0E
        - Byte 1: 0x04 (warnings) or 0x08 (alarms)
        - Byte 2: 0x00
        - Byte 3: Warning/alarm bit field byte 1
        - Byte 4: Warning/alarm bit field byte 2
        - Bytes 5-6: 0x00
        """
        if len(data) < 5:
            return
        
        is_warning = (data[1] == 0x04)
        alarms0 = data[3]
        alarms1 = data[4]
        
        alarm_list = []
        for i in range(8):
            if alarms0 & (1 << i):
                alarm_list.append(ALARMS_0_STRINGS[i])
            if alarms1 & (1 << i):
                alarm_list.append(ALARMS_1_STRINGS[i])
        
        label = "WARNING" if is_warning else "ALARM"
        if alarm_list:
            print(f"[{label}] {', '.join(alarm_list)}")
        else:
            print(f"[{label}] (none active)")
    
    def process_message(self, can_id, data):
        """
        Process received CAN message based on ID.
        
        Message types per Flatpack2 protocol:
        - 0x0500XXXX: CAN bus introduction (broadcast every ~2 sec)
        - 0x05XX4400: Login request (broadcast every ~15 sec)
        - 0x05XX40YY: Status message (YY = state)
        - 0x05XXBFFC: Warning/alarm information
        """
        # Ignore error frames and noise (very low IDs are not Flatpack2 messages)
        # Flatpack2 uses IDs starting with 0x05XXXXXX
        if can_id < 0x05000000:
            # Only show in verbose mode, and don't spam
            if self.verbose:
                self.print_message(can_id, data, "RX Noise/Err")
            return
        
        # Check for CAN bus introduction (0x0500XXXX) - byte 0 should be 0x1B
        if (can_id & 0xFFFF0000) == 0x05000000 and len(data) > 0 and data[0] == 0x1B:
            self.print_message(can_id, data, "RX Intro")
            self.process_can_introduction(can_id, data)
        
        # Check for login request (0x05XX4400)
        elif (can_id & 0xFF00FFFF) == 0x05004400:
            self.print_message(can_id, data, "RX Login Req")
            self.process_login_request(can_id, data)
        
        # Check for status message (0x05XX40YY where YY = 04, 08, 0C, or 10)
        elif (can_id & 0xFF00FF00) == 0x05004000:
            self.print_message(can_id, data, "RX Status")
            self.process_status_message(can_id, data)
        
        # Check for warning/alarm detail message (0x05XXBFFC)
        elif (can_id & 0xFF00FFFF) == 0x0500BFFC:
            self.print_message(can_id, data, "RX Alarm")
            self.process_warning_or_alarm_message(can_id, data)
        
        # Unknown Flatpack2 message - print if verbose
        elif self.verbose:
            self.print_message(can_id, data, "RX Unknown")
    
    def send_voltage_command(self, voltage_v):
        """
        Send voltage set command to power supply.
        
        Per Flatpack2 protocol (0x05XX9C00):
        - Voltage is in centivolts (e.g., 48.52V = 4852)
        - Data format: 0x29, 0x15, 0x00, voltage_low, voltage_high
        
        Args:
            voltage_v: Desired voltage in volts (e.g., 48.0)
        """
        voltage_cv = int(voltage_v * 100)  # Convert to centivolts
        
        # Message ID: 0x05XX9C00 where XX is PSU ID
        msg_id = 0x05000000 | (self.psu_id << 16) | 0x9C00
        
        # Data format: 0x29, 0x15, 0x00, voltage_low, voltage_high
        tx_data = bytes([
            0x29, 0x15, 0x00,
            voltage_cv & 0xFF,        # Low byte
            (voltage_cv >> 8) & 0xFF  # High byte
        ])
        
        frame = GsUsbFrame(can_id=msg_id | CAN_EFF_FLAG, data=tx_data)
        
        if self.dev.send(frame):
            print(f"TX Voltage command: {voltage_v:.2f}V ({voltage_cv} centivolts)")
            return True
        else:
            print("Failed to send voltage command")
            return False
    
    def set_voltage_sequence(self, voltage_v, wait_for_discovery=True):
        """
        Execute the full voltage-setting sequence per Flatpack2 protocol.
        
        Sequence (based on Arduino reference):
        1. Wait for CAN bus introduction (0x0500XXXX) to get serial number
        2. Send login message (0x050048XX)
        3. Wait 100ms
        4. Send voltage set command (0x05XX9C00)
        5. Exit - voltage takes effect when PSU logs out (~15 sec)
        
        Args:
            voltage_v: Desired voltage in volts
            wait_for_discovery: If True, wait for PSU to broadcast serial
        """
        print("=" * 60)
        print(f"Setting Flatpack2 voltage to {voltage_v:.2f}V")
        print("=" * 60)
        
        if wait_for_discovery:
            print("Step 1: Waiting for PSU introduction message...")
            
            # Wait for introduction message (up to 10 seconds)
            start_time = time.time()
            while not self.serial_number_received:
                if time.time() - start_time > 10:
                    print("Timeout waiting for PSU. Using provided serial number.")
                    self.serial_number_received = True
                    break
                
                iframe = GsUsbFrame()
                if self.dev.read(iframe, 100):
                    if iframe.echo_id == GS_USB_NONE_ECHO_ID:
                        can_id = iframe.can_id & 0x1FFFFFFF
                        data = bytes(iframe.data[:iframe.can_dlc])
                        
                        # Check for introduction message
                        if (can_id & 0xFFFF0000) == 0x05000000 and len(data) > 0 and data[0] == 0x1B:
                            self.process_can_introduction(can_id, data)
                            break
        else:
            print("Step 1: Using provided serial number")
            self.serial_number_received = True
        
        serial_str = "".join([f"{b:02X}" for b in self.serial_number])
        print(f"Serial number: {serial_str}")
        
        # Step 2: Send login
        print("Step 2: Sending login...")
        self.send_login()
        
        # Step 3: Wait 100ms (as per Arduino code)
        print("Step 3: Waiting 100ms...")
        time.sleep(0.1)
        
        # Step 4: Send voltage command
        print("Step 4: Sending voltage command...")
        self.send_voltage_command(voltage_v)
        
        print("=" * 60)
        print("Voltage command sent!")
        print("Voltage will take effect when PSU logs out (~15 seconds).")
        print("=" * 60)
        
        return True
    
    def run(self):
        """Main loop - send periodic logins and listen for responses"""
        print("=" * 60)
        print("Flatpack2 Power Supply CAN Bus Monitor")
        print(f"Serial Number: {''.join([f'{b:02X}' for b in self.serial_number])}")
        print(f"PSU ID: 0x{self.psu_id:02X}")
        print(f"Bitrate: {CAN_BITRATE} bps (125 kbit/s)")
        print(f"Login interval: {self.LOGIN_INTERVAL} seconds")
        print("-" * 60)
        print("NOTE: CAN bus requires proper termination (120 ohm) and a")
        print("      connected device. Noise/errors are normal without this.")
        print("-" * 60)
        print("Press Ctrl+C to exit")
        print("=" * 60)
        print("Waiting for Flatpack2 PSU responses...")
        print()
        
        # For the provided serial number, we can start logging in immediately
        # Set this to True to use the predefined serial number
        # Set to False to wait for PSU to broadcast its serial number first
        self.serial_number_received = True
        
        while True:
            current_time = time.time()
            
            # Send login every LOGIN_INTERVAL seconds (PSU logs out after ~15 sec)
            if self.serial_number_received and (current_time - self.last_login_time) >= self.LOGIN_INTERVAL:
                self.send_login()
                self.last_login_time = current_time
            
            # Try to read a message (10ms timeout to be responsive but not busy-loop)
            iframe = GsUsbFrame()
            if self.dev.read(iframe, 10):
                # Filter out echo frames (our own transmitted messages)
                if iframe.echo_id == GS_USB_NONE_ECHO_ID:
                    # Extract CAN ID (remove extended frame flag for processing)
                    can_id = iframe.can_id & 0x1FFFFFFF
                    
                    # Get data as bytes
                    data = bytes(iframe.data[:iframe.can_dlc])
                    
                    self.process_message(can_id, data)


def parse_serial_number(serial_str):
    """
    Parse serial number from string.
    
    Accepts formats:
    - Hex string without separators: "175050038757" -> [0x17, 0x50, 0x50, 0x03, 0x87, 0x57]
    - Hex string with colons: "17:50:50:03:87:57"
    - Hex string with spaces: "17 50 50 03 87 57"
    """
    # Remove common separators
    clean = serial_str.replace(":", "").replace(" ", "").replace("-", "")
    
    # Must be exactly 12 hex characters (6 bytes)
    if len(clean) != 12:
        raise ValueError(f"Serial number must be 6 bytes (12 hex chars), got {len(clean)} chars")
    
    try:
        return bytes([int(clean[i:i+2], 16) for i in range(0, 12, 2)])
    except ValueError:
        raise ValueError(f"Invalid hex characters in serial number: {serial_str}")


def main():
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Flatpack2 Power Supply CAN Bus Monitor",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Monitor PSU with known serial number
  python power_supply_monitor.py --serial 175050038757
  
  # Discover PSU and monitor
  python power_supply_monitor.py --discover
  
  # Set voltage to 48V and exit (voltage applies after ~15s)
  python power_supply_monitor.py --set-voltage-only 48.0
  
  # Set voltage to 48V and continue monitoring
  python power_supply_monitor.py --set-voltage 48.0
  
  # Discover PSU, set voltage, and exit
  python power_supply_monitor.py --discover --set-voltage-only 48.0

Protocol documentation: https://github.com/the6p4c/Flatpack2/blob/master/Protocol.md
        """
    )
    
    parser.add_argument(
        "--serial", "-s",
        type=str,
        default="175050038757",
        help="Power supply serial number (hex, 6 bytes). Default: 175050038757"
    )
    
    parser.add_argument(
        "--psu-id", "-i",
        type=lambda x: int(x, 0),  # Accept hex (0x01) or decimal (1)
        default=DEFAULT_PSU_ID,
        help=f"PSU ID to assign (0x01-0x3F). Default: 0x{DEFAULT_PSU_ID:02X}"
    )
    
    parser.add_argument(
        "--discover", "-d",
        action="store_true",
        help="Wait for PSU to broadcast its serial number instead of using provided one"
    )
    
    parser.add_argument(
        "--set-voltage",
        type=float,
        default=None,
        help="Set output voltage (volts) and continue monitoring."
    )
    
    parser.add_argument(
        "--set-voltage-only",
        type=float,
        default=None,
        help="Set output voltage (volts) and exit. Voltage applies after ~15s logout."
    )
    
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Print all raw CAN messages"
    )
    
    parser.add_argument(
        "--interval",
        type=float,
        default=5.0,
        help="Login interval in seconds (default: 5.0, PSU times out at ~15s)"
    )
    
    args = parser.parse_args()
    
    # Parse serial number
    try:
        serial = parse_serial_number(args.serial)
    except ValueError as e:
        print(f"Error: {e}")
        return
    
    # Validate PSU ID
    if not (0x01 <= args.psu_id <= 0x3F):
        print(f"Error: PSU ID must be between 0x01 and 0x3F, got 0x{args.psu_id:02X}")
        return
    
    monitor = PowerSupplyMonitor(serial_number=serial, psu_id=args.psu_id, verbose=args.verbose)
    monitor.LOGIN_INTERVAL = args.interval
    
    if not monitor.connect():
        print("Failed to connect to USB2CAN device")
        return
    
    try:
        # Mode 1: Set voltage only and exit (voltage applies after PSU logout)
        if args.set_voltage_only is not None:
            monitor.set_voltage_sequence(args.set_voltage_only, wait_for_discovery=args.discover)
            print("\nExiting. PSU will apply new voltage after logout timeout (~15s).")
            return
        
        # Mode 2: Set voltage then continue monitoring
        if args.set_voltage is not None:
            # If discover mode, wait for PSU to broadcast serial first
            if args.discover:
                monitor.serial_number_received = False
            monitor.set_voltage_sequence(args.set_voltage, wait_for_discovery=args.discover)
            print("\nContinuing to monitor (keeping PSU logged in)...")
            print("Note: Voltage won't change while logged in. Press Ctrl+C to exit.")
            print()
        
        # Mode 3: Discovery mode - wait for PSU serial
        elif args.discover:
            monitor.serial_number_received = False
            print("Discovery mode: Waiting for PSU to broadcast serial number...")
        
        # Run main monitoring loop
        monitor.run()
        
    except KeyboardInterrupt:
        print("\nExiting...")
    finally:
        monitor.disconnect()


if __name__ == "__main__":
    main()
