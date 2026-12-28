#ifndef BODYIMPEDENCE_H
#define BODYIMPEDENCE_H

#include <Arduino.h>

// -----------------------------------------
// Struct of parsed TwoArms (D2) results
// -----------------------------------------
struct BI_TwoArmsResult {
    bool   ok;
    float  BMI;
    float  fatPct;
    float  fatMassKg;
    float  lbmKg;
    float  skeletalMuscleKg;
    float  muscleRatePct;
    float  muscleMassKg;
    float  waterPct;
    float  proteinPct;
    float  subcutaneousFatPct;
    float  subcutaneousFatMassKg;
    float  boneMassKg;
    int    visceralFatLevel;
    float  idealWeightKg;
    int    bodyScore;
    int    bodyTypeCode;
    // activity calories (per 30 min)
    int    kcal_walk, kcal_golf, kcal_croquet;
    int    kcal_tcb, kcal_sbtf, kcal_hike, kcal_cardio, kcal_bt;
};

// -----------------------------------------
// BMH05108 Library class
// -----------------------------------------
class BMH_BI {
public:
    BMH_BI(HardwareSerial &serial, int pinEN);

    void begin(unsigned long baud = 38400);

    // ---- Commands ----
    void cmdTwoArmsMode();     // B0 -> two-arms @50kHz
    void cmdStop();            // stop test
    void cmdQueryZ50k();       // B1 -> query raw 50k
    void cmdRunD2(uint8_t gender, uint8_t usertype, uint8_t height_cm,
                  uint8_t age, uint16_t weight01kg, uint16_t Zohm);

    // ---- High-level API ----
    bool measureTwoArms(float height_cm, float weight_kg,
                        uint8_t gender, uint8_t age,
                        BI_TwoArmsResult &out);

    // ---- Low-level frame reader ----
    bool readFrame(uint8_t *out, size_t maxLen, size_t &outLen, uint32_t timeoutMs);

private:
    HardwareSerial &mod;
    int pinEN;

    uint8_t checksum(const uint8_t *buf, size_t nWithout);
    void sendPkt(const uint8_t *data_wo_chk, size_t n);
    uint16_t rdU16(const uint8_t *p);
    uint32_t rdU32(const uint8_t *p);

    bool parseB1(const uint8_t *frm, size_t n, uint32_t &Zohm, float &phase);
    bool parseD2(const uint8_t *frm, size_t n, BI_TwoArmsResult &out);

};

#endif
