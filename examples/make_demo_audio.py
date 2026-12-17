"""動作確認用の「話し声っぽい」合成音声を作る。

実在の人の声は一切使わない。音節（倍音を持つ短い音）を並べ、間をはさんで
話し声に近いリズムを作る。2つのグループで話す速さ・抑揚・間の取り方を変えてあるので、
compare を実行すると差が出ることを確かめられる。

    python examples/make_demo_audio.py
    voice-features extract data/demo -o results/demo_features.csv --groups data/demo/groups.csv
    voice-features compare results/demo_features.csv -o results/demo_report
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 16_000
OUT = Path(__file__).resolve().parent.parent / "data" / "demo"

# グループごとの話し方の設定
STYLES = {
    "lively": dict(base_hz=(230, 290), syl_sec=(0.12, 0.17), pitch_swing=5.0,
                   pause_every=(6, 10), pause_sec=(0.3, 0.5)),
    "calm":   dict(base_hz=(170, 230), syl_sec=(0.19, 0.26), pitch_swing=1.8,
                   pause_every=(3, 6), pause_sec=(0.6, 1.0)),
}


def syllable(f0: float, dur: float, rng: np.random.Generator) -> np.ndarray:
    t = np.arange(int(dur * SR)) / SR
    glide = f0 * 2 ** (rng.uniform(-1, 1) * t / dur / 12)  # 音節内の小さな上下
    phase = 2 * np.pi * np.cumsum(glide) / SR
    wave = sum((0.6 ** k) * np.sin((k + 1) * phase) for k in range(6))
    env = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 1.5
    return (wave * env).astype(np.float32)


def make_clip(style: dict, seconds: float, rng: np.random.Generator) -> np.ndarray:
    base = rng.uniform(*style["base_hz"])
    out, total, since_pause = [], 0.0, 0
    next_pause = rng.integers(*style["pause_every"])
    while total < seconds:
        st = rng.normal(0, style["pitch_swing"] / 2)
        f0 = base * 2 ** (st / 12)
        dur = rng.uniform(*style["syl_sec"])
        out.append(syllable(f0, dur, rng))
        gap = rng.uniform(0.02, 0.05)
        since_pause += 1
        if since_pause >= next_pause:
            gap = rng.uniform(*style["pause_sec"])
            since_pause = 0
            next_pause = rng.integers(*style["pause_every"])
        out.append(np.zeros(int(gap * SR), dtype=np.float32))
        total += dur + gap
    y = np.concatenate(out)
    y += rng.normal(0, 0.003, len(y)).astype(np.float32)  # 部屋のノイズ
    return 0.3 * y / np.max(np.abs(y))


def main(channels_per_group: int = 6, clips: int = 2, seconds: float = 30) -> None:
    rng = np.random.default_rng(42)
    OUT.mkdir(parents=True, exist_ok=True)
    groups = []
    n = 0
    for group, style in STYLES.items():
        for _ in range(channels_per_group):
            n += 1
            ch = f"demo{n:02d}"
            groups.append((ch, group))
            for k in range(1, clips + 1):
                sf.write(OUT / f"{ch}__clip{k}.wav", make_clip(style, seconds, rng), SR)
    with open(OUT / "groups.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["channel", "group"])
        w.writerows(groups)
    print(f"{n}チャンネル × {clips}クリップを作成しました: {OUT}")


if __name__ == "__main__":
    main()
