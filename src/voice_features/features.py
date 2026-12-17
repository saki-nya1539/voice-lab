"""音声ファイルから「声」と「話し方」の特徴量を取り出すモジュール。

取り出す特徴量（すべて1ファイルにつき1行）:
    声の高さ   f0_median_hz, f0_mean_st          基本周波数の中央値と平均（半音）
    抑揚       f0_std_st, f0_range_st            高さのばらつきと幅（半音）
    声量の変化 rms_db_std                         発話中の音量のばらつき（dB）
    声の明るさ spectral_centroid_hz              スペクトル重心の中央値
    話す速さ   syllable_rate                     発話中1秒あたりの推定音節数
    間         pauses_per_min, pause_mean_sec,   0.25秒以上の無音の回数・平均長・割合
               pause_ratio
    発話量     speech_ratio                      全体に占める発話時間の割合

音節数はエネルギーの山を数える近似（de Jong & Wempe 2009 の考え方を簡略化）で、
正確な文字起こしではない。比較には使えるが、絶対値は目安として扱う。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import librosa
import numpy as np
from scipy.signal import find_peaks

SR = 16_000            # 解析用のサンプリング周波数
HOP = 256              # フレームの間隔（16kHzで16ms）
FMIN, FMAX = 65.0, 1000.0  # 探す声の高さの範囲（低い男声〜高い裏声）
REF_HZ = 55.0          # 半音に換算する基準（A1）
MIN_PAUSE_SEC = 0.25   # これより長い無音を「間」とみなす
OCTAVE_ERR_ST = 12.0   # 中央値からこれ以上離れた高さは誤検出として除く（半音）


@dataclass
class VoiceFeatures:
    duration_sec: float
    speech_ratio: float
    f0_median_hz: float
    f0_mean_st: float
    f0_std_st: float
    f0_range_st: float
    rms_db_std: float
    spectral_centroid_hz: float
    syllable_rate: float
    pauses_per_min: float
    pause_mean_sec: float
    pause_ratio: float

    def to_dict(self) -> dict:
        return asdict(self)


def load_audio(path: str | Path, max_seconds: float | None = None,
               offset: float = 0.0) -> np.ndarray:
    """モノラル16kHzで読み込む。長い配信は max_seconds で区間を切る。"""
    y, _ = librosa.load(path, sr=SR, mono=True, offset=offset,
                        duration=max_seconds)
    if y.size == 0:
        raise ValueError(f"音声が空です: {path}")
    return y


def _speech_intervals(y: np.ndarray, top_db: float) -> np.ndarray:
    """無音で区切った発話区間（サンプル単位の [start, end] の配列）。"""
    return librosa.effects.split(y, top_db=top_db, frame_length=1024,
                                 hop_length=HOP)


def _pauses(intervals: np.ndarray, total_samples: int) -> np.ndarray:
    """発話区間のすき間（秒）のうち MIN_PAUSE_SEC 以上のもの。先頭と末尾の無音は除く。"""
    if len(intervals) < 2:
        return np.array([])
    gaps = (intervals[1:, 0] - intervals[:-1, 1]) / SR
    return gaps[gaps >= MIN_PAUSE_SEC]


def _syllable_rate(y: np.ndarray, intervals: np.ndarray,
                   voiced_flag: np.ndarray) -> float:
    """発話中1秒あたりの推定音節数。

    音量の包絡線の山のうち、有声で、周りより十分に高いものを音節の核として数える。
    """
    speech_sec = sum((e - s) for s, e in intervals) / SR
    if speech_sec <= 0:
        return float("nan")
    rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=HOP)[0]
    db = librosa.amplitude_to_db(rms, ref=np.max)
    # 50ms程度でならして細かい揺れを消す
    win = 3
    db_s = np.convolve(db, np.ones(win) / win, mode="same")
    n = min(len(db_s), len(voiced_flag))
    db_s, voiced = db_s[:n], voiced_flag[:n]
    min_dist = int(0.08 * SR / HOP)  # 音節は最短80ms程度とみなす
    peaks, _ = find_peaks(db_s, prominence=2.0, distance=max(min_dist, 1),
                          height=np.median(db_s))
    peaks = peaks[voiced[peaks]]
    return float(len(peaks) / speech_sec)


def extract(y: np.ndarray, top_db: float = 35.0) -> VoiceFeatures:
    """音声波形から特徴量を計算する。"""
    duration = len(y) / SR
    intervals = _speech_intervals(y, top_db)
    speech_sec = float(sum((e - s) for s, e in intervals) / SR)

    # 声の高さ（pYIN）。有声のフレームだけを使う
    f0, voiced_flag, _ = librosa.pyin(y, fmin=FMIN, fmax=FMAX, sr=SR,
                                      frame_length=1024, hop_length=HOP)
    voiced_flag = np.asarray(voiced_flag, dtype=bool)
    f0_v = f0[voiced_flag & ~np.isnan(f0)]
    if f0_v.size:
        # オクターブ誤検出（倍・半分の高さに飛ぶ誤り）を除く：中央値から1オクターブ超は捨てる
        dev = np.abs(12 * np.log2(f0_v / np.median(f0_v)))
        f0_v = f0_v[dev <= OCTAVE_ERR_ST]
    if f0_v.size >= 10:
        st = 12 * np.log2(f0_v / REF_HZ)
        f0_median = float(np.median(f0_v))
        f0_mean_st = float(np.mean(st))
        f0_std_st = float(np.std(st))
        f0_range_st = float(np.percentile(st, 95) - np.percentile(st, 5))
    else:
        f0_median = f0_mean_st = f0_std_st = f0_range_st = float("nan")

    # 声量の変化（発話区間のみ）
    rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=HOP)[0]
    rms_db = librosa.amplitude_to_db(rms + 1e-10)
    n = min(len(rms_db), len(voiced_flag))
    rms_voiced = rms_db[:n][voiced_flag[:n]]
    rms_db_std = float(np.std(rms_voiced)) if rms_voiced.size else float("nan")

    # 声の明るさ
    cent = librosa.feature.spectral_centroid(y=y, sr=SR, n_fft=1024,
                                             hop_length=HOP)[0]
    m = min(len(cent), len(voiced_flag))
    cent_v = cent[:m][voiced_flag[:m]]
    centroid = float(np.median(cent_v)) if cent_v.size else float("nan")

    # 間
    pauses = _pauses(intervals, len(y))
    minutes = duration / 60
    pauses_per_min = float(len(pauses) / minutes) if minutes > 0 else float("nan")
    pause_mean = float(np.mean(pauses)) if pauses.size else 0.0
    pause_ratio = float(pauses.sum() / duration) if duration > 0 else float("nan")

    return VoiceFeatures(
        duration_sec=round(duration, 2),
        speech_ratio=speech_sec / duration if duration > 0 else float("nan"),
        f0_median_hz=f0_median,
        f0_mean_st=f0_mean_st,
        f0_std_st=f0_std_st,
        f0_range_st=f0_range_st,
        rms_db_std=rms_db_std,
        spectral_centroid_hz=centroid,
        syllable_rate=_syllable_rate(y, intervals, voiced_flag),
        pauses_per_min=pauses_per_min,
        pause_mean_sec=pause_mean,
        pause_ratio=pause_ratio,
    )


def extract_file(path: str | Path, max_seconds: float | None = None,
                 offset: float = 0.0, top_db: float = 35.0) -> VoiceFeatures:
    return extract(load_audio(path, max_seconds, offset), top_db=top_db)


# 特徴量の日本語ラベル（集計表とグラフに使う）
LABELS = {
    "f0_median_hz": "声の高さ（中央値, Hz）",
    "f0_mean_st": "声の高さ（平均, 半音）",
    "f0_std_st": "抑揚の大きさ（半音のばらつき）",
    "f0_range_st": "抑揚の幅（半音, 5〜95%）",
    "rms_db_std": "声量の変化（dB）",
    "spectral_centroid_hz": "声の明るさ（Hz）",
    "syllable_rate": "話す速さ（音節/秒, 推定）",
    "pauses_per_min": "間の回数（回/分）",
    "pause_mean_sec": "間の平均長（秒）",
    "pause_ratio": "間の割合",
    "speech_ratio": "発話の割合",
    "duration_sec": "長さ（秒）",
}

FEATURE_COLUMNS = [k for k in LABELS if k != "duration_sec"]
