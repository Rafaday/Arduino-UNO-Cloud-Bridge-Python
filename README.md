# Arduino UNO Cloud Bridge — Python

## Overview

A Python script for using **Arduino IoT Cloud** with an **Arduino Uno** or other boards without built-in Wi-Fi. Python acts as a bridge between the Arduino and the Arduino Cloud Dashboard.

The script is intentionally simple and relies on two libraries:

- **pyserial** – Sends and receives data between the Arduino and the Python script.
- **arduino-iot-cloud** – Manages the connection and data flow between Python and Arduino Cloud.

---

## Requirements

- Arduino Uno (or another board without built-in connectivity)
- Python **3.9+** with `pip`
- Arduino Cloud account (**Free** plan is sufficient)
- Arduino IDE to upload the sketch

---

# Example: Dashboard button controls an LED

## 1. Create the Device

1. Go to **https://app.arduino.cc/iot**.
2. Navigate to **Devices → Add Device → "Manual device"**.

> **Note:** Do **not** use the Wi-Fi board wizard, since the Arduino Uno has no built-in Wi-Fi.

3. Give the device a name (for example, `uno-led-bridge`).
4. Save the generated:
   - **Device ID**
   - **Secret Key**

> **Important:** The Secret Key is displayed only once.

---

## 2. Create the Thing

1. Go to **Things → Create Thing**.
2. Give it a name (for example, `Uno LED Control`).
3. Under **Associated Device**, select the manual device created in the previous step.

### Add a Variable

| Setting | Value |
|---------|-------|
| Name | `ledState` |
| Type | `boolean` |
| Permission | **Read & Write** |

---

## 3. Create the Dashboard

1. Go to **Dashboards → Create Dashboard**.
2. Add a **Switch** widget.
3. Select **Link Variable** and choose:

```text
Thing
└── ledState
```

The relationship is:

```text
Device (Device ID + Secret Key)
        │
        ▼
Thing (links the Device and defines the Variables)
        │
        ▼
Dashboard (links a Widget to a Thing Variable)
```

---

## 4. Prepare the Arduino Uno sketch

Open `uno_led_button.ino`, fill in your credentials, and upload it.

```cpp
const char* ARDUINO_DEVICE_ID  = "YOUR_DEVICE_ID";
const char* ARDUINO_SECRET_KEY = "YOUR_SECRET_KEY";

const char* UPLOAD_VARIABLES  = "";          // This example does not upload data
const char* CONTROL_VARIABLES = "ledState";  // Receives this variable from the dashboard
```

### Wiring

Connect:

- LED → **D8**
- 220 Ω resistor
- GND

```text
D8 ───► LED ───► 220 Ω ───► GND
```

---

## 5. Run the Python bridge

Install the dependencies:

```bash
pip install -r requirements.txt
```

Run the bridge:

```bash
python pc_bridge.py
```

If multiple serial ports are available:

```bash
python pc_bridge.py --port COM6
```

---

## Expected output

```text
USB: connected on COM6
Requesting credentials from Arduino... (attempt 1)
Cloud: connecting...
Connected
[cloud >>] 'ledState' changed to True (from dashboard)
[serial >>] sent: ledState:1
```

When you press the **Switch** widget in the Arduino Cloud Dashboard, the LED connected to the Arduino Uno turns **ON/OFF** in approximately one second.

---

# Project architecture

```text
Arduino Cloud Dashboard
          │
          ▼
    Arduino Cloud
          ▲
          │
   arduino-iot-cloud
          ▲
          │
      Python Bridge
          ▲
          │
       pyserial
          ▲
          │
     Arduino Uno
```

---

## Final note

This is a personal project created to solve a specific need: connecting an Arduino Uno to Arduino Cloud—and potentially to other cloud platforms—without requiring additional Wi-Fi hardware.

The intention is **not** to suggest that an Arduino Uno plus a Python bridge is the ideal solution for every IoT project. Instead, it provides a practical and lightweight way to make use of an Arduino Uno that might otherwise remain unused.