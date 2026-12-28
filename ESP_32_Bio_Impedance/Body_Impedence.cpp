#include "Body_Impedence.h"

// ----------------------------------------------------
// Constructor
// ----------------------------------------------------
BMH_BI::BMH_BI(HardwareSerial &s, int enPin)
: mod(s), pinEN(enPin) {}

// ----------------------------------------------------
void BMH_BI::begin(unsigned long baud) {
    pinMode(pinEN, OUTPUT);
    digitalWrite(pinEN, HIGH);
    delay(20);
    mod.begin(baud);
}

// ----------------------------------------------------
uint8_t BMH_BI::checksum(const uint8_t *buf, size_t nWithout) {
    uint32_t s = 0;
    for (size_t i = 0; i < nWithout; ++i) s += buf[i];
    return (uint8_t)(~s + 1);
}

// ----------------------------------------------------
void BMH_BI::sendPkt(const uint8_t *data_wo_chk, size_t n) {
    uint8_t tmp[64];
    memcpy(tmp, data_wo_chk, n);
    tmp[n] = checksum(tmp, n);
    mod.write(tmp, n + 1);
    mod.flush();
}

// ----------------------------------------------------
uint16_t BMH_BI::rdU16(const uint8_t *p) {
    return (uint16_t)p[0] | ((uint16_t)p[1] << 8);
}

uint32_t BMH_BI::rdU32(const uint8_t *p) {
    return (uint32_t)p[0]
         | ((uint32_t)p[1] << 8)
         | ((uint32_t)p[2] << 16)
         | ((uint32_t)p[3] << 24);
}

// ----------------------------------------------------
// Frame reader (AA len ... chk)
// ----------------------------------------------------
bool BMH_BI::readFrame(uint8_t *out, size_t maxLen, size_t &outLen, uint32_t timeout) {
    unsigned long t0 = millis();
    enum { HUNT, LEN, PAY } st = HUNT;
    uint8_t len = 0;
    size_t idx = 0;

    while (millis() - t0 < timeout) {
        if (!mod.available()) { delay(1); continue; }
        uint8_t b = mod.read();

        if (st == HUNT) {
            if (b == 0xAA) {
                out[0] = b;
                idx = 1;
                st = LEN;
            }
        }
        else if (st == LEN) {
            len = b;
            if (len < 3 || len > maxLen) { st = HUNT; continue; }
            out[1] = b;
            idx = 2;
            st = PAY;
        }
        else {
            out[idx++] = b;
            if (idx >= len) {
                outLen = idx;
                uint8_t c = checksum(out, outLen - 1);
                return (c == out[outLen - 1]);
            }
        }
    }
    return false;
}

// ----------------------------------------------------
// Commands
// ----------------------------------------------------
void BMH_BI::cmdTwoArmsMode() {
    const uint8_t pkt[] = {0x55,0x06,0xB0,0x03,0x05};
    sendPkt(pkt, sizeof(pkt));
}

void BMH_BI::cmdStop() {
    const uint8_t pkt[] = {0x55,0x06,0xB0,0x00,0x00};
    sendPkt(pkt, sizeof(pkt));
}

void BMH_BI::cmdQueryZ50k() {
    const uint8_t pkt[] = {0x55,0x05,0xB1,0x51};
    sendPkt(pkt, sizeof(pkt));
}

void BMH_BI::cmdRunD2(uint8_t gender, uint8_t ut, uint8_t hcm,
                      uint8_t age, uint16_t w01kg, uint16_t Zohm)
{
    uint8_t pkt[12] = {
        0x55,0x0C,0xD2,
        gender, ut, hcm, age,
        (uint8_t)(w01kg & 0xFF), (uint8_t)(w01kg >> 8),
        (uint8_t)(Zohm   & 0xFF), (uint8_t)(Zohm   >> 8)
    };
    sendPkt(pkt, sizeof(pkt));
}

// ----------------------------------------------------
// Parse B1  (4-electrode, 50kHz raw)
// ----------------------------------------------------
bool BMH_BI::parseB1(const uint8_t *f, size_t n, uint32_t &Zohm, float &phase) {
    if (n != 0x0D) return false;
    if (f[2] != 0xB1) return false;
    uint8_t state = f[4];
    uint8_t type  = f[5];
    if (state != 0x03) return false;   // success
    if (type  != 0x01) return false;   // raw

    int16_t ph10 = (int16_t)rdU16(&f[6]);
    phase = ph10 / 10.0f;
    Zohm  = rdU32(&f[8]);
    return true;
}

// ----------------------------------------------------
// Parse D2 (full TwoArms output)
// ----------------------------------------------------
bool BMH_BI::parseD2(const uint8_t *f, size_t n, BI_TwoArmsResult &o) {
    if (n != 0x56) return false;
    if (f[2] != 0xD2) return false;
    if (f[4] != 0x00) return false;   // error byte

    auto u8  = [&](int i)->uint8_t   { return f[i]; };
    auto u16 = [&](int i)->uint16_t { return rdU16(&f[i]); };

    o.ok = true;
    o.fatMassKg      = u16(5)/10.0f;
    o.fatPct         = u16(7)/10.0f;
    o.BMI            = u16(16)/10.0f;
    o.lbmKg          = u16(27)/10.0f;
    o.subcutaneousFatMassKg = u16(29)/10.0f;
    o.subcutaneousFatPct    = u16(31)/10.0f;
    o.bodyScore      = u8(36);
    o.bodyTypeCode   = u8(37);
    o.boneMassKg     = u8(38)/10.0f;
    o.idealWeightKg  = u16(41)/10.0f;
    o.waterPct       = u16(43)/10.0f;
    o.visceralFatLevel= u8(49);
    o.skeletalMuscleKg = u16(52)/10.0f;
    o.proteinPct     = u16(57)/10.0f;
    o.muscleRatePct  = u16(61)/10.0f;
    o.muscleMassKg   = u16(63)/10.0f;

    o.kcal_walk   = u16(69);
    o.kcal_golf   = u16(71);
    o.kcal_croquet= u16(73);
    o.kcal_tcb    = u16(75);
    o.kcal_sbtf   = u16(77);
    o.kcal_hike   = u16(79);
    o.kcal_cardio = u16(81);
    o.kcal_bt     = u16(83);

    return true;
}

// ----------------------------------------------------
// High-level measurement
// ----------------------------------------------------
bool BMH_BI::measureTwoArms(float height_cm, float weight_kg,
                            uint8_t gender, uint8_t age,
                            BI_TwoArmsResult &out)
{
    out.ok = false;

    // 1) Enter mode
    cmdTwoArmsMode();
    uint8_t frm[128]; size_t n=0;
    readFrame(frm, sizeof(frm), n, 400);

    // 2) Poll Z
    uint32_t Z=0; float phase=0;
    unsigned long t0 = millis();
    while (millis() - t0 < 5000) {
        delay(120);
        cmdQueryZ50k();
        if (readFrame(frm, sizeof(frm), n, 300)) {
            if (parseB1(frm, n, Z, phase)) break;
        }
    }
    if (Z == 0) return false;

    // 3) Run D2
    uint8_t Hcm = (uint8_t)roundf(height_cm);
    uint16_t W01 = (uint16_t)roundf(weight_kg * 10.0f);
    uint16_t Z16 = (Z > 0xFFFF) ? 0xFFFF : (uint16_t)Z;

    cmdRunD2(gender, 0, Hcm, age, W01, Z16);

    // 4) Read D2 result
    if (!readFrame(frm, sizeof(frm), n, 800)) return false;
    if (!parseD2(frm, n, out)) return false;

    return true;
}
