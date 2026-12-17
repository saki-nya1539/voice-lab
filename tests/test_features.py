import numpy as np
import pandas as pd
import pytest

from voice_features.compare import cliffs_delta, compare_groups, effect_label
from voice_features.features import SR, extract


def tone_with_gaps(f0=220.0, seg=0.3, gap=0.5, n=8, harmonics=5):
    """f0 の音を seg 秒ずつ、gap 秒の無音をはさんで n 回並べる。"""
    t = np.arange(int(seg * SR)) / SR
    env = np.sin(np.pi * t / seg)
    s = sum((0.6 ** k) * np.sin(2 * np.pi * f0 * (k + 1) * t) for k in range(harmonics))
    s = (s * env).astype(np.float32)
    z = np.zeros(int(gap * SR), dtype=np.float32)
    parts = []
    for i in range(n):
        parts.append(s)
        if i < n - 1:
            parts.append(z)
    y = np.concatenate(parts)
    return 0.3 * y / np.abs(y).max()


def test_pitch_is_detected():
    f = extract(tone_with_gaps(f0=220.0))
    assert f.f0_median_hz == pytest.approx(220.0, rel=0.03)


def test_flat_tone_has_little_intonation():
    f = extract(tone_with_gaps(f0=300.0))
    assert f.f0_std_st < 1.0


def test_wider_intonation_scores_higher():
    flat = np.concatenate([tone_with_gaps(f0=220.0, n=3)] * 4)
    lively = np.concatenate([tone_with_gaps(f0=f, n=3) for f in (180, 260, 200, 300)])
    assert extract(lively).f0_std_st > extract(flat).f0_std_st + 1.0


def test_pauses_are_counted():
    f = extract(tone_with_gaps(gap=0.5, n=8))
    # 8つの音のあいだに7つの間がある
    assert f.pause_ratio > 0.3
    assert f.pause_mean_sec == pytest.approx(0.5, abs=0.15)


def test_short_gaps_are_not_pauses():
    f = extract(tone_with_gaps(gap=0.1, n=8))
    assert f.pauses_per_min == 0


def test_syllable_rate_counts_peaks():
    # 0.3秒の音 + 0.1秒の間 → 発話中の山はおよそ 8個 / 2.4秒
    f = extract(tone_with_gaps(seg=0.3, gap=0.1, n=8))
    assert 2.0 < f.syllable_rate < 5.0


def test_cliffs_delta_bounds():
    assert cliffs_delta(np.array([5, 6, 7]), np.array([1, 2, 3])) == 1.0
    assert cliffs_delta(np.array([1, 2]), np.array([1, 2])) == 0.0
    assert effect_label(0.6) == "大"
    assert effect_label(-0.05) == "ほぼ差なし"


def test_compare_groups_finds_difference():
    rng = np.random.default_rng(0)
    ch = pd.DataFrame({
        "channel_id": [f"ch_{i:03d}" for i in range(20)],
        "group": ["a"] * 10 + ["b"] * 10,
        "syllable_rate": np.r_[rng.normal(6, 0.3, 10), rng.normal(4, 0.3, 10)],
        "f0_std_st": rng.normal(3, 0.5, 20),
    })
    res = compare_groups(ch, "group").set_index("feature")
    assert res.loc["syllable_rate", "effect"] == "大"
    assert res.loc["syllable_rate", "q_value"] < 0.05
