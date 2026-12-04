"""Network simulator: per-frame round-trip-time (RTT) traces for three profiles.

Profiles (parameters are modelling assumptions, not measurements):
  stable_wifi   - low, nearly constant RTT
  jittery_wifi  - low base RTT with correlated jitter and occasional spikes
  cellular      - LTE-like: higher base RTT, heavy-tailed jitter, bursty congestion
"""
import numpy as np

PROFILES = {
    #               base_ms  jitter_sd  ar_coef  spike_p  spike_ms
    "stable_wifi":  (18.0,    2.0,      0.3,     0.000,   0.0),
    "jittery_wifi": (35.0,   25.0,      0.8,     0.080, 110.0),
    "cellular":     (80.0,   45.0,      0.85,    0.120, 160.0),
}


def rtt_trace(profile: str, n_frames: int, seed: int) -> np.ndarray:
    """Return an array of RTT samples in ms, one per frame (10 Hz capture)."""
    base, sd, ar, spike_p, spike_ms = PROFILES[profile]
    rng = np.random.default_rng(seed)
    noise = np.zeros(n_frames)
    for t in range(1, n_frames):
        noise[t] = ar * noise[t - 1] + rng.normal(0.0, sd * np.sqrt(1 - ar ** 2))
    spikes = (rng.random(n_frames) < spike_p) * rng.exponential(spike_ms, n_frames)
    # smooth bursts: a spike also lingers on the next frame
    spikes[1:] += 0.4 * spikes[:-1]
    return np.maximum(base + noise + spikes, 5.0)
