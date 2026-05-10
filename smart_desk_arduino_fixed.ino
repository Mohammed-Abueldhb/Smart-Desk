/*
 * Smart Desk Monitor — Arduino Nano Controller (FIXED)
 * ----------------------------------------
 * Board: Arduino Nano (ATmega328P)
 *
 * Receives state commands from Python via Serial (9600 baud):
 *   'S' = Studying    → Green LED solid
 *   'D' = Distracted  → Blue LED solid
 *   'P' = Phone use   → Red LED + buzzer beeps
 *   'A' = Absent      → Blue LED slow blink
 *   'Z' = Drowsy      → Red LED + buzzer alarm
 *
 * Hardware:
 *   Pin  3  → Green LED  (+ 220Ω resistor to GND)
 *   Pin  4  → Blue  LED  (+ 220Ω resistor to GND)
 *   Pin  2  → Red   LED  (+ 220Ω resistor to GND)
 *   Pin  9  → Buzzer
 *
 * FIX: Ignores '\n', '\r', spaces that Python serial might send
 *      Sends back confirmation so Python knows Arduino is alive
 */

// ── Pin Definitions ────────────────────────────────────────────────
const int LED_GREEN = 3;
const int LED_BLUE  = 4;
const int LED_RED   = 2;
const int BUZZER    = 9;

// ── State Variables ────────────────────────────────────────────────
char currentState    = 'S';
unsigned long lastMillis  = 0;
unsigned long lastHeartbeat = 0;
bool blinkToggle     = false;

// ── Setup ──────────────────────────────────────────────────────────
void setup() {
  Serial.begin(9600);

  pinMode(LED_GREEN, OUTPUT);
  pinMode(LED_BLUE,  OUTPUT);
  pinMode(LED_RED,   OUTPUT);
  pinMode(BUZZER,    OUTPUT);

  // Boot animation: light each LED individually to verify wiring
  digitalWrite(LED_GREEN, HIGH); delay(600); digitalWrite(LED_GREEN, LOW); delay(100);
  digitalWrite(LED_BLUE,  HIGH); delay(600); digitalWrite(LED_BLUE,  LOW); delay(100);
  digitalWrite(LED_RED,   HIGH); delay(600); digitalWrite(LED_RED,   LOW); delay(100);

  applyState(); // Green LED on (studying)
  Serial.println("READY"); // Tell Python we are ready
}

// ── Main Loop ──────────────────────────────────────────────────────
void loop() {

  // ── Read command from Python ──────────────────────────────────────
  while (Serial.available() > 0) {
    char cmd = Serial.read();

    // ✅ FIX: Skip whitespace/newline characters Python might send
    if (cmd == '\n' || cmd == '\r' || cmd == ' ') continue;

    // ✅ Only accept valid commands
    if (cmd == 'S' || cmd == 'D' || cmd == 'P' || cmd == 'A' || cmd == 'Z') {
      currentState = cmd;
      applyState();
      // Send confirmation back to Python for debugging
      Serial.print("OK:");
      Serial.println(cmd);
    } else {
      // Unknown command — tell Python
      Serial.print("UNKNOWN:");
      Serial.println((int)cmd); // Print ASCII code for debugging
    }
  }

  // ── Handle animated/timed states ─────────────────────────────────
  handleAnimations();

  // ── Heartbeat: send alive signal every 5 seconds ─────────────────
  // This helps Python detect if Arduino disconnected
  unsigned long now = millis();
  if (now - lastHeartbeat >= 5000) {
    lastHeartbeat = now;
    Serial.print("HB:"); // Heartbeat
    Serial.println(currentState);
  }
}

// ── Apply State ────────────────────────────────────────────────────
void applyState() {
  allLedsOff();
  noTone(BUZZER);
  blinkToggle  = false;
  lastMillis   = millis();

  switch (currentState) {

    case 'S': // STUDYING → Green solid
      digitalWrite(LED_GREEN, HIGH);
      break;

    case 'D': // DISTRACTED → Blue solid
      digitalWrite(LED_BLUE, HIGH);
      break;

    case 'P': // PHONE → Red + triple beep
      digitalWrite(LED_RED, HIGH);
      for (int i = 0; i < 3; i++) {
        tone(BUZZER, 1200, 120);
        delay(200);
      }
      noTone(BUZZER);
      break;

    case 'A': // ABSENT → Blue blink (handled in handleAnimations)
      // Start with LED off, blink will handle it
      break;

    case 'Z': // DROWSY → Red + rising alarm
      digitalWrite(LED_RED, HIGH);
      for (int i = 0; i < 4; i++) {
        tone(BUZZER, 800 + i * 200, 150);
        delay(200);
      }
      noTone(BUZZER);
      break;
  }
}

// ── Animations ────────────────────────────────────────────────────
void handleAnimations() {
  unsigned long now = millis();

  switch (currentState) {

    case 'A': // Blue blink 500ms
      if (now - lastMillis >= 500) {
        lastMillis  = now;
        blinkToggle = !blinkToggle;
        digitalWrite(LED_BLUE, blinkToggle ? HIGH : LOW);
      }
      break;

    case 'Z': // Repeat alarm every 3s
      if (now - lastMillis >= 3000) {
        lastMillis = now;
        digitalWrite(LED_RED, LOW);
        delay(80);
        digitalWrite(LED_RED, HIGH);
        tone(BUZZER, 1000, 300);
      }
      break;

    case 'P': // Repeat beep every 5s
      if (now - lastMillis >= 5000) {
        lastMillis = now;
        tone(BUZZER, 1200, 100);
        delay(150);
        tone(BUZZER, 1200, 100);
        noTone(BUZZER);
      }
      break;

    default:
      break;
  }
}

// ── Helpers ────────────────────────────────────────────────────────
void allLedsOn() {
  digitalWrite(LED_GREEN, HIGH);
  digitalWrite(LED_BLUE,  HIGH);
  digitalWrite(LED_RED,   HIGH);
}

void allLedsOff() {
  digitalWrite(LED_GREEN, LOW);
  digitalWrite(LED_BLUE,  LOW);
  digitalWrite(LED_RED,   LOW);
}
