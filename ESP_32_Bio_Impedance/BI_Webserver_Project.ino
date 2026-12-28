#include <WiFi.h>
#include <WebServer.h>

#include "WebPage.h"

#include "Body_Impedence.h"

bool captureEnabled = false;
unsigned long nextSample = 0;


HardwareSerial Mod(2);
BMH_BI bi(Mod, 4);  // EN pin = 4

// SoftAP settings
const char* ap_ssid = "ESP32_RTOS_AP";
const char* ap_password = "12345678";

IPAddress local_ip(192, 168, 4, 1);
IPAddress gateway(192, 168, 4, 1);
IPAddress subnet(255, 255, 255, 0);

// Web server object
WebServer server(80);

// ------------------------------
// Task: WiFi Access Point
// ------------------------------
void WiFi_AP_Task(void *parameter) {
  Serial.println("Starting SoftAP Task...");

  // Configure static IP
  WiFi.softAPConfig(local_ip, gateway, subnet);

  // Start AP
  WiFi.softAP(ap_ssid, ap_password);

  Serial.println("AP Started:");
  Serial.print("SSID: ");
  Serial.println(ap_ssid);
  Serial.print("IP: ");
  Serial.println(WiFi.softAPIP());

  vTaskDelete(NULL);  // Task done
}

// ------------------------------
// Task: HTTP Web Server
// ------------------------------
void WebServer_Task(void *parameter) {
  Serial.println("Starting WebServer Task...");

  // Define webpage route
  server.on("/", handleRoot);

  // Start server
  server.begin();
  Serial.println("Web server started.");

  // Run server loop
  while (1) {
    server.handleClient();
    vTaskDelay(10 / portTICK_PERIOD_MS);
  }
}

// ------------------------------
// Arduino Setup
// ------------------------------
// -------- User parameters (global) --------
float user_height = 0.0f;
float user_weight = 0.0f;
uint8_t user_gender = 0; // 0=male, 1=female (or whatever your code expects)
uint8_t user_age = 0;

void setup() {
  
  Serial.begin(115200);
  bi.begin(38400);

  delay(1000);

  // Create FreeRTOS tasks

  xTaskCreate(
      WiFi_AP_Task,     // Task function
      "WiFi_AP_Task",   // Name
      4096,             // Stack 16384
      NULL,             // Parameter
      1,                // Priority
      NULL              // Handle
  );

  xTaskCreate(
      WebServer_Task,   // Task
      "WebServer_Task",
      8192,
      NULL,
      1,
      NULL
  );
}

// ------------------------------
// Arduino Loop (Not Used)
// ------------------------------
void loop() {

     // 1) Read commands from webpage
     if (Serial.available()) {
        String cmd = Serial.readStringUntil('\n');
        cmd.trim();

        // ---- Receive user parameters ----
        if (cmd.startsWith("SET")) {
            // Expected: SET height,weight,gender,age
            cmd.remove(0, 3);   // remove "SET"
            cmd.trim();

            int p1 = cmd.indexOf(',');
            int p2 = cmd.indexOf(',', p1 + 1);
            int p3 = cmd.indexOf(',', p2 + 1);

            user_height = cmd.substring(0, p1).toFloat();
            user_weight = cmd.substring(p1 + 1, p2).toFloat();
            user_gender = cmd.substring(p2 + 1, p3).toInt();
            user_age    = cmd.substring(p3 + 1).toInt();

            Serial.println("ACK_SET");
        }

        // ---- Start capturing ----
        else if (cmd == "START") {
            captureEnabled = true;
            nextSample = millis();
            Serial.println("ACK_START");
        }

        // ---- Stop capturing ----
        else if (cmd == "STOP") {
            captureEnabled = false;
            Serial.println("ACK_STOP");
        }
    }

    // // 2) If not capturing, do nothing
    if (!captureEnabled) return;

    // 3) Capture every 30ms
    if (millis() >= nextSample) {

        BI_TwoArmsResult r;

        if (bi.measureTwoArms(user_height, user_weight,
                              user_gender, user_age, r))
        {
            // Send output JSON to webpage
            Serial.print("{\"bmi\":");     Serial.print(r.BMI);
            Serial.print(",\"fat\":");     Serial.print(r.fatPct);
            Serial.print(",\"muscle\":");  Serial.print(r.muscleMassKg);
            Serial.print(",\"water\":");   Serial.print(r.waterPct);
            Serial.print(",\"protein\":"); Serial.print(r.proteinPct);
            Serial.print(",\"vfl\":");     Serial.print(r.visceralFatLevel);
            Serial.print(",\"score\":");   Serial.print(r.bodyScore);
            Serial.println("}");
        }

        nextSample = millis() + 30;
    }
}
