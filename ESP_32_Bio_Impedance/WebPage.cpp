#include <Arduino.h>
#include <WebServer.h>
#include "WebPage.h"



extern WebServer server;  // <- declare server from main file

// ------------------------------
// HTML Page Handler
// ------------------------------
/*
void handleRoot() {
  const char html[] PROGMEM = R"rawliteral(

<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>Bio-Impedance Calculator</title>

<script src="https://cdnjs.cloudflare.com/ajax/libs/jspdf/2.5.1/jspdf.umd.min.js"></script>
<style>
    body {
        background: #f6f8fb;
        font-family: "Segoe UI", Arial, sans-serif;
        margin: 0;
        padding: 0;
    }

    .container {
        max-width: 650px;
        background: #fff;
        margin: 40px auto;
        padding: 30px;
        border-radius: 10px;
        box-shadow: 0px 6px 20px rgba(0,0,0,0.1);
    }

    h2 {
        text-align: center;
        color: #333;
        font-size: 28px;
        margin-bottom: 25px;
        text-shadow: 0 0 4px rgba(255,180,0,0.5);
    }

    .input-group {
        margin-bottom: 18px;
    }

    label {
        font-weight: 600;
        margin-bottom: 6px;
        display: block;
        color: #444;
    }

    input, select {
        width: 100%;
        padding: 12px;
        border-radius: 6px;
        border: 1px solid #ccc;
        font-size: 16px;
    }

    button {
        width: 100%;
        padding: 14px;
        background: linear-gradient(45deg, #ffb300, #ff8800);
        border: none;
        border-radius: 8px;
        color: #fff;
        font-size: 18px;
        cursor: pointer;
        font-weight: 700;
        margin-top: 10px;
        transition: 0.3s;
    }

    button:hover {
        background: linear-gradient(45deg, #ff8c00, #ff6a00);
    }
</style>
<style>
body { background:#f6f8fb; font-family:"Segoe UI",Arial; }
.container { max-width:650px; margin:40px auto; background:#fff; padding:30px;
             border-radius:10px; box-shadow:0 6px 20px rgba(0,0,0,0.1); }
h2 { text-align:center; }
.progress-container { margin-top:20px; }
.progress-bar { height:20px; background:linear-gradient(45deg,#ffa500,#ff8800);
                width:0%; border-radius:6px; transition:0.1s; }
</style>
</head>
<body>

<div class="container">
<h2>Bio-Impedance Calculator</h2>

<label>Name</label><input id="name"><br><br>
<label>Sex</label>
<select id="sex"><option>Male</option><option>Female</option></select><br><br>
<label>Age</label><input type="number" id="age"><br><br>
<label>Weight (kg)</label><input type="number" id="weight"><br><br>
<label>Height (cm)</label><input type="number" id="height"><br><br>

<button onclick="startMeasurement()">Start Measurement</button>

<div class="progress-container">
    <div id="pg" class="progress-bar"></div>
</div>

</div>

<script>
let port;
let reader;
let measurements = [];
let durationMs = 5 * 60 * 1000;   // 5 minutes
let intervalMs = 30;              // every 30ms

async function startMeasurement() {
    measurements = [];

    // Ask user to select serial port
    port = await navigator.serial.requestPort();
    await port.open({ baudRate: 115200 });

    const decoder = new TextDecoderStream();
    port.readable.pipeTo(decoder.writable);
    reader = decoder.readable.getReader();

    let endTime = Date.now() + durationMs;
    let nextSample = Date.now();

    updateProgress(0);

    // Loop until 5 minutes reached
    while (Date.now() < endTime) {

        // Read ESP32 JSON line
        const { value, done } = await reader.read();
        if (done) break;
        if (!value) continue;

        // JSON expected: {"bmi":..,"fat":..,"muscle":..,"water":..,"protein":..,"vfl":..,"score":..}
        try {
            let data = JSON.parse(value.trim());
            measurements.push(data);
        } catch(e) {}

        // Progress update
        let progress = ((Date.now() - (endTime - durationMs)) / durationMs) * 100;
        updateProgress(progress);
    }

    updateProgress(100);
    await generatePDF();
}

function updateProgress(v) {
    document.getElementById("pg").style.width = v + "%";
}

async function generatePDF() {
    const { jsPDF } = window.jspdf;
    const pdf = new jsPDF();

    let name = document.getElementById("name").value;
    let sex = document.getElementById("sex").value;
    let age = document.getElementById("age").value;
    let weight = document.getElementById("weight").value;
    let height = document.getElementById("height").value;

    pdf.setFontSize(18);
    pdf.text("Bio-Impedance Report", 60, 15);

    pdf.setFontSize(12);
    pdf.text(`Name: ${name}`, 15, 40);
    pdf.text(`Sex: ${sex}`, 15, 48);
    pdf.text(`Age: ${age}`, 15, 56);
    pdf.text(`Weight: ${weight} kg`, 15, 64);
    pdf.text(`Height: ${height} cm`, 15, 72);

    pdf.setFontSize(14);
    pdf.text("5-Minute Measurement Log", 15, 90);

    let y = 100;
    measurements.forEach((m, i) => {
        if (y > 280) { pdf.addPage(); y = 20; }
        pdf.setFontSize(10);
        pdf.text(
            `#${i+1}  BMI:${m.bmi}  Fat%:${m.fat}  Muscle:${m.muscle}kg  Water:${m.water}%  `
            + `Protein:${m.protein}%  VFL:${m.vfl}  Score:${m.score}`,
            10, y
        );
        y += 6;
    });

    pdf.save("Bio-Impedance-Report.pdf");
}
</script>
</body>
</html>

)rawliteral";

  server.send(200, "text/html", html);
}


*/

void handleRoot() {
  const char html[] PROGMEM = R"rawliteral(

<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width,initial-scale=1.0" />
<title>Bio-Impedance Calculator</title>

<script src="https://cdnjs.cloudflare.com/ajax/libs/jspdf/2.5.1/jspdf.umd.min.js"></script>

<style>
  body {
    background: #f6f8fb;
    font-family: "Segoe UI", Arial, sans-serif;
    margin: 0;
    padding: 0;
  }
  .container {
    max-width: 650px;
    background: #fff;
    margin: 40px auto;
    padding: 30px;
    border-radius: 10px;
    box-shadow: 0px 6px 20px rgba(0,0,0,0.1);
  }
  h2 {
    text-align: center;
    color: #333;
    font-size: 28px;
    margin-bottom: 25px;
    text-shadow: 0 0 4px rgba(255,180,0,0.5);
  }
  label {
    font-weight: 600;
    margin-bottom: 6px;
    display: block;
    color: #444;
  }
  input, select {
    width: 100%;
    padding: 12px;
    border-radius: 6px;
    border: 1px solid #ccc;
    font-size: 16px;
    box-sizing: border-box;
  }
  button {
    width: 100%;
    padding: 14px;
    background: linear-gradient(45deg, #ffb300, #ff8800);
    border: none;
    border-radius: 8px;
    color: #fff;
    font-size: 18px;
    cursor: pointer;
    font-weight: 700;
    margin-top: 10px;
    transition: 0.3s;
  }
  button:hover {
    background: linear-gradient(45deg, #ff8c00, #ff6a00);
  }
  .progress-container {
    margin-top: 20px;
    background: #eee;
    border-radius: 6px;
    overflow: hidden;
  }
  .progress-bar {
    height: 20px;
    background: linear-gradient(45deg, #ffa500, #ff8800);
    width: 0%;
    border-radius: 6px;
    transition: 0.1s;
  }
  .livebox {
    margin-top: 15px;
    background: #f6f8fb;
    padding: 10px;
    border-radius: 8px;
    white-space: pre-wrap;
    border: 1px solid #eee;
  }
  .tablewrap {
    margin-top: 15px;
    max-height: 220px;
    overflow: auto;
    border: 1px solid #eee;
    border-radius: 8px;
  }
  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
  }
  thead th {
    position: sticky;
    top: 0;
    background: #fff;
    text-align: left;
    padding: 8px;
    border-bottom: 1px solid #eee;
  }
  tbody td {
    padding: 8px;
    border-bottom: 1px solid #f1f1f1;
  }
</style>
</head>

<body>
<div class="container">
  <h2>Bio-Impedance Calculator</h2>

  <label>Name</label>
  <input id="name" />

  <br><br>

  <label>Sex</label>
  <select id="sex">
    <option>Male</option>
    <option>Female</option>
  </select>

  <br><br>

  <label>Age</label>
  <input type="number" id="age" />

  <br><br>

  <label>Weight (kg)</label>
  <input type="number" id="weight" />

  <br><br>

  <label>Height (cm)</label>
  <input type="number" id="height" />

  <button onclick="startMeasurement()">Start Measurement</button>

  <div class="progress-container">
    <div id="pg" class="progress-bar"></div>
  </div>

  <pre id="live" class="livebox">Press Start Measurement…</pre>

  <div class="tablewrap">
    <table id="log">
      <thead>
        <tr>
          <th>Time</th>
          <th>BMI</th>
          <th>Fat%</th>
          <th>Muscle</th>
          <th>Water%</th>
          <th>Protein%</th>
          <th>VFL</th>
          <th>Score</th>
        </tr>
      </thead>
      <tbody></tbody>
    </table>
  </div>
</div>

<script>
let port;
let reader;

let measurements = [];
let durationMs = 5 * 60 * 1000;   // 5 minutes total measurement
const printEveryMs = 5000;        // show/print one row every 5 seconds

function updateProgress(v) {
  document.getElementById("pg").style.width = Math.min(100, Math.max(0, v)) + "%";
}

function setLiveText(text) {
  document.getElementById("live").textContent = text;
}

function appendRow(m) {
  const tbody = document.querySelector("#log tbody");
  const tr = document.createElement("tr");

  const t = new Date(m._ts).toLocaleTimeString();
  const cells = [
    t,
    m.bmi ?? "",
    m.fat ?? "",
    m.muscle ?? "",
    m.water ?? "",
    m.protein ?? "",
    m.vfl ?? "",
    m.score ?? ""
  ];

  cells.forEach(val => {
    const td = document.createElement("td");
    td.textContent = String(val);
    tr.appendChild(td);
  });

  tbody.appendChild(tr);
  tbody.parentElement.scrollTop = tbody.parentElement.scrollHeight;
}

// Read serial stream and yield complete lines separated by '\n'
async function* readLines(textReader) {
  let buffer = "";
  while (true) {
    const { value, done } = await textReader.read();
    if (done) break;
    if (!value) continue;

    buffer += value;

    let idx;
    while ((idx = buffer.indexOf("\n")) >= 0) {
      const line = buffer.slice(0, idx).trim();
      buffer = buffer.slice(idx + 1);
      if (line) yield line;
    }
  }
}

async function startMeasurement() {
  measurements = [];
  document.querySelector("#log tbody").innerHTML = "";
  setLiveText("Connecting to device...");

  // Request serial port (Chrome/Edge only)
  port = await navigator.serial.requestPort();
  await port.open({ baudRate: 115200 });

  // Convert bytes -> text
  const decoder = new TextDecoderStream();
  port.readable.pipeTo(decoder.writable);
  reader = decoder.readable.getReader();

  const startTime = Date.now();
  const endTime = startTime + durationMs;

  let lastPrintedAt = 0;
  let lastData = null;

  updateProgress(0);
  setLiveText("Measuring... (updates every 5 seconds)");

  try {
    for await (const line of readLines(reader)) {
      const now = Date.now();
      if (now >= endTime) break;

      // ESP32 should send 1 JSON per line (Serial.println)
      // Example: {"bmi":22.1,"fat":18.2,"muscle":30.4,"water":55,"protein":16,"vfl":9,"score":78}
      try {
        const data = JSON.parse(line);
        data._ts = now;
        measurements.push(data);
        lastData = data;
      } catch (e) {
        // ignore non-JSON lines
      }

      // Update UI every 5 seconds (not every packet)
      if (lastData && (now - lastPrintedAt >= printEveryMs)) {
        lastPrintedAt = now;

        setLiveText(
          `Latest @ ${new Date(lastData._ts).toLocaleTimeString()}\n` +
          JSON.stringify(lastData, null, 2)
        );
        appendRow(lastData);
      }

      // Progress bar
      const progress = ((now - startTime) / durationMs) * 100;
      updateProgress(progress);
    }
  } finally {
    updateProgress(100);
    try { reader.releaseLock(); } catch(e) {}
    try { await port.close(); } catch(e) {}
  }

  await generatePDF();
}

async function generatePDF() {
  const { jsPDF } = window.jspdf;
  const pdf = new jsPDF();

  const name = document.getElementById("name").value || "";
  const sex = document.getElementById("sex").value || "";
  const age = document.getElementById("age").value || "";
  const weight = document.getElementById("weight").value || "";
  const height = document.getElementById("height").value || "";

  pdf.setFontSize(18);
  pdf.text("Bio-Impedance Report", 60, 15);

  pdf.setFontSize(12);
  pdf.text(`Name: ${name}`, 15, 40);
  pdf.text(`Sex: ${sex}`, 15, 48);
  pdf.text(`Age: ${age}`, 15, 56);
  pdf.text(`Weight: ${weight} kg`, 15, 64);
  pdf.text(`Height: ${height} cm`, 15, 72);

  pdf.setFontSize(14);
  pdf.text("Measurement Log", 15, 90);

  pdf.setFontSize(10);
  pdf.text("Time   BMI   Fat%   Muscle   Water%   Protein%   VFL   Score", 15, 98);

  let y = 106;

  // Print ALL received JSON records (may be many). If too many, PDF will be large.
  // If you want only the 5-second samples, we can store those separately.
  measurements.forEach((m) => {
    if (y > 280) { pdf.addPage(); y = 20; }
    const t = m._ts ? new Date(m._ts).toLocaleTimeString() : "";
    const line =
      `${t}   ${m.bmi ?? ""}   ${m.fat ?? ""}   ${m.muscle ?? ""}   ${m.water ?? ""}   ${m.protein ?? ""}   ${m.vfl ?? ""}   ${m.score ?? ""}`;
    pdf.text(line, 15, y);
    y += 6;
  });

  pdf.save("Bio-Impedance-Report.pdf");
}
</script>
</body>
</html>

)rawliteral";

  server.send(200, "text/html", html);
  
}
