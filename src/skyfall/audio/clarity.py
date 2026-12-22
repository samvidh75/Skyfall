"""Local-only signal conditioning. Never relax the gate for remote speech."""


def soft_voice(pcm, rate):
    if len(pcm) < rate // 3:
        return False
    try:
        import numpy as np
    except ImportError:
        return False
    x = np.frombuffer(pcm[: len(pcm) // 2 * 2], dtype="<i2").astype(np.float32)
    n = max(1, rate // 50)
    frames = x[: len(x) // n * n].reshape(-1, n)
    frames = frames - frames.mean(axis=1, keepdims=True)
    power = (frames * frames).mean(axis=1)
    floor = np.percentile(power, 20)
    voiced = (power > max(9, 4 * floor)) & ((frames[:, 1:] * frames[:, :-1]).mean(axis=1) > 0.45 * power)
    return bool(voiced.sum() >= 4 and (voiced[1:] & voiced[:-1]).any())


def prepare(wave, rate):
    import numpy as np

    # A moving window of 32 ms resolves low hum and keeps consonants short.
    n = int(rate * 0.032) // 2 * 2
    if n < 32 or len(wave) < n * 4:
        return wave
    hop = n // 2
    padded = np.pad(wave, (hop, hop + (-len(wave)) % hop))
    window = np.sqrt(np.hanning(n + 1)[:-1]).astype(np.float32)
    frames = np.lib.stride_tricks.sliding_window_view(padded, n)[::hop]
    spectrum = np.fft.rfft(frames * window, axis=-1)
    power = np.abs(spectrum) ** 2
    freq = np.fft.rfftfreq(n, 1 / rate)
    noise = np.percentile(power, 15, axis=0)
    # Skip noise reduction for a clean recording. Use a soft spectral floor
    # to avoid erasing quiet phonemes between louder vowels.
    if noise.sum() > 0.002 * power.sum(axis=1).mean():
        smoothed = (2 * power + np.roll(power, 1, axis=0) + np.roll(power, -1, axis=0)) * 0.25
        gain = np.maximum(0.12, 1 - 2.1 * noise / (smoothed + 1e-10))
        spectrum *= gain
    spectrum *= np.minimum(1, freq / 125) ** 3 * np.clip((8000 - freq) / 800, 0, 1)
    denoised = np.fft.irfft(spectrum, n=n, axis=-1) * window
    out = np.zeros_like(padded)
    for i in (0, 1):
        samples = denoised[i::2].reshape(-1)
        out[i * hop : i * hop + len(samples)] += samples
    out = out[hop : hop + len(wave)]
    peak = float(np.abs(out).max())
    if 0 < peak < 0.25:
        out *= min(300, 0.4 / peak)
    return np.clip(out, -1, 1)


def noisy(pcm, rate):
    import numpy as np

    n = max(1, rate // 50)
    x = np.frombuffer(pcm[: len(pcm) // 2 * 2], dtype="<i2").astype(np.float32)
    if not n * 20 <= len(x) <= rate * 12:
        return False
    power = (x[: len(x) // n * n].reshape(-1, n) ** 2).mean(axis=1)
    low, high = np.percentile(power, [12, 90])
    return high > 9 and low > 0.03 * high
