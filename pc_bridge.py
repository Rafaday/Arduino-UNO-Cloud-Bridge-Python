#!/usr/bin/env python3
"""
Arduino Cloud Bridge (PC, Free-plan version)
=============================================

Uses Arduino Cloud's Device API (arduino-iot-cloud library), which authenticates
with a Device ID + Secret Key from a "Manual device" - this works on the FREE
plan. It's a different mechanism than the REST API (Client ID/Secret from
api-keys), which requires a paid "Maker" plan.

Just like before: the Uno holds its own credentials and sends them to this
script on request ("GET_CONFIG"). Nothing is stored on disk here either.

Requirements:
    pip install arduino-iot-cloud pyserial

Usage:
    python pc_bridge.py
    python pc_bridge.py --port COM5
    python pc_bridge.py --port /dev/ttyACM0
"""

import argparse
import sys
import threading
import time
from typing import Optional

import serial
import serial.tools.list_ports
from arduino_iot_cloud import ArduinoCloudClient

CONFIG_REQUEST_TIMEOUT_SECONDS = 5.0
CONFIG_REQUEST_MAX_RETRIES = 5
INITIAL_CONNECT_TIMEOUT_SECONDS = 15.0


def find_serial_port() -> Optional[str]:
    ports = list(serial.tools.list_ports.comports())
    if not ports:
        return None
    if len(ports) == 1:
        return ports[0].device

    print("Multiple serial ports found:")
    for i, p in enumerate(ports):
        print(f"  [{i}] {p.device} - {p.description}")
    choice = input("Select the port number for your Arduino Uno: ").strip()
    try:
        return ports[int(choice)].device
    except (ValueError, IndexError):
        print("Invalid selection.")
        return None


def parse_value(raw_value: str):
    """Converts the plain-text value coming from the Uno into bool/int/float/str."""
    if raw_value.lower() == "true":
        return True
    if raw_value.lower() == "false":
        return False
    try:
        return int(raw_value)
    except ValueError:
        pass
    try:
        return float(raw_value)
    except ValueError:
        pass
    return raw_value


class ArduinoBridge:
    def __init__(self, port: str, baud_rate: int = 9600):
        self.port_name = port
        self.baud_rate = baud_rate
        self.serial_conn: Optional[serial.Serial] = None
        self.cloud_client: Optional[ArduinoCloudClient] = None

        self.upload_variable_names: set[str] = set()
        self.control_variable_names: set[str] = set()

        self._stop_event = threading.Event()
        self._last_reported_connected = False

    # ------------------------------------------------------------------
    # USB Serial
    # ------------------------------------------------------------------

    def open_serial(self) -> bool:
        try:
            self.serial_conn = serial.Serial(self.port_name, self.baud_rate, timeout=1)
            time.sleep(2)  # give the Uno time to reset after the port opens
            print(f"USB: connected on {self.port_name}")
            return True
        except serial.SerialException as e:
            print(f"USB: error opening port - {e}")
            return False

    def _read_line(self) -> Optional[str]:
        assert self.serial_conn is not None
        try:
            raw = self.serial_conn.readline()
        except serial.SerialException as e:
            print(f"USB: read error - {e}")
            return None
        if not raw:
            return None
        try:
            return raw.decode(errors="ignore").strip()
        except Exception:
            return None

    def send_to_uno(self, variable_name: str, value: object) -> None:
        if self.serial_conn is None:
            print(f"[serial] cannot send '{variable_name}': port not open")
            return
        # Normalize Python's True/False (which would print as "True"/"False")
        # to "1"/"0", which is what the Uno sketch actually checks for.
        if isinstance(value, bool):
            text_value = "1" if value else "0"
        else:
            text_value = str(value)
        command = f"{variable_name}:{text_value}\n"
        try:
            self.serial_conn.write(command.encode())
            print(f"[serial >>] sent: {command.strip()}")
        except serial.SerialException as e:
            print(f"Error writing to USB: {e}")

    def request_config_from_uno(self):
        """Sends GET_CONFIG and waits for CONFIG:deviceId,secretKey,uploadVars,controlVars"""
        assert self.serial_conn is not None
        for attempt in range(1, CONFIG_REQUEST_MAX_RETRIES + 1):
            print(f"Requesting credentials from Arduino... (attempt {attempt})")
            self.serial_conn.write(b"GET_CONFIG\n")

            deadline = time.time() + CONFIG_REQUEST_TIMEOUT_SECONDS
            while time.time() < deadline:
                line = self._read_line()
                if line is None:
                    continue
                if line.startswith("CONFIG:"):
                    payload = line[len("CONFIG:"):]
                    fields = payload.split(",", 3)
                    if len(fields) == 4:
                        device_id, secret_key, upload_vars, control_vars = fields
                        return (
                            device_id.strip(),
                            secret_key.strip(),
                            [v for v in upload_vars.split("|") if v],
                            [v for v in control_vars.split("|") if v],
                        )
                    print("Malformed CONFIG line received from Arduino")
        print("Connection error: Arduino did not send credentials")
        return None

    # ------------------------------------------------------------------
    # Arduino Cloud (Device API)
    # ------------------------------------------------------------------

    def make_control_callback(self, variable_name: str):
        """Returns an on_write callback that forwards Cloud changes to the Uno."""
        def on_write(client, value):
            print(f"[cloud >>] '{variable_name}' changed to {value!r} (from dashboard)")
            self.send_to_uno(variable_name, value)
        return on_write

    def connect_to_cloud(self, device_id: str, secret_key: str,
                          upload_vars: list[str], control_vars: list[str]) -> bool:
        self.upload_variable_names = set(upload_vars)
        self.control_variable_names = set(control_vars)

        print("Cloud: connecting...")
        client = ArduinoCloudClient(
            device_id=device_id,
            username=device_id,
            password=secret_key,
            sync_mode=True,
        )

        for name in upload_vars:
            client.register(name, value=None)
        for name in control_vars:
            client.register(name, value=None, on_write=self.make_control_callback(name))

        self.cloud_client = client

        # client.start() blocks until connected (it retries internally on
        # transient errors, but with wrong credentials it can retry forever,
        # so we run it in a background thread and just wait up to a timeout
        # to report the initial status).
        connect_thread = threading.Thread(target=self._run_cloud_client, daemon=True)
        connect_thread.start()

        deadline = time.time() + INITIAL_CONNECT_TIMEOUT_SECONDS
        while time.time() < deadline:
            if client.connected:
                print("Connected")
                self._last_reported_connected = True
                return True
            time.sleep(0.5)

        print("Connection error (check your Device ID / Secret Key / internet connection)")
        print("Still retrying in the background...")
        return False

    def _run_cloud_client(self):
        """Runs client.start() (blocking, sync mode) then polls with update()."""
        client = self.cloud_client
        assert client is not None
        try:
            client.start()
        except Exception as e:
            print(f"Cloud: fatal error starting client - {e}")
            return

        while not self._stop_event.is_set():
            try:
                client.update()
            except Exception as e:
                print(f"Cloud: update error - {e}")
            time.sleep(0.2)

    def status_watch_loop(self):
        """Prints Connected / Connection error whenever the state changes."""
        while not self._stop_event.is_set():
            time.sleep(1.0)
            if self.cloud_client is None:
                continue
            is_connected = self.cloud_client.connected
            if is_connected != self._last_reported_connected:
                print("Connected" if is_connected else "Connection error")
                self._last_reported_connected = is_connected

    def handle_line_from_uno(self, line: str) -> None:
        if not line or line.startswith("CONFIG:"):
            return
        parts = line.split(":", 1)
        if len(parts) != 2:
            return
        variable_name, raw_value = parts
        if self.cloud_client is None or variable_name not in self.upload_variable_names:
            return
        self.cloud_client[variable_name] = parse_value(raw_value)

    def serial_read_loop(self) -> None:
        while not self._stop_event.is_set():
            line = self._read_line()
            if line:
                self.handle_line_from_uno(line)

    def run(self) -> None:
        if not self.open_serial():
            sys.exit(1)

        config = self.request_config_from_uno()
        if config is None:
            sys.exit(1)

        device_id, secret_key, upload_vars, control_vars = config
        self.connect_to_cloud(device_id, secret_key, upload_vars, control_vars)

        reader_thread = threading.Thread(target=self.serial_read_loop, daemon=True)
        status_thread = threading.Thread(target=self.status_watch_loop, daemon=True)
        reader_thread.start()
        status_thread.start()

        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\nStopping...")
            self._stop_event.set()
            if self.serial_conn:
                self.serial_conn.close()


def main():
    parser = argparse.ArgumentParser(description="Arduino Uno <-> Arduino IoT Cloud bridge (Free plan)")
    parser.add_argument("--port", help="Serial port (e.g. COM5, /dev/ttyACM0). Auto-detected if omitted.")
    parser.add_argument("--baud", type=int, default=9600, help="Baud rate (default: 9600)")
    args = parser.parse_args()

    port = args.port or find_serial_port()
    if not port:
        print("No serial port found/selected. Connect the Uno and try again, or pass --port explicitly.")
        sys.exit(1)

    bridge = ArduinoBridge(port, args.baud)
    bridge.run()


if __name__ == "__main__":
    main()
