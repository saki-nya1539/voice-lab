"""コマンドライン入口。

    voice-features extract <音声フォルダ> -o results/features.csv [--groups groups.csv] [--anonymize]
    voice-features compare results/features.csv -o results/report
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import pandas as pd

from .features import extract_file

AUDIO_EXT = {".wav", ".mp3", ".flac", ".m4a", ".ogg", ".opus"}
CLIP_SEP = "__"  # 「チャンネル名__クリップ名.wav」の区切り


def channel_of(path: Path) -> str:
    """ファイル名からチャンネル名を取る。区切りがなければファイル名全体。"""
    return path.stem.split(CLIP_SEP)[0]


def _read_groups(path: Path) -> dict[str, str]:
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows or not {"channel", "group"} <= set(rows[0]):
        sys.exit(f"{path} には channel,group の列が必要です")
    return {r["channel"].strip(): r["group"].strip() for r in rows}


def cmd_extract(args: argparse.Namespace) -> None:
    src = Path(args.audio_dir)
    files = sorted(p for p in src.rglob("*") if p.suffix.lower() in AUDIO_EXT)
    if not files:
        sys.exit(f"{src} に音声ファイルがありません（対応: {', '.join(sorted(AUDIO_EXT))}）")

    groups = _read_groups(Path(args.groups)) if args.groups else {}
    channels = sorted({channel_of(p) for p in files})
    if args.anonymize:
        id_of = {c: f"ch_{i:03d}" for i, c in enumerate(channels, 1)}
        map_path = Path(args.id_map)
        map_path.parent.mkdir(parents=True, exist_ok=True)
        with open(map_path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["channel_id", "channel"])
            w.writerows((v, k) for k, v in id_of.items())
        print(f"対応表を保存しました（公開しないこと）: {map_path}")
    else:
        id_of = {c: c for c in channels}

    rows = []
    for i, p in enumerate(files, 1):
        ch = channel_of(p)
        print(f"[{i}/{len(files)}] {p.name if not args.anonymize else id_of[ch]} ...",
              flush=True)
        try:
            feat = extract_file(p, max_seconds=args.max_seconds,
                                offset=args.offset, top_db=args.top_db)
        except Exception as e:  # 1ファイルの失敗で全体を止めない
            print(f"  スキップ: {e}", file=sys.stderr)
            continue
        row = {"channel_id": id_of[ch],
               "clip": f"clip_{i:04d}" if args.anonymize else p.stem}
        if groups:
            row["group"] = groups.get(ch, "")
        row.update(feat.to_dict())
        rows.append(row)

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out, index=False, float_format="%.4f")
    print(f"{len(rows)}件を書き出しました: {out}")
    missing = [c for c in channels if groups and c not in groups]
    if missing:
        print(f"注意: groups に無いチャンネルが {len(missing)} 件あります（group は空欄）",
              file=sys.stderr)


def cmd_compare(args: argparse.Namespace) -> None:
    from .compare import run_compare
    run_compare(Path(args.features), Path(args.output), group_col=args.group_col)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="voice-features",
                                 description="配信音声の声・話し方の特徴量を分析します")
    sub = ap.add_subparsers(dest="cmd", required=True)

    e = sub.add_parser("extract", help="音声フォルダから特徴量CSVを作る")
    e.add_argument("audio_dir")
    e.add_argument("-o", "--output", default="results/features.csv")
    e.add_argument("--groups", help="channel,group の2列のCSV（例: 伸びている/伸び悩み）")
    e.add_argument("--anonymize", action="store_true",
                   help="チャンネル名を ch_001 形式に置き換える")
    e.add_argument("--id-map", default="data/private/id_map.csv",
                   help="匿名IDと元の名前の対応表の保存先（gitに含めない）")
    e.add_argument("--max-seconds", type=float, default=300,
                   help="1ファイルあたり解析する長さ（秒）。既定300")
    e.add_argument("--offset", type=float, default=0.0,
                   help="先頭から飛ばす秒数（オープニングを除く等）")
    e.add_argument("--top-db", type=float, default=35.0,
                   help="無音とみなす音量差（dB）。BGMが大きい配信は小さめに")
    e.set_defaults(func=cmd_extract)

    c = sub.add_parser("compare", help="グループ間で特徴量を比較する")
    c.add_argument("features")
    c.add_argument("-o", "--output", default="results/report")
    c.add_argument("--group-col", default="group")
    c.set_defaults(func=cmd_compare)

    args = ap.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
