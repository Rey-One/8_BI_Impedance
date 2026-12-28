# 8_BI_Impedance

## Description

8_BI_Impedance is a bioelectrical impedance analysis (BIA) project built around the **BMH05108** body-composition module. It measures body impedance through hand and foot electrodes and turns those readings, together with the subject's age, sex, height, and weight, into body-composition results such as BMI, body fat, muscle mass, body water, and visceral fat.

The repository contains two independent ways to use the module:

- **Python desktop application** (`8_Bi_Python_code/`): connects directly to the BMH05108 module over a serial port and supports both-hands, both-legs, and full 8-electrode (hands + legs) measurement, with Excel and PDF reports.
- **ESP32 firmware** (`ESP_32_Bio_Impedance/`): runs two-arm measurements on an ESP32 and streams results over USB serial, with a built-in Wi-Fi web page.

## Repository layout

```text
8_BI_Impedance/
├── README.md
├── 8_Bi_Python_code/
│   ├── app.py                  # Tkinter desktop application
│   ├── bioimpedance_device.py  # BMH05108 serial protocol driver
│   ├── human_body.jpg          # Body diagram used for electrode status
│   └── requirements.txt        # Python dependencies
└── ESP_32_Bio_Impedance/
    ├── BI_Webserver_Project.ino  # Main sketch: Wi-Fi AP, web server, serial commands
    ├── Body_Impedence.h/.cpp     # BMH_BI driver for the BMH05108 module
    └── WebPage.h/.cpp            # HTML page served by the ESP32
```

## Measurement modes

| Mode | Electrodes used | Frequency | Analysis command | Supported by |
| --- | --- | --- | --- | --- |
| Both Hands | Left and right hand (4 electrodes) | 50 kHz | `0xD2` | Python app, ESP32 firmware |
| Both Legs | Left and right foot (4 electrodes) | 50 kHz | `0xD1` | Python app |
| Hands + Legs | Both hands and both feet (8 electrodes) | 20 kHz and 100 kHz | `0xD3` | Python app |

Each limb has two electrodes: one current electrode and one voltage electrode.

## Python desktop application

### Requirements

- Python 3.9 or later with Tkinter
- BMH05108 module connected to the computer through a serial (USB-to-UART) adapter
- Dependencies listed in `8_Bi_Python_code/requirements.txt`: `pyserial`, `fpdf2`, and `openpyxl` (`fpdf2` also installs Pillow, which the app uses to load the body image)

### Setup

```bash
cd 8_Bi_Python_code
pip install -r requirements.txt
python app.py
```

Keep `human_body.jpg` in the same folder as `app.py`.

### Usage

1. Connect the BMH05108 module to the computer.
2. Select the serial port and click **Connect**. The app opens the port at 38400 baud.
3. Choose a connection mode: **Both Hands**, **Both Legs**, or **Hands + Legs**.
4. Place the required electrodes. The body diagram marks each required limb green when in contact and red when contact is missing. Status is polled about every 700 ms while idle.
5. Enter the subject's name, sex, age, weight, and height, and choose a duration of 1, 2, or 5 minutes.
6. Click **Start Measurement**. If required electrodes are not in contact, the app asks for confirmation before starting.
7. Wait for the session to finish or click **Stop**, then export the results.

Accepted input ranges:

| Field | Range |
| --- | --- |
| Age | 6–99 years |
| Weight | 10–200 kg |
| Height | 90–220 cm |

During a session, the app measures continuously and updates the live results on every successful reading. One reading is added to the results table every 5 seconds. When the session ends, the app offers to save an Excel report. **Reset** clears the subject details and recorded readings.

### Reported metrics

- Weight, BMI, and ideal weight
- Body fat percentage and body fat mass
- Muscle mass, muscle rate, skeletal muscle mass, bone mass, and lean body mass
- Body water percentage and protein percentage
- Visceral fat level, subcutaneous fat mass, and subcutaneous fat rate
- Basal metabolic rate (BMR), physical age, body score, and body type
- Exercise calories (kcal per 30 minutes) for walking, golf, croquet, tennis/cycling/basketball, squash/taekwondo, hiking, swimming/jogging, and badminton/table tennis

### Exports

- **Export Excel** creates an `.xlsx` workbook with a **Summary** sheet (subject details and the latest reading) and a **Measurements** sheet (the full log).
- **Export PDF** creates a PDF report with the subject details and every logged reading.

Files are named `<Name>-Bio-Impedance-Report.<ext>` by default.

### Using the driver from your own code

`bioimpedance_device.py` can be imported directly:

```python
from bioimpedance_device import BMH_BI, GENDER_MALE, MeasurementMode

device = BMH_BI(port="COM3")
device.begin(38400)

print(device.query_electrode_status())
result = device.measure(MeasurementMode.HANDS_AND_LEGS, 170, 70, GENDER_MALE, 35)
if result:
    print(result.to_ui_dict())

device.close()
```

In Hands + Legs mode, the returned `MeasurementResult` also holds segmental impedance at 20 kHz and 100 kHz (`z20`, `z100`) and per-segment fat percentage and muscle mass for the right hand, left hand, trunk, right foot, and left foot. These segmental values are available in the driver only and are not shown in the desktop app or its exports.

Running `python bioimpedance_device.py [PORT]` performs a 5-second Both Hands test capture with sample subject data and prints each result as JSON.

## ESP32 firmware

### Hardware connections

| Signal | ESP32 pin |
| --- | --- |
| BMH05108 UART | UART2 (`HardwareSerial(2)`), default pins, 38400 baud |
| BMH05108 enable (EN) | GPIO 4, driven high at startup |
| Host serial | USB serial, 115200 baud |

### Flashing

Open `ESP_32_Bio_Impedance/BI_Webserver_Project.ino` in the Arduino IDE with the ESP32 board package installed. Arduino IDE expects the sketch folder to have the same name as the `.ino` file, so rename the folder or the `.ino` file to match if prompted. Keep all `.h` and `.cpp` files in the same folder.

### Serial commands

Send newline-terminated commands over USB serial at 115200 baud:

| Command | Response | Effect |
| --- | --- | --- |
| `SET height,weight,gender,age` | `ACK_SET` | Stores subject data (height in cm, weight in kg) |
| `START` | `ACK_START` | Starts continuous two-arm measurement |
| `STOP` | `ACK_STOP` | Stops measurement |

Example: `SET 170,70,1,35`

While capturing, the firmware prints one JSON line per successful measurement:

```json
{"bmi":22.10,"fat":18.20,"muscle":30.40,"water":55.00,"protein":16.00,"vfl":9,"score":78}
```

The `gender` value is passed unchanged to the module. The Python driver uses the BMH protocol convention `0` = female and `1` = male.

### Web page

On boot, the ESP32 starts a Wi-Fi access point and serves a page at `/`:

- SSID: `ESP32_RTOS_AP`
- Password: `12345678`
- URL: `http://192.168.4.1`

The page uses the Web Serial API (Chrome or Edge) to read the JSON stream from the ESP32's USB serial port for 5 minutes, logs a row every 5 seconds, and then downloads `Bio-Impedance-Report.pdf`.

Limitations of the current web page:

- The page only reads from the serial port. `SET` and `START` must be sent to the ESP32 separately before using it, and the form fields are used only in the PDF header.
- Browsers allow Web Serial only in a secure context (HTTPS or localhost), so opening the page from `http://192.168.4.1` may block serial access.
- PDF generation loads jsPDF from a CDN, which requires internet access.

## Module protocol overview

Both implementations talk to the BMH05108 at 38400 baud using binary frames:

- Command frames start with `0x55`; response frames start with `0xAA`.
- Byte 1 is the total frame length, byte 2 is the command, and the last byte is a checksum (`(-sum) & 0xFF`).
- Multi-byte values are little-endian.

| Command | Purpose |
| --- | --- |
| `0xB0` | Select measurement mode and frequency, or stop |
| `0xB1` | Query raw impedance (and phase in 4-electrode modes) |
| `0xB2` | Query electrode contact status (Python only) |
| `0xD1` / `0xD2` | Body-composition analysis for both legs / both hands |
| `0xD3` | 8-electrode body-composition analysis (Python only) |

## Troubleshooting

- **Port cannot be opened:** close any other program using the port, such as the Arduino Serial Monitor or PuTTY.
- **No readings during measurement:** check that the electrodes are in contact and that the module is enabled and wired to the correct UART pins.
- **Missing export package:** install dependencies with `pip install -r requirements.txt`.
