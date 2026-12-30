#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Korean text of the site chrome (DECISIONS D-28): the header and footer that the
Korean exam pages (/ko/exam/**, _gen_exam.ko_chrome) take from notes.html.

Keys are the zh-Hant strings exactly as they appear in notes.html: an element's
data-zh value (its visible text), a Chinese aria-label / title value, or a CSS
`content:'…'` label of the mobile nav. _gen_exam.py fails the Korean build when a
chrome string has no entry here, so a new header or footer string needs one.
The author name is written in Latin script (Dr. Yi-Jia Chen), as on the English pages.
"""
from __future__ import annotations

UI: dict[str, str] = {
    # header (data-zh text)
    "跳至主要內容": "본문으로 건너뛰기",
    "陳翊嘉醫師 · 皮膚科衛教筆記": "Dr. Yi-Jia Chen · 피부과 건강 노트",
    "衛教文章": "건강 정보 글",
    "皮膚科專科考試": "피부과 전문의 시험",
    "關於我": "소개",
    # header (attributes)
    "主導覽": "주 메뉴",
    "切換亮 / 暗": "밝게 / 어둡게 전환",
    "切換暗色模式": "다크 모드 전환",
    "搜尋": "검색",
    "搜尋文章 (Cmd/Ctrl + K)": "글 검색 (Cmd/Ctrl + K)",
    "語言切換": "언어 선택",
    "開啟選單": "메뉴 열기",
    # mobile nav CSS labels
    "切換暗色": "다크 모드",
    # footer
    "陳翊嘉 醫師": "Dr. Yi-Jia Chen",
    "皮膚科衛教筆記": "피부과 건강 노트",
    "從診間到日常、好好照顧你的皮膚。": "진료실에서 일상까지, 피부를 잘 돌보기 위해.",
    "網站": "사이트",
    "首頁": "홈",
    "主題地圖": "주제 지도",
    "量表計算器": "평가 척도 계산기",
    "醫學詞彙": "의학 용어",
    "關於": "소개",
    "作者": "저자",
    "隱私權政策": "개인정보 처리방침",
    "聯絡 Email": "연락처 Email",
    "訂閱": "구독",
    "本網站內容僅作為一般醫學教育與資訊參考、不構成個別醫療建議、亦不能取代面對面的問診、檢查與處方。"
    "任何用藥、停藥、調整劑量或就醫決定、請以您的主治醫師判斷為準。":
        "이 사이트의 내용은 일반적인 의학 교육과 정보 참고용이며, 개별 의료 조언이 아니고 대면 진료, "
        "검사와 처방을 대신할 수 없습니다. 약의 복용, 중단, 용량 조절이나 진료 여부에 관한 결정은 "
        "담당 의사의 판단에 따르십시오.",
    "提醒": "안내",
    "Made with patience, in Taiwan.": "Made with patience, in Taiwan.",
}
