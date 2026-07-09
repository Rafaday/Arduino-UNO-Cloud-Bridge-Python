// Arduino Uno - Simple example: dashboard button -> LED
// Uses Arduino Cloud's Device API (Manual Device), which works on the FREE plan.
// The paid "Maker" plan is NOT required for this approach.
//
// This Uno holds its OWN Arduino Cloud credentials. The PC bridge never stores
// them: it asks for them ("GET_CONFIG") every time it connects, uses them only
// for that session, and forgets them when it closes.
//
// Protocol over Serial (9600 baud):
//   PC  -> Uno: "GET_CONFIG\n"
//   Uno -> PC:  "CONFIG:<deviceId>,<secretKey>,<uploadVars>,<controlVars>\n"
//   Uno -> PC:  "potValue:512\n"        (only if you list potValue in UPLOAD_VARIABLES)
//   PC  -> Uno: "ledState:1\n" / "ledState:0\n"  (control variables)
//
// IMPORTANT: these names must match EXACTLY the variable names in your Thing.
//
// Wiring:
//   LED -> D8 (with a series resistor, e.g. 220 ohm)

// ---------------------------------------------------------------------
// FILL IN your own Arduino Cloud credentials here.
// Get these from: Arduino Cloud -> Devices -> Add Device -> "Manual device"
// (NOT the Client ID/Secret from api-keys - those need a paid plan)
// ---------------------------------------------------------------------
const char* ARDUINO_DEVICE_ID  = "YOUR_DEVICE_ID";
const char* ARDUINO_SECRET_KEY = "YOUR_SECRET_KEY";

// Variables the Uno SENDS to the cloud (comma-separated, empty if none).
// Example with a sensor: "potValue"  |  with none for this example: ""
const char* UPLOAD_VARIABLES = "";

// Variables the Uno RECEIVES from the cloud dashboard (comma-separated).
const char* CONTROL_VARIABLES = "ledState";

const int PIN_LED = 8;
const char* LED_VARIABLE_NAME = "ledState";

String inputBuffer = "";

void setup() {
  Serial.begin(9600);
  pinMode(PIN_LED, OUTPUT);
  digitalWrite(PIN_LED, LOW);
}

void loop() {
  while (Serial.available() > 0) {
    char c = Serial.read();
    if (c == '\n') {
      inputBuffer.trim();

      if (inputBuffer == "GET_CONFIG") {
        Serial.print("CONFIG:");
        Serial.print(ARDUINO_DEVICE_ID);
        Serial.print(",");
        Serial.print(ARDUINO_SECRET_KEY);
        Serial.print(",");
        Serial.print(UPLOAD_VARIABLES);
        Serial.print(",");
        Serial.println(CONTROL_VARIABLES);
      } else {
        int separatorIndex = inputBuffer.indexOf(':');
        if (separatorIndex > 0) {
          String variableName = inputBuffer.substring(0, separatorIndex);
          String value = inputBuffer.substring(separatorIndex + 1);
          if (variableName == LED_VARIABLE_NAME) {
            digitalWrite(PIN_LED, (value == "1" || value == "true") ? HIGH : LOW);
          }
          // Add more "if" branches here for other control variables you define
        }
      }
      inputBuffer = "";
    } else {
      inputBuffer += c;
    }
  }
}
