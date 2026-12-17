"""グループ間の比較（例: 伸びているチャンネル vs 伸び悩んでいるチャンネル）。

統計の単位はクリップではなくチャンネル。1チャンネルに複数クリップがあれば
中央値にまとめてから比べる（同じ人のクリップを別々に数えると差が水増しされるため）。

出力:
    summary.csv   特徴量ごとのグループ中央値、p値、効果量
    summary.md    同じ内容の読みやすい表
    boxplots.png  特徴量ごとの箱ひげ図
"""

from __future__ import annotations

from itertools import combinations
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu

from .features import FEATURE_COLUMNS, LABELS


def cliffs_delta(a: np.ndarray, b: np.ndarray) -> float:
    """Cliff's delta。-1〜1で、|d|が0.147未満は無視できる差、0.33以上で中程度、0.474以上で大きい差。"""
    a, b = np.asarray(a), np.asarray(b)
    gt = (a[:, None] > b[None, :]).sum()
    lt = (a[:, None] < b[None, :]).sum()
    return float((gt - lt) / (len(a) * len(b)))


def effect_label(d: float) -> str:
    d = abs(d)
    if d < 0.147:
        return "ほぼ差なし"
    if d < 0.33:
        return "小"
    if d < 0.474:
        return "中"
    return "大"


def per_channel(df: pd.DataFrame, group_col: str) -> pd.DataFrame:
    cols = [c for c in FEATURE_COLUMNS if c in df.columns]
    return (df.groupby(["channel_id", group_col], as_index=False)[cols]
              .median(numeric_only=True))


def _fdr_bh(p: np.ndarray) -> np.ndarray:
    """Benjamini-Hochberg法で多重比較を補正したq値。"""
    p = np.asarray(p, dtype=float)
    q = np.full_like(p, np.nan)
    ok = ~np.isnan(p)
    pv = p[ok]
    n = len(pv)
    if n == 0:
        return q
    order = np.argsort(pv)
    ranked = pv[order] * n / np.arange(1, n + 1)
    ranked = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty(n)
    out[order] = np.clip(ranked, 0, 1)
    q[ok] = out
    return q


def compare_groups(ch: pd.DataFrame, group_col: str) -> pd.DataFrame:
    groups = sorted(g for g in ch[group_col].dropna().unique() if str(g) != "")
    if len(groups) < 2:
        raise ValueError(f"'{group_col}' 列に2つ以上のグループが必要です（現在: {groups}）")
    rows = []
    for g1, g2 in combinations(groups, 2):
        for col in [c for c in FEATURE_COLUMNS if c in ch.columns]:
            a = ch.loc[ch[group_col] == g1, col].dropna().to_numpy()
            b = ch.loc[ch[group_col] == g2, col].dropna().to_numpy()
            row = {"feature": col, "label": LABELS.get(col, col),
                   "group_a": g1, "group_b": g2, "n_a": len(a), "n_b": len(b),
                   "median_a": np.median(a) if len(a) else np.nan,
                   "median_b": np.median(b) if len(b) else np.nan}
            if len(a) >= 2 and len(b) >= 2:
                row["p_value"] = mannwhitneyu(a, b, alternative="two-sided").pvalue
                row["cliffs_delta"] = cliffs_delta(a, b)
            else:
                row["p_value"] = row["cliffs_delta"] = np.nan
            rows.append(row)
    res = pd.DataFrame(rows)
    res["q_value"] = _fdr_bh(res["p_value"].to_numpy())
    res["effect"] = res["cliffs_delta"].map(
        lambda d: effect_label(d) if pd.notna(d) else "")
    return res.sort_values("cliffs_delta", key=lambda s: -s.abs())


JP_FONTS = ["Noto Sans CJK JP", "Noto Sans JP", "IPAexGothic", "IPAGothic",
            "Hiragino Sans", "Hiragino Kaku Gothic ProN", "Yu Gothic", "Meiryo",
            "TakaoGothic"]


def _use_japanese_font() -> None:
    """インストール済みの日本語フォントを1つ選ぶ。無ければ一度だけ案内する。"""
    from matplotlib import font_manager
    installed = {f.name for f in font_manager.fontManager.ttflist}
    for name in JP_FONTS:
        if name in installed:
            plt.rcParams["font.family"] = name
            return
    print("注意: 日本語フォントが見つからないため、グラフの日本語が表示されない場合があります。"
          "Noto Sans CJK JP などを入れてください。")


def _boxplots(ch: pd.DataFrame, group_col: str, path: Path) -> None:
    _use_japanese_font()
    cols = [c for c in FEATURE_COLUMNS if c in ch.columns]
    groups = sorted(g for g in ch[group_col].dropna().unique() if str(g) != "")
    ncol = 4
    nrow = int(np.ceil(len(cols) / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(4 * ncol, 3.2 * nrow))
    for ax, col in zip(axes.flat, cols):
        data = [ch.loc[ch[group_col] == g, col].dropna() for g in groups]
        ax.boxplot(data, tick_labels=groups, widths=0.5)
        for i, d in enumerate(data, 1):
            ax.scatter(np.full(len(d), i) + np.random.uniform(-0.08, 0.08, len(d)),
                       d, s=12, alpha=0.6, color="#2a6fb0", zorder=3)
        ax.set_title(LABELS.get(col, col), fontsize=10)
        ax.tick_params(labelsize=9)
    for ax in list(axes.flat)[len(cols):]:
        ax.axis("off")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _markdown(res: pd.DataFrame, n_ch: int) -> str:
    lines = [
        "# 声の特徴量 グループ比較",
        "",
        f"チャンネル数: {n_ch}（クリップはチャンネルごとに中央値でまとめています）",
        "",
        "効果量は Cliff's delta（正なら group_a の方が大きい）。"
        "q値は多重比較を補正した値で、0.05未満なら偶然とは考えにくい差です。",
        "",
        "| 特徴量 | A | B | Aの中央値 | Bの中央値 | 効果量 | 大きさ | q値 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for _, r in res.iterrows():
        lines.append(
            f"| {r.label} | {r.group_a} (n={r.n_a}) | {r.group_b} (n={r.n_b}) | "
            f"{r.median_a:.3g} | {r.median_b:.3g} | {r.cliffs_delta:+.2f} | "
            f"{r.effect} | {r.q_value:.3f} |")
    lines += ["", "サンプルが少ないうちは、q値より効果量と箱ひげ図の重なりを見て傾向を読んでください。"]
    return "\n".join(lines) + "\n"


def run_compare(features_csv: Path, out_dir: Path, group_col: str = "group") -> pd.DataFrame:
    df = pd.read_csv(features_csv)
    if group_col not in df.columns:
        raise SystemExit(f"{features_csv} に '{group_col}' 列がありません。"
                         "extract で --groups を指定してください")
    df = df[df[group_col].notna() & (df[group_col].astype(str) != "")]
    ch = per_channel(df, group_col)
    res = compare_groups(ch, group_col)
    out_dir.mkdir(parents=True, exist_ok=True)
    res.to_csv(out_dir / "summary.csv", index=False, float_format="%.4f")
    (out_dir / "summary.md").write_text(_markdown(res, len(ch)), encoding="utf-8")
    _boxplots(ch, group_col, out_dir / "boxplots.png")
    print(f"比較結果を保存しました: {out_dir}/summary.md, summary.csv, boxplots.png")
    return res
