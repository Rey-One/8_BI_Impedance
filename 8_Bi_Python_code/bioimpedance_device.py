from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Optional, Union

import serial
from serial.tools import list_ports


# Official BMH protocol: gender 0 = female, 1 = male.
GENDER_FEMALE = 0
GENDER_MALE = 1

MODE_STOP = 0x00
MODE_EIGHT_SINGLE = 0x01
MODE_TWO_LEGS = 0x02
MODE_TWO_ARMS = 0x03

FREQ_20KHZ = 0x03
FREQ_50KHZ = 0x05
FREQ_100KHZ = 0x06

B1_RAW = 0x01
B1_READY = 0x03


def auto_select_serial_port(preferred_port: Optional[str] = None) -> str:
    if preferred_port:
        return preferred_port

    ports = [p.device for p in list_ports.comports()]
    if not ports:
        raise RuntimeError("No serial ports detected. Connect the device or pass a COM port explicitly.")
    return ports[0]


def list_serial_ports() -> list[str]:
    return [p.device for p in list_ports.comports()]


def explain_serial_error(port_name: str, exc: Exception) -> str:
    msg = str(exc)
    if "PermissionError" in msg or "Access is denied" in msg or "could not open port" in msg.lower():
        ports = list_serial_ports()
        detail = f"Available ports: {ports}" if ports else "No serial ports are currently visible."
        return (
            f"Windows blocked access to {port_name}. This usually means another program is already using it "
            f"(for example Arduino IDE Serial Monitor, PuTTY, another Python script, or a device driver session).\n"
            f"{detail}\n"
            f"Close the other app or use a different port, then retry."
        )
    return msg


BODY_TYPE_NAMES = {
    0x01: "Thin",
    0x02: "Lean muscular",
    0x03: "Muscular",
    0x04: "Bloated obesity",
    0x05: "Fat muscular",
    0x06: "Muscular fat",
    0x07: "Not athletic",
    0x08: "Standard",
    0x09: "Standard muscle",
}


class MeasurementMode(str, Enum):
    TWO_ARMS = "both_hands"
    TWO_LEGS = "both_legs"
    HANDS_AND_LEGS = "hands_and_legs"

    @property
    def label(self) -> str:
        return {
            MeasurementMode.TWO_ARMS: "Both Hands",
            MeasurementMode.TWO_LEGS: "Both Legs",
            MeasurementMode.HANDS_AND_LEGS: "Hands + Legs",
        }[self]


@dataclass
class ElectrodeStatus:
    """B2 electrode contact. Protocol bit=1 means that pad did not detect a person."""

    raw: int = 0xFF
    left_foot_current: bool = False
    right_foot_current: bool = False
    left_foot_voltage: bool = False
    right_foot_voltage: bool = False
    left_hand_current: bool = False
    right_hand_current: bool = False
    left_hand_voltage: bool = False
    right_hand_voltage: bool = False

    @classmethod
    def from_byte(cls, status: int) -> "ElectrodeStatus":
        return cls(
            raw=status & 0xFF,
            left_foot_current=not bool(status & 0x01),
            right_foot_current=not bool(status & 0x02),
            left_foot_voltage=not bool(status & 0x04),
            right_foot_voltage=not bool(status & 0x08),
            left_hand_current=not bool(status & 0x10),
            right_hand_current=not bool(status & 0x20),
            left_hand_voltage=not bool(status & 0x40),
            right_hand_voltage=not bool(status & 0x80),
        )

    @property
    def left_hand(self) -> bool:
        return self.left_hand_current and self.left_hand_voltage

    @property
    def right_hand(self) -> bool:
        return self.right_hand_current and self.right_hand_voltage

    @property
    def left_foot(self) -> bool:
        return self.left_foot_current and self.left_foot_voltage

    @property
    def right_foot(self) -> bool:
        return self.right_foot_current and self.right_foot_voltage

    @property
    def both_hands(self) -> bool:
        return self.left_hand and self.right_hand

    @property
    def both_feet(self) -> bool:
        return self.left_foot and self.right_foot

    @property
    def all_limbs(self) -> bool:
        return self.both_hands and self.both_feet

    def ready_for(self, mode: MeasurementMode) -> bool:
        if mode == MeasurementMode.TWO_ARMS:
            return self.both_hands
        if mode == MeasurementMode.TWO_LEGS:
            return self.both_feet
        return self.all_limbs

    def missing_for(self, mode: MeasurementMode) -> list[str]:
        needed = {
            MeasurementMode.TWO_ARMS: ("Left Hand", "Right Hand"),
            MeasurementMode.TWO_LEGS: ("Left Foot", "Right Foot"),
            MeasurementMode.HANDS_AND_LEGS: ("Left Hand", "Right Hand", "Left Foot", "Right Foot"),
        }[mode]
        connected = {
            "Left Hand": self.left_hand,
            "Right Hand": self.right_hand,
            "Left Foot": self.left_foot,
            "Right Foot": self.right_foot,
        }
        return [name for name in needed if not connected[name]]


@dataclass
class SegmentalImpedance:
    right_hand_ohm: float = 0.0
    left_hand_ohm: float = 0.0
    trunk_ohm: float = 0.0
    right_foot_ohm: float = 0.0
    left_foot_ohm: float = 0.0

    def as_01ohm(self) -> tuple[int, int, int, int, int]:
        def clamp(value: float) -> int:
            return max(0, min(0xFFFF, int(round(value * 10.0))))

        return (
            clamp(self.right_hand_ohm),
            clamp(self.left_hand_ohm),
            clamp(self.trunk_ohm),
            clamp(self.right_foot_ohm),
            clamp(self.left_foot_ohm),
        )


@dataclass
class BI_TwoArmsResult:
    ok: bool = False
    BMI: float = 0.0
    fatPct: float = 0.0
    fatMassKg: float = 0.0
    lbmKg: float = 0.0
    skeletalMuscleKg: float = 0.0
    muscleRatePct: float = 0.0
    muscleMassKg: float = 0.0
    waterPct: float = 0.0
    proteinPct: float = 0.0
    subcutaneousFatPct: float = 0.0
    subcutaneousFatMassKg: float = 0.0
    boneMassKg: float = 0.0
    visceralFatLevel: int = 0
    idealWeightKg: float = 0.0
    bodyScore: int = 0
    bodyTypeCode: int = 0
    kcal_walk: int = 0
    kcal_golf: int = 0
    kcal_croquet: int = 0
    kcal_tcb: int = 0
    kcal_sbtf: int = 0
    kcal_hike: int = 0
    kcal_cardio: int = 0
    kcal_bt: int = 0
    bmrKcal: int = 0
    bodyAge: int = 0
    weightKg: float = 0.0

    def to_json(self) -> str:
        return json.dumps(self.to_ui_dict())

    def body_type_label(self) -> str:
        return BODY_TYPE_NAMES.get(self.bodyTypeCode, "")

    def exercise_summary(self) -> str:
        parts = (
            f"Walk {self.kcal_walk}",
            f"Golf {self.kcal_golf}",
            f"Croquet {self.kcal_croquet}",
            f"Tennis/cycle/basketball {self.kcal_tcb}",
            f"Squash/taekwondo {self.kcal_sbtf}",
            f"Hike {self.kcal_hike}",
            f"Swim/jog {self.kcal_cardio}",
            f"Badminton {self.kcal_bt}",
        )
        return " · ".join(parts)

    def to_ui_dict(self) -> dict:
        return {
            "weight": round(self.weightKg, 1),
            "bmi": round(self.BMI, 1),
            "fat": round(self.fatPct, 1),
            "fat_mass": round(self.fatMassKg, 1),
            "muscle": round(self.muscleMassKg, 1),
            "muscle_rate": round(self.muscleRatePct, 1),
            "skeletal": round(self.skeletalMuscleKg, 1),
            "bone": round(self.boneMassKg, 1),
            "lbm": round(self.lbmKg, 1),
            "water": round(self.waterPct, 1),
            "protein": round(self.proteinPct, 1),
            "vfl": self.visceralFatLevel,
            "subfat_mass": round(self.subcutaneousFatMassKg, 1),
            "subfat": round(self.subcutaneousFatPct, 1),
            "bmr": self.bmrKcal,
            "body_age": self.bodyAge,
            "score": self.bodyScore,
            "body_type": self.body_type_label(),
            "ideal": round(self.idealWeightKg, 1),
            "exercise": self.exercise_summary(),
        }


@dataclass
class MeasurementResult(BI_TwoArmsResult):
    mode: MeasurementMode = MeasurementMode.TWO_ARMS
    phase: float = 0.0
    z_ohm: float = 0.0
    z20: Optional[SegmentalImpedance] = None
    z100: Optional[SegmentalImpedance] = None
    waterMassKg: float = 0.0
    proteinMassKg: float = 0.0
    right_hand_fat_pct: float = 0.0
    left_hand_fat_pct: float = 0.0
    trunk_fat_pct: float = 0.0
    right_foot_fat_pct: float = 0.0
    left_foot_fat_pct: float = 0.0
    right_hand_muscle_kg: float = 0.0
    left_hand_muscle_kg: float = 0.0
    trunk_muscle_kg: float = 0.0
    right_foot_muscle_kg: float = 0.0
    left_foot_muscle_kg: float = 0.0
    timestamp: float = field(default_factory=time.time)

    def to_ui_dict(self) -> dict:
        data = super().to_ui_dict()
        data.update(
            {
                "mode": self.mode.label,
                "z": round(self.z_ohm, 1) if self.z_ohm else "",
                "phase": round(self.phase, 1) if self.phase else "",
            }
        )
        if self.z20:
            data["z20"] = asdict(self.z20)
        if self.z100:
            data["z100"] = asdict(self.z100)
        if self.mode == MeasurementMode.HANDS_AND_LEGS:
            data.update(
                {
                    "rh_fat": self.right_hand_fat_pct,
                    "lh_fat": self.left_hand_fat_pct,
                    "trunk_fat": self.trunk_fat_pct,
                    "rf_fat": self.right_foot_fat_pct,
                    "lf_fat": self.left_foot_fat_pct,
                    "rh_muscle": self.right_hand_muscle_kg,
                    "lh_muscle": self.left_hand_muscle_kg,
                    "trunk_muscle": self.trunk_muscle_kg,
                    "rf_muscle": self.right_foot_muscle_kg,
                    "lf_muscle": self.left_foot_muscle_kg,
                }
            )
        return data


class BMH_BI:
    """Python translation of the Arduino BMH_BI protocol, plus legs and 8-electrode modes."""

    def __init__(
        self,
        port: Optional[str] = None,
        serial_instance: Optional[Union[serial.Serial, object]] = None,
        baudrate: int = 38400,
        timeout: float = 0.2,
        en_pin: int = 4,
    ) -> None:
        self.port = port
        self.ser = serial_instance if serial_instance is not None else None
        self.baudrate = baudrate
        self.timeout = timeout
        self.en_pin = en_pin
        self._opened = False

        if self.ser is None and self.port is not None:
            try:
                self.ser = serial.Serial(self.port, self.baudrate, timeout=self.timeout)
                self._opened = True
            except serial.SerialException as exc:
                raise serial.SerialException(f"Could not open serial port '{self.port}': {exc}") from exc

    def begin(self, baud: int = 38400) -> None:
        if self.ser is None:
            if self.port is None:
                raise ValueError("A serial port or serial object must be provided.")
            try:
                self.ser = serial.Serial(self.port, baud, timeout=self.timeout)
                self._opened = True
            except serial.SerialException as exc:
                raise serial.SerialException(f"Could not open serial port '{self.port}': {exc}") from exc
        elif self.ser.is_open is False:
            try:
                self.ser.open()
                self._opened = True
            except serial.SerialException as exc:
                raise serial.SerialException(f"Could not open serial port '{self.port}': {exc}") from exc

        self.ser.baudrate = baud
        self.ser.timeout = self.timeout
        self.ser.reset_input_buffer()
        self.ser.reset_output_buffer()

    def close(self) -> None:
        if self.ser is not None and self.ser.is_open:
            try:
                self.cmd_stop()
            except Exception:
                pass
            self.ser.close()

    @property
    def is_open(self) -> bool:
        return self.ser is not None and bool(getattr(self.ser, "is_open", False))

    @staticmethod
    def checksum(buf: bytes, n_without: int) -> int:
        total = 0
        for i in range(n_without):
            total += buf[i]
        return (~total + 1) & 0xFF

    def send_pkt(self, data_without_checksum: bytes) -> None:
        if self.ser is None:
            raise RuntimeError("Serial port is not open.")
        packet = bytearray(data_without_checksum)
        packet.append(self.checksum(packet, len(packet)))
        self.ser.write(packet)
        self.ser.flush()

    @staticmethod
    def rd_u16(p: bytes, offset: int = 0) -> int:
        return p[offset] | (p[offset + 1] << 8)

    @staticmethod
    def rd_s16(p: bytes, offset: int = 0) -> int:
        value = BMH_BI.rd_u16(p, offset)
        return value - 0x10000 if value & 0x8000 else value

    @staticmethod
    def rd_u32(p: bytes, offset: int = 0) -> int:
        return (
            p[offset]
            | (p[offset + 1] << 8)
            | (p[offset + 2] << 16)
            | (p[offset + 3] << 24)
        )

    def read_frame(self, max_len: int = 128, timeout_ms: int = 400) -> Optional[bytes]:
        if self.ser is None:
            return None

        frame = bytearray(max_len)
        start = time.monotonic()
        state = "HUNT"
        length = 0
        idx = 0

        while (time.monotonic() - start) * 1000.0 < timeout_ms:
            chunk = self.ser.read(1)
            if not chunk:
                time.sleep(0.001)
                continue
            b = chunk[0]

            if state == "HUNT":
                if b == 0xAA:
                    frame[0] = b
                    idx = 1
                    state = "LEN"
            elif state == "LEN":
                length = b
                if length < 3 or length > max_len:
                    state = "HUNT"
                    continue
                frame[1] = b
                idx = 2
                state = "PAY"
            else:
                frame[idx] = b
                idx += 1
                if idx >= length:
                    checksum_ok = self.checksum(frame[: idx - 1], idx - 1) == frame[idx - 1]
                    if checksum_ok:
                        return bytes(frame[:idx])
                    state = "HUNT"
                    idx = 0

        return None

    def cmd_impedance_mode(self, mode: int, frequency: int = FREQ_50KHZ) -> None:
        self.send_pkt(bytes([0x55, 0x06, 0xB0, mode & 0xFF, frequency & 0xFF]))

    def cmd_two_arms_mode(self) -> None:
        self.cmd_impedance_mode(MODE_TWO_ARMS, FREQ_50KHZ)

    def cmd_two_legs_mode(self) -> None:
        self.cmd_impedance_mode(MODE_TWO_LEGS, FREQ_50KHZ)

    def cmd_eight_electrode_mode(self, frequency: int = FREQ_20KHZ) -> None:
        self.cmd_impedance_mode(MODE_EIGHT_SINGLE, frequency)

    def cmd_stop(self) -> None:
        self.cmd_impedance_mode(MODE_STOP, 0x00)

    def cmd_query_z(self, frequency: int = FREQ_50KHZ, data_type: int = B1_RAW) -> None:
        self.send_pkt(bytes([0x55, 0x05, 0xB1, ((frequency & 0x0F) << 4) | (data_type & 0x0F)]))

    def cmd_query_z50k(self) -> None:
        self.cmd_query_z(FREQ_50KHZ, B1_RAW)

    def cmd_query_electrodes(self) -> None:
        self.send_pkt(bytes([0x55, 0x05, 0xB2, 0x00]))

    def cmd_run_d1(self, gender: int, ut: int, height_cm: int, age: int, weight_01kg: int, z_ohm: int) -> None:
        self._cmd_run_dx(0xD1, gender, ut, height_cm, age, weight_01kg, z_ohm)

    def cmd_run_d2(self, gender: int, ut: int, height_cm: int, age: int, weight_01kg: int, z_ohm: int) -> None:
        self._cmd_run_dx(0xD2, gender, ut, height_cm, age, weight_01kg, z_ohm)

    def _cmd_run_dx(
        self,
        command: int,
        gender: int,
        ut: int,
        height_cm: int,
        age: int,
        weight_01kg: int,
        z_ohm: int,
    ) -> None:
        packet = bytearray(
            [
                0x55,
                0x0C,
                command,
                gender,
                ut,
                height_cm,
                age,
                weight_01kg & 0xFF,
                (weight_01kg >> 8) & 0xFF,
                z_ohm & 0xFF,
                (z_ohm >> 8) & 0xFF,
            ]
        )
        self.send_pkt(bytes(packet))

    def cmd_run_d3(
        self,
        gender: int,
        height_cm: int,
        age: int,
        weight_01kg: int,
        z20: SegmentalImpedance,
        z100: SegmentalImpedance,
        product_number: int = 0,
    ) -> None:
        # Body270 uses user params + 20 kHz + 100 kHz (3 packets, nibble 0x3n).
        self.send_pkt(
            bytes(
                [
                    0x55,
                    0x0B,
                    0xD3,
                    0x31,
                    gender & 0x01,
                    product_number & 0xFF,
                    height_cm & 0xFF,
                    age & 0xFF,
                    weight_01kg & 0xFF,
                    (weight_01kg >> 8) & 0xFF,
                ]
            )
        )
        ack = self.read_frame(max_len=128, timeout_ms=400)
        if ack is None or len(ack) < 4 or ack[2] != 0xD3:
            raise RuntimeError("Module did not acknowledge the eight-electrode user packet.")

        for pack_nibble, freq, segment in ((0x32, FREQ_20KHZ, z20), (0x33, FREQ_100KHZ, z100)):
            rh, lh, tr, rf, lf = segment.as_01ohm()
            self.send_pkt(
                bytes(
                    [
                        0x55,
                        0x10,
                        0xD3,
                        pack_nibble,
                        freq,
                        rh & 0xFF,
                        (rh >> 8) & 0xFF,
                        lh & 0xFF,
                        (lh >> 8) & 0xFF,
                        tr & 0xFF,
                        (tr >> 8) & 0xFF,
                        rf & 0xFF,
                        (rf >> 8) & 0xFF,
                        lf & 0xFF,
                        (lf >> 8) & 0xFF,
                    ]
                )
            )
            self.read_frame(max_len=128, timeout_ms=400)

    def parse_b1(self, frame: bytes, z_ohm: Optional[int] = None, phase: Optional[float] = None) -> Optional[tuple[int, float]]:
        if len(frame) != 0x0D:
            return None
        if frame[2] != 0xB1:
            return None

        state = frame[4]
        frame_type = frame[5]
        if state != B1_READY:
            return None
        if frame_type != B1_RAW:
            return None

        calc_phase = self.rd_s16(frame, 6) / 10.0
        calc_z = self.rd_u32(frame, 8)
        return calc_z, calc_phase

    def parse_b1_eight(self, frame: bytes) -> Optional[SegmentalImpedance]:
        if len(frame) != 0x1B:
            return None
        if frame[2] != 0xB1:
            return None
        if frame[4] != B1_READY:
            return None
        if frame[5] != B1_RAW:
            return None

        def ohm(offset: int) -> float:
            return self.rd_u32(frame, offset) / 10.0

        return SegmentalImpedance(
            right_hand_ohm=ohm(6),
            left_hand_ohm=ohm(10),
            trunk_ohm=ohm(14),
            right_foot_ohm=ohm(18),
            left_foot_ohm=ohm(22),
        )

    def parse_d2(self, frame: bytes) -> Optional[BI_TwoArmsResult]:
        return self._parse_d1_d2(frame, 0xD2)

    def parse_d1(self, frame: bytes) -> Optional[BI_TwoArmsResult]:
        return self._parse_d1_d2(frame, 0xD1)

    def _parse_d1_d2(self, frame: bytes, command: int) -> Optional[BI_TwoArmsResult]:
        if len(frame) != 0x56:
            return None
        if frame[2] != command:
            return None
        if frame[4] != 0x00:
            return None

        out = BI_TwoArmsResult(ok=True)
        out.fatMassKg = self.rd_u16(frame, 5) / 10.0
        out.fatPct = self.rd_u16(frame, 7) / 10.0
        out.BMI = self.rd_u16(frame, 16) / 10.0
        out.bmrKcal = self.rd_u16(frame, 22)
        out.bodyAge = frame[26]
        out.lbmKg = self.rd_u16(frame, 27) / 10.0
        out.subcutaneousFatMassKg = self.rd_u16(frame, 29) / 10.0
        out.subcutaneousFatPct = self.rd_u16(frame, 31) / 10.0
        out.bodyScore = frame[36]
        out.bodyTypeCode = frame[37]
        out.boneMassKg = frame[38] / 10.0
        out.idealWeightKg = self.rd_u16(frame, 41) / 10.0
        out.waterPct = self.rd_u16(frame, 43) / 10.0
        out.visceralFatLevel = frame[49]
        out.skeletalMuscleKg = self.rd_u16(frame, 52) / 10.0
        out.proteinPct = self.rd_u16(frame, 57) / 10.0
        out.muscleRatePct = self.rd_u16(frame, 61) / 10.0
        out.muscleMassKg = self.rd_u16(frame, 63) / 10.0
        out.kcal_walk = self.rd_u16(frame, 69)
        out.kcal_golf = self.rd_u16(frame, 71)
        out.kcal_croquet = self.rd_u16(frame, 73)
        out.kcal_tcb = self.rd_u16(frame, 75)
        out.kcal_sbtf = self.rd_u16(frame, 77)
        out.kcal_hike = self.rd_u16(frame, 79)
        out.kcal_cardio = self.rd_u16(frame, 81)
        out.kcal_bt = self.rd_u16(frame, 83)
        return out

    def parse_d3_package(self, frame: bytes, out: MeasurementResult) -> bool:
        if len(frame) < 6 or frame[2] != 0xD3:
            return False
        if frame[4] != 0x00:
            return False

        pack = frame[3] & 0x0F
        if pack == 1 and len(frame) >= 0x50:
            parsed_weight = self.rd_u16(frame, 5) / 10.0
            weight = parsed_weight or 1.0
            if parsed_weight:
                out.weightKg = parsed_weight
            out.waterMassKg = self.rd_u16(frame, 11) / 10.0
            out.fatMassKg = self.rd_u16(frame, 17) / 10.0
            out.proteinMassKg = self.rd_u16(frame, 23) / 10.0
            out.lbmKg = self.rd_u16(frame, 35) / 10.0
            out.muscleMassKg = self.rd_u16(frame, 41) / 10.0
            out.boneMassKg = self.rd_u16(frame, 47) / 10.0
            out.skeletalMuscleKg = self.rd_u16(frame, 53) / 10.0
            out.subcutaneousFatMassKg = self.rd_u16(frame, 77) / 10.0
            out.waterPct = out.waterMassKg / weight * 100.0
            out.fatPct = out.fatMassKg / weight * 100.0
            out.proteinPct = out.proteinMassKg / weight * 100.0
            out.muscleRatePct = out.muscleMassKg / weight * 100.0
            return True

        if pack == 2 and len(frame) >= 0x2E:
            out.right_hand_fat_pct = self.rd_u16(frame, 15) / 10.0
            out.left_hand_fat_pct = self.rd_u16(frame, 17) / 10.0
            out.trunk_fat_pct = self.rd_u16(frame, 19) / 10.0
            out.right_foot_fat_pct = self.rd_u16(frame, 21) / 10.0
            out.left_foot_fat_pct = self.rd_u16(frame, 23) / 10.0
            out.right_hand_muscle_kg = self.rd_u16(frame, 25) / 10.0
            out.left_hand_muscle_kg = self.rd_u16(frame, 27) / 10.0
            out.trunk_muscle_kg = self.rd_u16(frame, 29) / 10.0
            out.right_foot_muscle_kg = self.rd_u16(frame, 31) / 10.0
            out.left_foot_muscle_kg = self.rd_u16(frame, 33) / 10.0
            return True

        if pack == 3 and len(frame) >= 0x3A:
            out.bodyScore = frame[5]
            out.bodyAge = frame[6]
            out.bodyTypeCode = frame[7]
            out.visceralFatLevel = frame[12]
            out.BMI = self.rd_u16(frame, 21) / 10.0
            out.fatPct = self.rd_u16(frame, 27) / 10.0
            out.bmrKcal = self.rd_u16(frame, 33)
            out.idealWeightKg = self.rd_u16(frame, 41) / 10.0
            out.subcutaneousFatPct = self.rd_u16(frame, 51) / 10.0
            return True

        if pack == 4 and len(frame) >= 0x16:
            out.kcal_walk = self.rd_u16(frame, 5)
            out.kcal_golf = self.rd_u16(frame, 7)
            out.kcal_croquet = self.rd_u16(frame, 9)
            out.kcal_tcb = self.rd_u16(frame, 11)
            out.kcal_sbtf = self.rd_u16(frame, 13)
            out.kcal_hike = self.rd_u16(frame, 15)
            out.kcal_cardio = self.rd_u16(frame, 17)
            out.kcal_bt = self.rd_u16(frame, 19)
            return True

        return False

    def query_electrode_status(self, timeout_ms: int = 300) -> Optional[ElectrodeStatus]:
        if self.ser is None:
            raise RuntimeError("Serial port is not open. Call begin() first.")
        self.cmd_query_electrodes()
        frame = self.read_frame(max_len=32, timeout_ms=timeout_ms)
        if frame is None or len(frame) < 4 or frame[2] != 0xB2:
            return None
        return ElectrodeStatus.from_byte(frame[3])

    def _poll_four_electrode_z(self, timeout_seconds: float) -> tuple[int, float]:
        z_ohm = 0
        phase = 0.0
        start = time.monotonic()
        while (time.monotonic() - start) < timeout_seconds:
            time.sleep(0.12)
            self.cmd_query_z50k()
            response = self.read_frame(max_len=128, timeout_ms=300)
            if response is None:
                continue
            parsed = self.parse_b1(response)
            if parsed is not None:
                z_ohm, phase = parsed
                break
        return z_ohm, phase

    def _measure_four_electrode(
        self,
        mode: MeasurementMode,
        height_cm: float,
        weight_kg: float,
        gender: int,
        age: int,
        timeout_seconds: float,
    ) -> Optional[MeasurementResult]:
        if self.ser is None:
            raise RuntimeError("Serial port is not open. Call begin() first.")

        if mode == MeasurementMode.TWO_ARMS:
            self.cmd_two_arms_mode()
            command = 0xD2
        else:
            self.cmd_two_legs_mode()
            command = 0xD1

        self.read_frame(max_len=128, timeout_ms=400)
        z_ohm, phase = self._poll_four_electrode_z(timeout_seconds)
        if z_ohm == 0:
            return None

        h_cm = int(round(height_cm))
        w_01 = int(round(weight_kg * 10.0))
        z_16 = min(int(z_ohm), 0xFFFF)
        if command == 0xD2:
            self.cmd_run_d2(gender, 0, h_cm, age, w_01, z_16)
        else:
            self.cmd_run_d1(gender, 0, h_cm, age, w_01, z_16)

        response = self.read_frame(max_len=128, timeout_ms=800)
        if response is None:
            return None
        parsed = self._parse_d1_d2(response, command)
        if parsed is None:
            return None

        result = MeasurementResult(**asdict(parsed))
        result.ok = True
        result.mode = mode
        result.weightKg = float(weight_kg)
        result.z_ohm = float(z_ohm)
        result.phase = phase
        return result

    def measure_two_arms(
        self,
        height_cm: float,
        weight_kg: float,
        gender: int,
        age: int,
        timeout_seconds: float = 5.0,
    ) -> Optional[BI_TwoArmsResult]:
        result = self._measure_four_electrode(
            MeasurementMode.TWO_ARMS, height_cm, weight_kg, gender, age, timeout_seconds
        )
        if result is None:
            return None
        base = BI_TwoArmsResult(**{k: getattr(result, k) for k in BI_TwoArmsResult.__dataclass_fields__})
        base.ok = True
        return base

    def measure_two_legs(
        self,
        height_cm: float,
        weight_kg: float,
        gender: int,
        age: int,
        timeout_seconds: float = 5.0,
    ) -> Optional[MeasurementResult]:
        return self._measure_four_electrode(
            MeasurementMode.TWO_LEGS, height_cm, weight_kg, gender, age, timeout_seconds
        )

    def _poll_eight_electrode_z(self, frequency: int, timeout_seconds: float) -> Optional[SegmentalImpedance]:
        self.cmd_eight_electrode_mode(frequency)
        self.read_frame(max_len=128, timeout_ms=400)
        start = time.monotonic()
        while (time.monotonic() - start) < timeout_seconds:
            time.sleep(0.12)
            self.cmd_query_z(frequency, B1_RAW)
            response = self.read_frame(max_len=128, timeout_ms=400)
            if response is None:
                continue
            parsed = self.parse_b1_eight(response)
            if parsed is not None:
                return parsed
        return None

    def measure_hands_and_legs(
        self,
        height_cm: float,
        weight_kg: float,
        gender: int,
        age: int,
        timeout_seconds: float = 8.0,
    ) -> Optional[MeasurementResult]:
        if self.ser is None:
            raise RuntimeError("Serial port is not open. Call begin() first.")

        z20 = self._poll_eight_electrode_z(FREQ_20KHZ, timeout_seconds)
        if z20 is None:
            return None
        z100 = self._poll_eight_electrode_z(FREQ_100KHZ, timeout_seconds)
        if z100 is None:
            return None

        result = MeasurementResult(
            ok=True,
            mode=MeasurementMode.HANDS_AND_LEGS,
            z20=z20,
            z100=z100,
            weightKg=float(weight_kg),
        )
        result.z_ohm = (
            z20.right_hand_ohm + z20.left_hand_ohm + z20.trunk_ohm + z20.right_foot_ohm + z20.left_foot_ohm
        )
        try:
            self.cmd_run_d3(gender, int(round(height_cm)), age, int(round(weight_kg * 10.0)), z20, z100)
        except RuntimeError:
            return result

        deadline = time.monotonic() + 2.5
        parsed_any = False
        while time.monotonic() < deadline:
            frame = self.read_frame(max_len=160, timeout_ms=500)
            if frame is None:
                if parsed_any:
                    break
                continue
            if self.parse_d3_package(frame, result):
                parsed_any = True

        result.ok = True
        return result

    def measure(
        self,
        mode: MeasurementMode,
        height_cm: float,
        weight_kg: float,
        gender: int,
        age: int,
        timeout_seconds: float = 5.0,
    ) -> Optional[MeasurementResult]:
        if mode == MeasurementMode.TWO_ARMS:
            four = self._measure_four_electrode(mode, height_cm, weight_kg, gender, age, timeout_seconds)
            return four
        if mode == MeasurementMode.TWO_LEGS:
            return self.measure_two_legs(height_cm, weight_kg, gender, age, timeout_seconds)
        return self.measure_hands_and_legs(height_cm, weight_kg, gender, age, timeout_seconds)


class BI_Serial_Command_Parser:
    """Mirror of the Arduino sketch's Serial command handling."""

    def __init__(self, bi_device: BMH_BI) -> None:
        self.bi_device = bi_device
        self.capture_enabled = False
        self.next_sample = 0.0
        self.user_height = 0.0
        self.user_weight = 0.0
        self.user_gender = 0
        self.user_age = 0
        self.mode = MeasurementMode.TWO_ARMS

    def set_user(self, height: float, weight: float, gender: int, age: int) -> str:
        self.user_height = float(height)
        self.user_weight = float(weight)
        self.user_gender = int(gender)
        self.user_age = int(age)
        return "ACK_SET"

    def start_capture(self) -> str:
        self.capture_enabled = True
        self.next_sample = time.monotonic()
        return "ACK_START"

    def stop_capture(self) -> str:
        self.capture_enabled = False
        return "ACK_STOP"

    def handle_command(self, command_line: str) -> Optional[str]:
        cmd = command_line.strip()
        if not cmd:
            return None

        if cmd.startswith("SET"):
            remainder = cmd[3:].strip()
            if not remainder:
                return None
            parts = [p.strip() for p in remainder.split(",")]
            if len(parts) != 4:
                return None
            self.set_user(float(parts[0]), float(parts[1]), int(parts[2]), int(parts[3]))
            return "ACK_SET"

        if cmd == "START":
            return self.start_capture()

        if cmd == "STOP":
            return self.stop_capture()

        return None

    def capture_loop(self, interval_ms: int = 30, max_runtime_ms: Optional[int] = None) -> None:
        if max_runtime_ms is not None:
            end_time = time.monotonic() + (max_runtime_ms / 1000.0)
        else:
            end_time = None

        while True:
            if end_time is not None and time.monotonic() >= end_time:
                break

            if not self.capture_enabled:
                time.sleep(0.01)
                continue

            if time.monotonic() >= self.next_sample:
                result = self.bi_device.measure(
                    self.mode,
                    self.user_height,
                    self.user_weight,
                    self.user_gender,
                    self.user_age,
                )
                if result is not None:
                    print(result.to_json())
                self.next_sample = time.monotonic() + (interval_ms / 1000.0)


if __name__ == "__main__":
    import sys

    requested_port = sys.argv[1] if len(sys.argv) > 1 else None
    try:
        port_name = auto_select_serial_port(requested_port)
    except RuntimeError as exc:
        print(f"Serial setup error: {exc}")
        raise SystemExit(1)

    try:
        device = BMH_BI(port=port_name, baudrate=38400, timeout=0.2)
        device.begin(38400)
    except serial.SerialException as exc:
        print(explain_serial_error(port_name, exc))
        raise SystemExit(1)

    parser = BI_Serial_Command_Parser(device)
    parser.set_user(170, 70, GENDER_MALE, 35)
    parser.start_capture()
    parser.capture_loop(interval_ms=30, max_runtime_ms=5000)
    device.close()
