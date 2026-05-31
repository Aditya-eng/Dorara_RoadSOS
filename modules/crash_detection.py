"""
Crash Detection Module — ROADSoS
=================================
Analyses accelerometer data in real time to detect vehicle crashes.

Algorithm
---------
1. Calibration   : First 30 samples establish the device's baseline magnitude
                   (gravity + typical vibration). Stored as mean ± std.
2. Sliding window: A 50-sample deque (~1 second at 50 Hz) is maintained.
3. Spike check   : Each new reading is compared to baseline.
                   delta_g = (magnitude − baseline) / 9.81
                   z_score = (magnitude − baseline) / baseline_std
4. Validation    : A spike alone may be a pothole. We require that at least
                   SUSTAINED_IMPACT_COUNT readings in the last 15 samples
                   exceed baseline × 1.8  (sustained secondary deformation).
5. Severity      : Mapped from peak delta_g using automotive crash research:
                     mild     < 2.5 G  (hard braking / minor bump)
                     moderate 2.5–4 G  (low-speed collision)
                     severe   4–6 G    (significant crash — airbag territory)
                     critical > 6 G    (high-energy impact)

Thread-safety: All public methods acquire a reentrant lock.
"""

import time
import threading
from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np


@dataclass
class AccelReading:
    x: float
    y: float
    z: float
    timestamp: float
    magnitude: float = field(init=False)

    def __post_init__(self) -> None:
        self.magnitude = float(np.sqrt(self.x**2 + self.y**2 + self.z**2))


class CrashDetector:
    # ── Thresholds ───────────────────────────────────────────────────────────
    CRASH_THRESHOLD_G: float = 2.5      # min delta-G to trigger analysis
    WINDOW_SIZE: int = 50               # readings kept in sliding window
    CALIBRATION_SAMPLES: int = 30       # readings before baseline is set
    COOLDOWN_SECONDS: float = 30.0      # min seconds between two detections
    SUSTAINED_COUNT: int = 3            # high-G readings needed to confirm
    SUSTAINED_MULT: float = 1.8         # "high" = baseline × this factor
    Z_SCORE_MIN: float = 4.0            # z-score floor to reduce noise

    # (delta_g_low, delta_g_high) → (severity_label, base_confidence_pct)
    _SEVERITY_TABLE = [
        (6.0,  float("inf"), "critical", 95),
        (4.0,  6.0,          "severe",   85),
        (2.5,  4.0,          "moderate", 73),
        (0.0,  2.5,          "mild",     60),
    ]

    def __init__(self) -> None:
        self._window: deque = deque(maxlen=self.WINDOW_SIZE)
        self._calib_buf: List[float] = []
        self.baseline: float = 9.81
        self.baseline_std: float = 0.5
        self.is_calibrated: bool = False
        self.last_crash_time: float = 0.0
        self._lock = threading.RLock()

    # ── Public API ────────────────────────────────────────────────────────────

    def add_reading(
        self,
        x: float,
        y: float,
        z: float,
        timestamp: Optional[float] = None,
    ) -> Dict:
        """
        Process one accelerometer sample.

        Parameters
        ----------
        x, y, z   : acceleration on each axis in m/s²
        timestamp  : unix epoch (defaults to now)

        Returns
        -------
        dict  Always contains ``crash_detected`` (bool).
              On crash: adds severity, confidence, peak_delta_g, cancel_window_seconds.
        """
        if timestamp is None:
            timestamp = time.time()

        reading = AccelReading(x, y, z, timestamp)

        with self._lock:
            if not self.is_calibrated:
                return self._calibrate(reading)

            self._window.append(reading)
            return self._analyse(reading, timestamp)

    def recalibrate(self) -> None:
        """Reset baseline — call after a long stop or device restart."""
        with self._lock:
            self.is_calibrated = False
            self._calib_buf.clear()
            self._window.clear()

    def window_stats(self) -> Dict:
        """Diagnostic snapshot of the current window."""
        with self._lock:
            if not self._window:
                return {"empty": True}
            mags = [r.magnitude for r in self._window]
            return {
                "window_size": len(self._window),
                "mean_g":      round(float(np.mean(mags)) / 9.81, 3),
                "max_g":       round(max(mags) / 9.81, 3),
                "std_g":       round(float(np.std(mags)) / 9.81, 3),
                "baseline_g":  round(self.baseline / 9.81, 3),
                "is_calibrated": self.is_calibrated,
            }

    # ── Private helpers ───────────────────────────────────────────────────────

    def _calibrate(self, reading: AccelReading) -> Dict:
        self._calib_buf.append(reading.magnitude)
        self._window.append(reading)

        progress = len(self._calib_buf) / self.CALIBRATION_SAMPLES

        if len(self._calib_buf) >= self.CALIBRATION_SAMPLES:
            self.baseline = float(np.mean(self._calib_buf))
            self.baseline_std = max(float(np.std(self._calib_buf)), 0.3)
            self.is_calibrated = True
            return {
                "crash_detected": False,
                "calibrated":     True,
                "baseline_g":     round(self.baseline / 9.81, 3),
            }

        return {
            "crash_detected":       False,
            "calibrating":          True,
            "calibration_progress": round(progress, 2),
            "magnitude":            round(reading.magnitude, 3),
        }

    def _analyse(self, reading: AccelReading, timestamp: float) -> Dict:
        delta   = reading.magnitude - self.baseline
        delta_g = delta / 9.81
        z_score = delta / self.baseline_std

        base = {
            "crash_detected": False,
            "magnitude":      round(reading.magnitude, 3),
            "current_g":      round(reading.magnitude / 9.81, 3),
            "delta_g":        round(delta_g, 3),
            "z_score":        round(z_score, 2),
        }

        # Cooldown gate
        cooldown_rem = self.COOLDOWN_SECONDS - (timestamp - self.last_crash_time)
        if cooldown_rem > 0:
            base["in_cooldown"] = True
            base["cooldown_remaining"] = round(cooldown_rem, 1)
            return base

        # Primary condition
        if not (delta_g >= self.CRASH_THRESHOLD_G and z_score >= self.Z_SCORE_MIN):
            return base

        # Secondary condition: sustained high-G in recent window
        recent     = list(self._window)[-15:]
        high_count = sum(
            1 for r in recent
            if r.magnitude > self.baseline * self.SUSTAINED_MULT
        )

        if high_count < self.SUSTAINED_COUNT:
            base["spike_only"] = True   # pothole / speed bump
            return base

        # ── Crash confirmed ──────────────────────────────────────────────────
        self.last_crash_time = timestamp
        severity, conf_base  = self._severity(delta_g)
        confidence           = min(98, conf_base + (high_count - self.SUSTAINED_COUNT) * 2)

        base.update({
            "crash_detected":        True,
            "severity":              severity,
            "confidence":            confidence,
            "peak_delta_g":          round(delta_g, 2),
            "sustained_count":       high_count,
            "timestamp":             timestamp,
            "cancel_window_seconds": 10,
        })
        return base

    def _severity(self, delta_g: float):
        for low, high, label, conf in self._SEVERITY_TABLE:
            if low <= delta_g < high:
                return label, conf
        return "mild", 60
