#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Japanese text of the site chrome (DECISIONS D-30): the header and footer that the
Japanese exam pages (/ja/exam/**, _gen_exam.site_chrome) take from notes.html.

Same keys as _ko_ui.UI (_test_exam_ja.py compares them): the zh-Hant strings exactly as
they appear in notes.html. The author name is written in Latin script, as on the
English and Korean pages.
"""
from __future__ import annotations

UI: dict[str, str] = {
    # header (data-zh text)
    "跳至主要內容": "本文へスキップ",
    "陳翊嘉醫師 · 皮膚科衛教筆記": "Dr. Yi-Jia Chen · 皮膚科健康ノート",
    "衛教文章": "健康情報の記事",
    "皮膚科專科考試": "皮膚科専門医試験",
    "關於我": "プロフィール",
    # header (attributes)
    "主導覽": "メインメニュー",
    "切換亮 / 暗": "ライト / ダークの切り替え",
    "切換暗色模式": "ダークモードの切り替え",
    "搜尋": "検索",
    "搜尋文章 (Cmd/Ctrl + K)": "記事を検索 (Cmd/Ctrl + K)",
    "語言切換": "言語の選択",
    "開啟選單": "メニューを開く",
    # mobile nav CSS labels
    "切換暗色": "ダークモード",
    # footer
    "陳翊嘉 醫師": "Dr. Yi-Jia Chen",
    "皮膚科衛教筆記": "皮膚科健康ノート",
    "從診間到日常、好好照顧你的皮膚。": "診察室から日常まで、肌を大切にケアするために。",
    "網站": "サイト",
    "首頁": "ホーム",
    "主題地圖": "テーマ一覧",
    "量表計算器": "評価スケール計算ツール",
    "醫學詞彙": "医学用語集",
    "關於": "このサイトについて",
    "作者": "著者",
    "隱私權政策": "プライバシーポリシー",
    "聯絡 Email": "お問い合わせ Email",
    "訂閱": "購読",
    "本網站內容僅作為一般醫學教育與資訊參考、不構成個別醫療建議、亦不能取代面對面的問診、檢查與處方。"
    "任何用藥、停藥、調整劑量或就醫決定、請以您的主治醫師判斷為準。":
        "本サイトの内容は一般的な医学教育と情報提供を目的としたものであり、個別の医療上の助言ではなく、"
        "対面での診察・検査・処方に代わるものではありません。薬の使用・中止・用量の調整や受診に関する判断は、"
        "必ず担当の医師の判断に従ってください。",
    "提醒": "ご注意",
    "Made with patience, in Taiwan.": "Made with patience, in Taiwan.",
}
