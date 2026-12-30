#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Generate /en/ mirrors with English server-rendered fallbacks.

The legacy site stores bilingual copy in data-zh / data-en attributes and
switches language in the browser. Search crawlers, social scrapers, and JSON-LD
validators see the raw HTML, so English mirrors must also be rendered in English
at build time.
"""

from __future__ import annotations

import functools
import hashlib
import json
import os
import re
import sys
import html as html_lib
from html.parser import HTMLParser
from pathlib import Path
from _html_scan import attributes, blank_script_style, iter_tags, mask_inert_regions, tag_name
from _json_html import script_json
from _hans_routes import has_hans_mirror, hans_route_for
from _ko_site import drop_review_claims

# CODE_REVIEW — Windows cp950 console crashes on print() with CJK
# unless stdout is reconfigured to UTF-8. Guard with hasattr because
# `.reconfigure()` only exists in Python 3.7+.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


ROOT = os.path.dirname(os.path.abspath(__file__))
DOMAIN = 'https://chendermatologist.com'

SKIP = {'cmuh.html', '404.html', 'offline.html', 'admin.html', 'notes.html', 'reset-sw.html'}
# The board-exam section has its own English pages (en/exam/, written by
# _gen_exam.py, DECISIONS D-25): every exam page, chapter notes and concepts
# included, so links from other English pages go to the English exam pages.
NO_EN_MIRROR_DIRS: set[str] = set()

EN_OG_OVERRIDES = {
    'privacy.html': {
        'title': 'Privacy Policy | ChenDermatologist',
        'desc': 'How ChenDermatologist uses cookies, local storage, Google Analytics 4 and Speed Insights; privacy choices and contact information.',
    },
    'blog/prurigo-nodularis.html': {'title': 'Prurigo Nodularis: Meaning, Symptoms and Treatment', 'desc': 'Prurigo nodularis (PN) is called 結節性癢疹 in Chinese. Read about its definition, itch and nodules, diagnostic assessment, treatment options and references.'},

    'blog/topical-acids-patient.html': {'title': 'Retinoids, Retinol and Azelaic Acid: Differences and Combinations', 'desc': 'Compare retinoids, retinol, azelaic acid, AHA and salicylic acid. Find sections on their differences, getting started, combining products and irritation.'},

    'index.html': {
        'title': 'Dr. Yi-Jia Chen | Dermatology Patient Education (Taiwan)',
        'desc': 'Plain-language dermatology articles by Dr. Chen: acne, sunscreen, eczema, melasma, hair loss, biologics, isotretinoin, and topical steroids.',
    },
    'about.html': {
        'title': 'About Dr. Yi-Jia Chen | Dermatology Resident Physician',
        'desc': 'Background of Dr. Chen, Yi-Jia, M.D.: KMU medical school, KMUH PGY, dermatology residency, and personal patient-education work.',
    },
    'tools.html': {
        'title': 'Dermatology Calculators | PASI, DLQI, SCORAD, SALT',
        # CODE_REVIEW TD-09 — this was 112 width units, below the 120 floor
        # _check_meta_descriptions enforces, and it was the last standing
        # problem that checker reported. Rewritten from the ZH description's own
        # list so the two locales describe the same ten scales; every name in it
        # was verified present on the page.
        # MUST stay under 170 CHARACTERS: derive_meta() truncates above that.
        # My first attempt was 214 and shipped as "…Hurley, Norwood..." — a
        # description that claimed ten calculators and named nine, because I
        # checked the width of this string instead of the emitted description.
        'desc': 'Ten dermatology scoring calculators: SCORAD, PASI, DLQI, SALT, UAS7, GAGS, '
                'MASI, Hurley, Norwood and Fitzpatrick — instant scoring with score interpretation.',
    },
    'dashboard.html': {
        'title': 'Skin Disease in Taiwan, in Numbers: Prevalence, Age, NHI',
        'desc': 'How common skin diseases are in Taiwan, the age they usually start, and which newer medicines NHI covers, each figure with its year and how it was counted.',
    },
    'glossary.html': {
        'title': 'Dermatology Glossary in Plain Mandarin and English',
        'desc': 'Plain-language glossary mapping dermatology terms such as biologics, JAK inhibitors, phototherapy, and topical steroids.',
    },
    'blog/index.html': {
        'title': 'Dermatology Articles Index | Dr. Yi-Jia Chen',
        'desc': 'Index of dermatology articles: acne, sunscreen, eczema, melasma, isotretinoin, topical acids, steroids, biologics, hair loss, and mpox.',
    },
    'blog/sunscreen-myths.html': {
        'title': '8 Sunscreen Myths | SPF, UVA, Indoor Light, Mineral vs Chemical',
        'desc': 'A dermatologist explains sunscreen myths about indoor light, cloudy days, SPF numbers, UVA and PA ratings, mineral versus chemical filters, acne-prone skin, and melasma.',
    },
    'blog/isotretinoin-clinical.html': {
        'title': 'Oral Isotretinoin Clinical Guide | Dermatology Notes',
        'desc': 'Resident-level isotretinoin notes covering pharmacology, mechanisms, indications, dosing, adverse effects, drug interactions, monitoring, and acne guideline integration.',
    },
    'blog/perioral-dermatitis-guide.html': {'title': 'Perioral (Periorificial) Dermatitis Explained: Causes, Symptoms, Diagnosis, Treatment and Daily Care', 'desc': 'Small red bumps around the mouth, nose or eyes that flare after steroid creams? Triggers, look-alikes, steroid withdrawal, treatment, children and skin care.'},
    'blog/toenail-mechanical-disorders.html': {
        # SEO_AUDIT B1 — shortened from 76 → 63 chars so SERP doesn't truncate.
        'title': 'Toenail Mechanical Disorders — 12-Type Atlas & Diabetic Foot',
        'desc': 'Not every deformed toenail is fungal: shoe pressure and foot shape are common causes too. Patient-friendly guide to the 12 most common types (onycholysis, subungual heloma, Beau lines, retronychia, pincer nail, onychocryptosis, etc.), 4 foot deformities (Morton toe, hallux valgus, flat foot, splayfoot), diabetic nail care, and Taiwan NHI coverage. Integrates Ricardo 2026 JAAD review.',
    },
    'blog/dermatologic-oral-examination.html': {
        # SEO_AUDIT B1 — shortened from 83 → 56 chars.
        'title': 'Oral Mucosa: Dermatologist vs Dentist — Exam & Biopsy',
        'desc': 'An ulcer not healing in 2 weeks, white lacy oral patches, or peeling gums often belong to dermatology, not dentistry. Patient-friendly guide to 6 oral mucosal conditions (oral lichen planus, recurrent aphthous stomatitis, leukoplakia, mucous membrane pemphigoid, actinic cheilitis, oral pigmented lesions), Taiwan-specific epidemiology (betel-related leukoplakia, OLP prevalence trends), dermatologic oral exam steps, biopsy timing and technique, and AHA 2021 antibiotic prophylaxis. Integrates Klein & Aristizabal 2026 JAAD CME.',
    },
    'blog/severe-scabies-treatment.html': {
        'title': 'Severe Scabies: Complete Oral Ivermectin + 5% Permethrin Treatment Guide',
        'desc': 'Severe scabies (profuse or crusted, with hundreds to thousands of mites) does not respond to single-dose treatment. Patient-friendly guide based on the May 2026 NEJM GALE CRUSTED randomized trial: standard regimen is ivermectin 200 μg/kg on Days 0, 7, 14 plus 5% permethrin head-to-toe on Days 0 and 7 plus daily emollient — Day 28 cure rate around 82%. Covers life cycle, household co-treatment, environmental cleaning, long-term care outbreak protocols, infant/pregnancy safety, and Taiwan drug availability.',
    },
    'blog/dupilumab-long-term-maintenance.html': {'title': 'Dupilumab: How Long, When to Stop, and Maintenance Treatment', 'desc': 'When is reducing or stopping dupilumab discussed? Review maintenance and relapse research, its limitations, and questions to discuss with your doctor.'},
    'blog/ai-dermatology-roles.html': {
        'title': 'AI in Dermatology Today: Dermoscopy Heat Maps, Explainability, and Education',
        'desc': 'Resident-level research review integrating 2026 JAAD Reviews and the JAAD eye-tracking study comparing dermatologist gaze maps with DEXI dermoscopy AI heat maps. Covers diagnostic support, explainable AI, generative AI for education, and why AI cannot yet replace clinical judgment.',
    },
    'blog/spironolactone-dermatology-safety.html': {
        'title': 'Spironolactone in Dermatology: Hyperkalemia & LDOM Safety (JAAD 2026)',
        'desc': 'Two June-2026 JAAD studies from Mass General Brigham synthesized: Gregoire et al. (n=398) — in women ≥45 on spironolactone for dermatologic indications, overall hyperkalemia 10.1%, rising to 28.1% in ≥65 with ≥1 comorbidity, but 97.5% mild and 62.5% required no management change; mean onset 20 months, not the 1-4 week label window. Dewey et al. (n=432) — spironolactone + low-dose oral minoxidil combination: 37.7% adverse-event rate, hypertrichosis 12.3%, orthostasis 12.0%; simultaneous initiation was linked to lower odds of hypertrichosis than sequential (OR 0.35), concurrent BP-lowering drug raised orthostatic risk 3.29-fold. Includes stratified monitoring suggestions and Taiwan off-label out-of-pocket context.',
    },
    'blog/jaki-switching-alopecia-areata.html': {
        'title': 'Switching JAK Inhibitors for Alopecia Areata (JAAD 2026)',
        'desc': 'When the first JAK inhibitor fails in severe alopecia areata, does switching help? June-2026 JAAD multicenter retrospective (Martin et al., 6 US clinics, n=108): 48.8% reached SALT≤20 on a second JAKi, 32.6% SALT≤10; among 21 reaching a third, 52.4% reached SALT≤20. The strongest predictor of response to a second JAKi was responding to the first (adjusted OR 3.33; 95% CI 1.22-9.68). Covers switch-path outcomes (tofacitinib/baricitinib/ritlecitinib/upadacitinib), safety, predictors, and Taiwan drug availability.',
    },
    'blog/nail-psoriasis-topical-intralesional.html': {
        'title': 'Topical & Intralesional Therapy for Nail Psoriasis (JAAD 2026)',
        'desc': 'Nail psoriasis is hard to treat because creams cannot cross the thick nail plate and the matrix sits deep. A June-2026 JAAD Letter from the Editor (Elston) reviews the spectrum: vitamin D analog ointments (calcipotriol ± steroid), 20% urea + calcipotriol, topical methotrexate 1% gel with fractional CO2 laser-assisted delivery, and — for topical-refractory disease — intralesional injection (MTX, corticosteroid, 5-FU) with digital/palmar/wrist nerve blocks. A companion Mello pharmacokinetic study found a single periungual MTX injection induced multi-month remission with low plasma levels and slow clearance, suggesting a matrix slow-release depot. Evidence is mixed; covers nail-matrix anesthesia, MTX-vs-steroid divergence, and the Taiwan NHI (covered topicals) vs out-of-pocket off-label (injection/laser) divide.',
    },
    'blog/bimekizumab-hidradenitis-suppurativa.html': {
        'title': 'Bimekizumab for Hidradenitis Suppurativa (BE-HEARD I/II, BJD 2026)',
        'desc': 'Bimekizumab is a newer biologic that inhibits both IL-17A and IL-17F. A 2026 British Journal of Dermatology critically appraised topic (McCarthy & Ring) reviews its two phase III trials, BE-HEARD I and II (Kimball et al., Lancet 2024): at week 16, about 48–52% of the every-2-weeks arm reached HiSCR 50 vs 29–32% on placebo, with DLQI and pain improvements, broadly comparable to adalimumab and secukinumab. The appraisal is candid about limits: a 31% placebo response, UCB funding, no comparator beyond week 16 and no head-to-head, common candida infections (23–25%), IBD signals, week-48 retention falling to 66–76%, a predominantly White and female cohort, and exclusion of the most severe phenotype. Covers IL-17A/F mechanism, efficacy, safety, the critical appraisal, and the Taiwan context.',
    },
    'blog/warts-overview.html': {
        'title': 'Viral Warts Explained: Types, Spread, Freezing and Salicylic Acid, Plantar Wart or Corn, When to See a Doctor',
        'desc': 'Types, spread, natural course, what salicylic acid and freezing really achieve, red flags, NHI rules and myths about viral warts.',
    },
    'blog/herpes-zoster-overview.html': {
        'title': 'Shingles (Herpes Zoster) Explained: Symptoms, Red Flags, Antivirals, Nerve Pain and Vaccination',
        'desc': 'Symptoms, red flags, antivirals and NHI rules, nerve pain, contagion, vaccination and myths about shingles in one page.',
    },
    'blog/hand-eczema-overview.html': {
        'title': 'Hand Eczema and Pompholyx Explained: Causes, Types, Patch Testing, Hand Care and Treatment',
        'desc': 'Hand eczema and pompholyx: causes, job risks, Taiwanese data, patch testing, washing and gloves, treatments and new drugs, and Taiwan licence and NHI status.',
    },
    'blog/urticaria-overview.html': {
        'title': 'Urticaria (Hives) Explained: Acute and Chronic Types, Triggers, Tests, Antihistamines, Biologics and Daily Care',
        'desc': 'Types, triggers and myths, useful and useless tests, antihistamine updosing, biologics and new drugs, inducible urticaria, red flags and daily care.',
    },
    'blog/acne-overview.html': {
        'title': 'Acne Explained: Causes, Grading, Creams, Tablets, Isotretinoin, Scars and Daily Care',
        'desc': 'Causes, grading, creams and tablets, isotretinoin safety, scars and dark marks, diet myths and daily care for acne in one guide.',
    },
    'blog/bullous-pemphigoid.html': {
        'title': 'Bullous Pemphigoid Explained: Causes, Diagnosis, Treatment and Care',
        'desc': 'Bullous pemphigoid is a common autoimmune blistering disease of older adults. Causes, drug triggers, diagnosis, treatment options and blister care, from basics to clinical detail.',
    },
    'blog/filler-vascular-occlusion.html': {
        'title': 'Skin Turning Pale or Purple After Filler: Warning Signs and Urgent Care for Vascular Occlusion',
        'desc': 'Sudden blanching, a purple net-like pattern, escalating pain or blurred vision after a filler injection can signal vascular occlusion. Warning signs, what to do at once, hyaluronidase and ultrasound-guided treatment, and access in Taiwan.',
    },
    'blog/iud-hair-loss.html': {
        'title': 'Does an IUD Cause Hair Loss? Hormonal vs Copper IUDs (2026 JAAD Study)',
        'desc': 'A 2026 JAAD study of about 29,000 matched pairs found no excess hair loss diagnoses with hormonal vs copper IUDs. What it means, its limits, other causes.',
    },
    'blog/atopic-dermatitis-child-growth.html': {
        'title': 'Can Atopic Dermatitis Affect a Child\'s Growth? What a 2026 Dupilumab Study Shows',
        'desc': 'Can severe eczema slow a child\'s growth? A 2026 JAAD post hoc dupilumab analysis: what it shows, its limits, and how to monitor height and sleep.',
    },
    'blog/refractory-atopic-dermatitis-workup.html': {
        'title': 'Atopic Dermatitis That Won\'t Improve: Could It Be Something Else? Testing for Adults With Stubborn Eczema',
        'desc': 'Adult eczema not improving despite proper treatment? It may be contact allergy, scabies, tinea or, rarely, lymphoma. What the 2026 AAD guideline advises.',
    },
    'blog/pemphigoid-elderly-eczema.html': {
        'title': 'Elderly “Eczema” That Won\'t Clear: Could It Be Pemphigoid Without Blisters?',
        'desc': 'An older adult\'s itchy rash that lasts for months is not always eczema. Pemphigoid can occur without blisters; a 2026 JAAD study shows the warning signs.',
    },
    'blog/jaad-monthly-2026-11.html': {
        'title': 'Dermatology Journal Monthly, JAAD November 2026: 13 studies critically appraised',
        'desc': 'A dermatologist-level appraisal of 13 papers from the November 2026 issue of JAAD: growth in severe pediatric AD, the AAD refractory-AD testing guideline, real-world JAK inhibitors in alopecia areata, nonbullous pemphigoid, PJP prophylaxis, Merkel cell carcinoma radiotherapy and more.',
    },
    # SEO_AUDIT B1 — 4 articles whose auto-derived titles ran >70 chars.
    # Each rewritten ≤65 chars so Google SERP doesn't ellipsize.
    'blog/skin-biopsy-excision.html': {
        'title': 'Skin biopsy & tumor excision — guide & post-op care',
        'desc': 'Patient-friendly dermatology guide to skin biopsy and tumor excision: indications, technique, post-op wound care, scar care, and follow-up. Integrates AAD biopsy guideline.',
    },
    'blog/rosacea-myths.html': {
        'title': 'Rosacea myths — phenotypes, treatment ladder, Demodex',
        'desc': 'Rosacea myth-busting: subtype identification, ETR vs PPR vs phymatous vs ocular, treatment ladder (topical metronidazole / ivermectin / brimonidine, oral doxycycline, laser), Demodex correlation.',
    },
}

EN_BANNER = '''<div id="dn-en-banner" style="background:var(--ac-soft);border-bottom:1px solid var(--border);padding:9px 18px;text-align:center;font-size:12px;color:var(--ink-2);font-family:var(--sans);line-height:1.5;font-weight:600">
  English version. Prefer Traditional Chinese?
  <a href="#" id="dn-en-banner-zh" style="margin-left:8px;color:var(--ac);font-weight:700;text-decoration:underline">Switch to Chinese</a>
</div>'''

EN_LANG_BOOTSTRAP = '<script defer src="/assets/inline/en-locale-banner.js"></script>'

FALLBACK_EN_DESC = (
    'Plain-language dermatology patient education by Dr. Yi-Jia Chen, '
    'summarized from medical literature and clinical guidelines.'
)


class DataEnRenderer(HTMLParser):
    """Render bilingual copy, keeping marked catalogue fields as plain text."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.out: list[str] = []
        self.active: dict[str, object] | None = None

    def _emit(self, text: str) -> None:
        if self.active is None:
            self.out.append(text)

    def handle_starttag(self, tag, attrs):
        start = self.get_starttag_text()
        data_en = next((value or '' for name, value in attrs if name == 'data-en'), None)
        if self.active is not None:
            if tag == self.active['tag']:
                self.active['depth'] = int(self.active['depth']) + 1
            return
        if data_en is not None:
            self.active = {'tag': tag, 'depth': 1, 'start': start, 'en': data_en,
                           'text_only': any(name == 'data-dn-text-only' for name, _ in attrs)}
            return
        self.out.append(start)

    def handle_startendtag(self, tag, attrs):
        self._emit(self.get_starttag_text())

    def handle_endtag(self, tag):
        if self.active is not None:
            if tag == self.active['tag']:
                self.active['depth'] = int(self.active['depth']) - 1
                if self.active['depth'] == 0:
                    self.out.append(str(self.active['start']))
                    # Python's HTMLParser already decodes HTML entities in
                    # attribute values, so '&lt; 2 yr' arrives here as '< 2 yr'.
                    # Re-escape lone '<' that doesn't start an HTML tag so the
                    # html5validator does not flag "Bad character ' ' after '<'".
                    en_text = str(self.active['en'])
                    if self.active['text_only']:
                        en_text = html_lib.escape(en_text, quote=False)
                    else:
                        en_text = re.sub(r'<(?![a-zA-Z!/?])', '&lt;', en_text)
                    self.out.append(en_text)
                    self.out.append(f'</{tag}>')
                    self.active = None
            return
        self.out.append(f'</{tag}>')

    def handle_data(self, data):
        self._emit(data)

    def handle_entityref(self, name):
        self._emit(f'&{name};')

    def handle_charref(self, name):
        self._emit(f'&#{name};')

    def handle_comment(self, data):
        self._emit(f'<!--{data}-->')

    def handle_decl(self, decl):
        self._emit(f'<!{decl}>')

    def handle_pi(self, data):
        self._emit(f'<?{data}>')

    def render(self, src: str) -> str:
        self.feed(src)
        self.close()
        return ''.join(self.out)


def _translate_svg_text(svg_block: str) -> str:
    """Translate <text> and <title> elements inside an SVG that carry data-en.

    The main `apply_data_en` STASHES SVG blocks to keep their bytes intact
    (HTMLParser would lowercase tags like linearGradient). But that means
    `<text data-en="...">Chinese</text>` and `<title data-en="...">Chinese
    </title>` inside SVG never get translated when we want a static EN
    mirror. This helper does a targeted swap on these tags: keeps the
    attrs, swaps inner content with data-en value. SVG-other tags untouched.

    2026-05-25 — extended to <title> as well (was only <text>).
    """
    def repl_text(m: re.Match[str]) -> str:
        attrs = m.group('attrs')
        de = re.search(r'data-en="([^"]*)"', attrs)
        if not de:
            return m.group(0)
        en = de.group(1)
        en = re.sub(r'<(?![a-zA-Z!/?])', '&lt;', en)
        return f'<text{attrs}>{en}</text>'

    def repl_title(m: re.Match[str]) -> str:
        attrs = m.group('attrs')
        de = re.search(r'data-en="([^"]*)"', attrs)
        if not de:
            return m.group(0)
        en = de.group(1)
        en = re.sub(r'<(?![a-zA-Z!/?])', '&lt;', en)
        return f'<title{attrs}>{en}</title>'

    svg_block = re.sub(
        r'<text(?P<attrs>[^>]*\bdata-en="[^"]*"[^>]*)>(?P<inner>[^<]+)</text>',
        repl_text,
        svg_block,
    )
    svg_block = re.sub(
        r'<title(?P<attrs>[^>]*\bdata-en="[^"]*"[^>]*)>(?P<inner>[^<]+)</title>',
        repl_title,
        svg_block,
    )
    return svg_block


# zh-only links and sections (e.g. the band pointing at the zh-only /exam section) are
# dropped from the mirror instead of translated. The first closing tag must close the
# element, so a section with another section inside, or any other tag, fails.
ZH_ONLY_RE = re.compile(r'<(a|section)\s[^>]*?\bdata-dn-zh-only(?:="")?[\s>](?:(?!<\1\b)[\s\S])*?</\1>', re.I)


def strip_zh_only(src: str) -> str:
    out = ZH_ONLY_RE.sub('', src)
    if 'data-dn-zh-only' in out:
        raise ValueError('data-dn-zh-only is supported only on <a> and unnested <section> elements')
    return out


def apply_data_en(src: str) -> str:
    protected: list[str] = []

    def stash(match: re.Match[str]) -> str:
        # Pre-translate <text data-en> inside the SVG before stashing.
        block = _translate_svg_text(match.group(0))
        protected.append(block)
        return f'__DN_EN_PROTECTED_BLOCK_{len(protected) - 1}__'

    # HTMLParser lowercases foreign-content end tags such as linearGradient.
    # Keep SVG/script/style bytes intact and only render bilingual HTML around them.
    # 2026-05-24 — but BEFORE stashing SVG, swap any `<text data-en>` inner
    # content with the EN value so EN mirror figures show English labels.
    guarded = re.sub(r'<(svg|script|style)\b[\s\S]*?</\1>', stash, src, flags=re.I)
    rendered = DataEnRenderer().render(guarded)
    for index, block in enumerate(protected):
        rendered = rendered.replace(f'__DN_EN_PROTECTED_BLOCK_{index}__', block)
    return rendered


def prefer_static_english_blocks(src: str) -> str:
    """For /en/ pages, remove hidden Chinese article bodies when proseEn exists.

    Pattern A articles ship a fully-rendered English mirror inside
    `<div id="proseEn">`; we drop the Chinese half so search crawlers see EN.
    Pattern B articles (newer style) keep `proseEn` empty and rely on
    in-place data-zh/data-en swapping inside `proseZh`. For those, KEEP the
    proseZh body — apply_data_en will rewrite each tagged element below.
    Detect via empty-or-whitespace-only proseEn block.

    Accepts both legacy `class="prose"` and bilingual `class="prose-zh"` /
    `class="prose-en"` wrappers (2026-05-24 — older regex missed bilingual
    articles like isotretinoin-patient, leaving 2300+ CJK chars visible on
    the EN mirror's proseZh block while the fully-translated proseEn block
    stayed hidden via display:none).
    """

    # 2026-05-25 — allow HTML comments inside the proseEn block when
    # detecting "empty" (some articles have placeholder `<!-- EN body goes
    # here -->` style markers). Otherwise the script incorrectly classifies
    # them as Pattern A (= keeps both proseZh+proseEn) and doubles CJK.
    proseEn_empty = re.search(
        r'<div\s+id="proseEn"\s+class="prose(?:-en)?"[^>]*>\s*(?:<!--[\s\S]*?-->\s*)*</div>',
        src,
        flags=re.I,
    )
    if not proseEn_empty:
        # Drop entire proseZh block (replace with empty) AND strip the
        # display:none from proseEn so it becomes the visible body. Two-step
        # rewrite, accepting both legacy `prose` and bilingual `prose-zh|en`.
        # Step 1: remove the proseZh content.
        src = re.sub(
            r'<div\s+id="proseZh"\s+class="prose(?:-zh)?">[\s\S]*?(?=<div\s+id="proseEn"\s+class="prose(?:-en)?")',
            '',
            src,
            count=1,
            flags=re.I,
        )
        # Step 2: unhide proseEn (strip the inline display:none if present).
        src = re.sub(
            r'(<div\s+id="proseEn"\s+class="prose(?:-en)?")\s+style="display:none;?"',
            r'\1',
            src,
            count=1,
            flags=re.I,
        )
        # Step 3: the shared reading script (phone drawings, text size,
        # outline) looks for class "prose". Keep prose-en too: the article's
        # own styles (bullets, headings) are written for it.
        src = re.sub(r'(<div\s+id="proseEn"\s+class=")prose-en"', r'\1prose prose-en"', src, count=1, flags=re.I)
    src = re.sub(r'(<div\s+class="ad-slot"[^>]*>)廣告位(</div>)', r'\1Ad slot\2', src)
    src = re.sub(r'(<div\s+class="ad-slot"[^>]*>)廣告位 · AdSense(</div>)', r'\1Ad slot · AdSense\2', src)
    src = src.replace('aria-label="主導覽"', 'aria-label="Main navigation"')
    src = src.replace('aria-label="搜尋"', 'aria-label="Search"')
    src = src.replace('aria-label="搜尋症狀、疾病或藥名"', 'aria-label="Search symptoms, conditions or medicines"')
    src = src.replace('aria-label="依問題找文章"', 'aria-label="Browse by question"')
    src = src.replace('aria-label="比較表格，可左右捲動"', 'aria-label="Comparison table; scroll horizontally"')
    src = src.replace('placeholder="例如：杜避炎 打多久"', 'placeholder="For example: dupilumab duration"')
    src = src.replace('placeholder="搜尋詞彙（中英皆可）— 例如 \'PASI\'、\'生物製劑\'、\'IL-17\'..."',
                      'placeholder="Search terms — e.g. \'PASI\', \'biologics\', \'IL-17\'..."')
    src = src.replace('title="搜尋文章 (Cmd/Ctrl + K)"', 'title="Search articles (Cmd/Ctrl + K)"')
    src = src.replace('aria-label="贊助本站"', 'aria-label="Support this site"')
    src = src.replace('title="街口轉帳支持作者"', 'title="Support this site"')
    src = src.replace('aria-label="切換暗色模式"', 'aria-label="Toggle dark mode"')
    src = src.replace('title="切換亮 / 暗"', 'title="Toggle light / dark"')
    src = src.replace('aria-label="開啟選單"', 'aria-label="Open menu"')
    src = src.replace('title="語言切換"', 'title="Language"')
    src = src.replace('>跳到主內容</a>', '>Skip to main content</a>')
    return src


EN_PRIVACY_ARTICLE = '''<main id="main-content">
<section class="pt-12 sm:pt-16 pb-6"><div class="max-w-3xl mx-auto px-5 sm:px-8"><div class="text-[11px] uppercase tracking-[.24em] text-teal-700 font-semibold">Site Policy</div><h1 class="font-display font-bold text-[34px] sm:text-[42px] mt-3 leading-tight">Privacy Policy</h1><p class="mt-4 text-[13px] text-ink-500">Last updated: December 27, 2026</p></div></section>
<article class="max-w-3xl mx-auto px-5 sm:px-8 mb-16"><div id="proseEn" class="prose">
<p>Welcome to ChenDermatologist. This policy explains what information may be collected when you use this website, how it is used, and what choices you have.</p>
<h2>1. Information and Browser Storage</h2>
<h3>1-1 Information You Provide</h3>
<p>Public reading does not require an account or your name, national ID number or medical record. Author sign-in, drafts and media are separate management functions. If you use the footer email link to contact us, the information you send is processed through the email service.</p>
<h3>1-2 Technical Data</h3>
<p>Vercel hosts this website. When pages and third-party resources load, providers may receive IP addresses, browser information, page paths, timestamps and other technical data needed to operate, secure and maintain the services. Processing and retention differ by service; see the relevant privacy notices.</p>
<h3>1-3 Cookies and Local Storage</h3>
<p>The first-party <code>dn_lang</code> cookie remembers your language choice for 365 days. Browser storage remembers language, theme, font size, read articles, reading position, and your answers and study progress in the exam section. Author drafts may also be stored locally in the browser used for editing. GA4 may use identifiers and cookies as described below. The Microsoft Clarity script is currently disabled.</p>
<p>You can clear cookies and site storage or block third-party cookies in your browser. Preferences and reading memory may reset; authors should confirm that drafts are saved before clearing local storage.</p>
<h2>2. Third-Party Services</h2>
<h3>2-1 Google Analytics 4 (GA4)</h3>
<p>This website uses GA4 for page views, reading progress and site navigation to improve content and reading. Custom analytics events do not include the search terms you enter; page and link URLs sent by those events omit query strings and fragments. GA4 may still process cookies, technical identifiers, device information and coarse location data. This does not mean that all analytics data is fully anonymous. See the <a href="https://policies.google.com/privacy" target="_blank" rel="noopener noreferrer">Google Privacy Policy</a>.</p>
<h3>2-2 Microsoft Clarity (Disabled)</h3>
<p>This website currently does not load Microsoft Clarity or enable its click recording or session replay. Stopping the script does not automatically delete data already held by the service. See the <a href="https://privacy.microsoft.com/privacystatement" target="_blank" rel="noopener noreferrer">Microsoft Privacy Statement</a> for information about the provider's data handling.</p>
<h3>2-3 Search Console and Webmaster Tools</h3>
<p>Google Search Console and Bing Webmaster Tools verify site ownership, submit sitemaps and report search performance. Using these management tools does not require readers to provide personal information to this website.</p>
<h3>2-4 Google Fonts and Local CSS</h3>
<p>Fonts may be loaded from Google Fonts. The main site styling is served from local CSS files and no longer depends on the Tailwind CDN. Google Fonts may receive your IP address when font resources are requested.</p>
<h3>2-5 Vercel Speed Insights</h3>
<p>This website uses Speed Insights for loading, interaction and layout-stability measurements. Vercel describes data points such as page paths, device and browser types, country and Web Vitals, without reconstructing browsing sessions across pages. This differs from general hosting logs. See the <a href="https://vercel.com/docs/speed-insights/privacy-policy" target="_blank" rel="noopener noreferrer">Speed Insights privacy documentation</a>.</p>
<h3>2-6 Advertising Status</h3>
<p>This website currently has no ads and loads no advertising scripts.</p>
<h2>3. How We Handle Information</h2>
<ul><li>We do not sell, rent or trade your personal data.</li><li>Reading public articles does not require medical records, symptom descriptions or photographs.</li><li>If you email us, we may reply by email. Reading articles alone does not provide us with your email address.</li></ul>
<h2>4. Your Choices</h2>
<p>For access, correction, deletion or processing questions, use the email link in the website footer. For third-party processing and opt-out options, consult each provider's privacy information.</p>
<p>Clearing browser cookies and site storage removes preferences and identifiers on this device. It does not automatically delete data already sent to third-party services; requests for data held by providers follow their procedures.</p>
<h2>5. Children</h2>
<p>This website is intended for general educational reading. It does not knowingly collect personal information from children under 13.</p>
<h2>6. Updates</h2>
<p>This policy may be updated when services, laws or technical settings change. Material changes will be reflected on this page.</p>
<h2>7. Contact</h2>
<p>For privacy questions, use the footer email link. The <a href="/en/about">About page</a> explains the site's educational purpose.</p>
</div></article></main>'''


def replace_privacy_body(src: str) -> str:
    if '<main id="main-content">' not in src:
        return src
    return re.sub(r'<main id="main-content">[\s\S]*?</main>', EN_PRIVACY_ARTICLE, src, count=1, flags=re.I)


# 2026-05-31 — memoize the per-link filesystem existence checks. They are
# pure for the duration of a build run (the source tree is static while we
# generate the /en/ mirror — these only stat SOURCE files, never the en/
# outputs we write), and rewrite_en_internal_links() calls them once per
# internal link per page (~3.6k os.path.exists calls/build, ~150 unique
# paths). lru_cache collapses that to one stat per unique path. Output is
# byte-identical; CI (_run_quality.py build) verifies.
import functools as _ft


@functools.lru_cache(maxsize=8192)
def local_html_exists(path: str) -> bool:
    clean = path.split('?', 1)[0].split('#', 1)[0]
    if clean == '/':
        return os.path.exists(os.path.join(ROOT, 'index.html'))
    if clean.endswith('/'):
        return os.path.exists(os.path.join(ROOT, clean.strip('/'), 'index.html'))
    rel = clean.lstrip('/').replace('/', os.sep)
    return (
        os.path.exists(os.path.join(ROOT, rel + '.html'))
        or os.path.exists(os.path.join(ROOT, rel, 'index.html'))
    )


@functools.lru_cache(maxsize=8192)
def en_mirror_exists(path: str) -> bool:
    clean = path.split('?', 1)[0].split('#', 1)[0]
    if clean == '/':
        return True
    if clean == '/en' or clean.startswith('/en/'):
        return True
    if clean.endswith('/'):
        source = os.path.join(ROOT, clean.strip('/'), 'index.html')
        return os.path.exists(source)

    rel = clean.lstrip('/')
    if rel.endswith('.html'):
        rel = rel[:-5]
    if rel.split('/', 1)[0] in NO_EN_MIRROR_DIRS:
        return False
    if rel.startswith('exam/'):
        return os.path.exists(os.path.join(ROOT, rel + '.html'))
    # No-slash directory form (e.g. /blog, /tools) → <dir>/index.html.
    # Needed since nav links use the canonical no-trailing-slash form
    # (trailingSlash:false); without this the EN rewriter would leave a
    # /blog link pointing at the ZH tree.
    if os.path.isdir(os.path.join(ROOT, rel)) and \
            os.path.exists(os.path.join(ROOT, rel, 'index.html')):
        return True
    source_file = rel + '.html'
    if '/' not in rel:
        return os.path.exists(os.path.join(ROOT, source_file)) and source_file not in SKIP
    if rel.startswith('blog/'):
        blog_file = rel.split('/', 1)[1] + '.html'
        return os.path.exists(os.path.join(ROOT, 'blog', blog_file))
    return False


def to_en_path(path: str) -> str:
    if path == '/':
        return '/en'
    if path == '/en' or path.startswith('/en/'):
        return path
    return '/en' + path


GLOBAL_ENTITY_FRAGMENTS = ('#physician', '#person', '#organization', '#website', '#logo')
LD_BLOCK_RE = re.compile(r'(<script\b[^>]*application/ld\+json[^>]*>)([\s\S]*?)(</script\s*>)', re.I)


def localize_page_urls(src: str, zh_canonical_path: str, en_canonical_path: str) -> str:
    """DECISIONS D-26: the English page's own JSON-LD URLs name the English URL.

    In every JSON-LD block, the zh page's URL (bare or with a page fragment such
    as #webpage / #article) becomes the English URL, and BreadcrumbList items
    that have an English mirror point into /en. Site-wide entities (/about#physician,
    /#website, the site root as WebSite url ...) stay shared between languages,
    like the zh-Hans mirror (_gen_hans_pages.rewrite_jsonld_urls).
    """
    zh_url = DOMAIN + zh_canonical_path
    en_url = DOMAIN + en_canonical_path

    def own_url(m: re.Match[str]) -> str:
        frag = m.group(1) or ''
        if frag in GLOBAL_ENTITY_FRAGMENTS:
            return m.group(0)
        return '"' + en_url + frag + '"'

    def crumb(m: re.Match[str]) -> str:
        route = m.group(2)[len(DOMAIN):] or '/'
        if not (route == '/' or (local_html_exists(route) and en_mirror_exists(route))):
            return m.group(0)
        return m.group(1) + '"' + DOMAIN + to_en_path(route.rstrip('/') or '/') + '"'

    def block(m: re.Match[str]) -> str:
        body = m.group(2)
        if zh_canonical_path != '/':
            body = re.sub('"' + re.escape(zh_url) + r'(#[^"]*)?"', own_url, body)
        body = re.sub(r'("item"\s*:\s*)"(' + re.escape(DOMAIN) + r'[^"#?]*)"', crumb, body)
        return m.group(1) + body + m.group(3)

    return LD_BLOCK_RE.sub(block, src)


def rewrite_en_internal_links(src: str) -> str:
    """Keep English pages on the English mirror for local page links."""

    def patch(match: re.Match[str]) -> str:
        prefix, quote, href = match.groups()
        if not href.startswith('/') or href.startswith('//') or href.startswith('/en/'):
            return match.group(0)
        path, suffix = href, ''
        for marker in ('#', '?'):
            if marker in path:
                path, tail = path.split(marker, 1)
                suffix = marker + tail
                break
        if not local_html_exists(path) or not en_mirror_exists(path):
            return match.group(0)
        return prefix + quote + to_en_path(path) + suffix + quote

    return re.sub(r'(<a\b[^>]*\bhref=)(["\'])([^"\']+)\2', patch, src, flags=re.I)


def strip_tags(src: str) -> str:
    src = re.sub(r'<script\b[\s\S]*?</script>', ' ', src, flags=re.I)
    src = re.sub(r'<style\b[\s\S]*?</style>', ' ', src, flags=re.I)
    src = re.sub(r'<svg\b[\s\S]*?</svg>', ' ', src, flags=re.I)
    src = re.sub(r'<[^>]+>', ' ', src)
    return re.sub(r'\s+', ' ', html_lib.unescape(src)).strip()


# 2026-05-17 \u2014 elements with data-en="..." get their textContent swapped
# to English at runtime by DN.applyTextOnly(). For visible_cjk_count
# (used to gate EN-indexable status) we should NOT count text inside
# such elements \u2014 what the EN reader actually sees is the data-en value,
# not the zh fallback baked into HTML.
#
# 2026-05-25 \u2014 the old regex-based _DATA_EN_BLOCK_RE matcher was wrong
# on nested same-tag content (e.g., `<div data-en="..."><div>ZH</div></div>`
# closes at the first inner </div>, leaving the outer wrapper's ZH text
# uncounted-as-stripped). Result: AD-overview and dupilumab-long-term-
# maintenance kept being marked noindex even after all visible CJK was
# translated away. Switch to a DOM-aware counter: parse the HTML and walk
# the tree, skipping descendants of any element with data-en.
class _VisibleCJKCounter(HTMLParser):
    _VOID = frozenset({'area', 'base', 'br', 'col', 'embed', 'hr', 'img',
                       'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_tags: list[str] = []
        self.count = 0
        self._cjk_re = re.compile(r'[\u4e00-\u9fff]')

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        # HTML void elements have no descendants or matching end tag.
        if tag in self._VOID:
            return
        if (self._skip_tags or tag in {'script', 'style', 'svg'}
                or any(name == 'data-en' for name, _ in attrs)):
            self._skip_tags.append(tag)

    def handle_endtag(self, tag: str) -> None:
        # An unrelated closing tag must not release a translated subtree.
        for index in range(len(self._skip_tags) - 1, -1, -1):
            if self._skip_tags[index] == tag:
                del self._skip_tags[index:]
                return

    def handle_data(self, data: str) -> None:
        if not self._skip_tags:
            self.count += len(self._cjk_re.findall(data))


def visible_cjk_count(src: str) -> int:
    """Estimate untranslated CJK for the English generation quality guard.

    Excludes script/style/svg and subtrees carrying an English data-en value.
    This source-level estimate is not a browser visibility measurement.
    """
    counter = _VisibleCJKCounter()
    try:
        counter.feed(src)
        counter.close()
    except Exception:
        # Fall back to the regex-based estimator if parsing breaks
        return len(re.findall(r'[\u4e00-\u9fff]', strip_tags(src)))
    return counter.count


def has_cjk(src: str) -> bool:
    return bool(re.search(r'[\u4e00-\u9fff]', src or ''))


def first_text(pattern: str, src: str) -> str:
    m = re.search(pattern, src, re.I | re.S)
    return strip_tags(m.group(1)) if m else ''


def _english_only_from_h1(src: str) -> str:
    """Extract the EN-equivalent text of <h1>.

    The <h1> in source often mixes raw Chinese (first half) + a
    <span data-zh="..." data-en="...">trailing</span>. apply_data_en
    only translates spans with data-en, leaving the first half zh.
    For meta-extraction purposes we want the EN equivalent if it
    can be assembled — concatenate every data-en attr inside h1.
    Falls back to plain stripped text (which may still be hybrid).
    """
    m = re.search(r'<h1\b[^>]*>([\s\S]*?)</h1>', src, re.I)
    if not m:
        return ''
    inner = m.group(1)
    en_parts: list[str] = []
    # If h1 itself has data-en attribute
    h1_open_m = re.match(r'<h1\b([^>]*)>', m.group(0), re.I)
    if h1_open_m:
        de_m = re.search(r'data-en="([^"]*)"', h1_open_m.group(1))
        if de_m and not has_cjk(de_m.group(1)):
            return strip_tags(de_m.group(1)).strip()
    # Otherwise concatenate every nested element's data-en
    for de_m in re.finditer(r'data-en="([^"]*)"', inner):
        v = de_m.group(1)
        if v and not has_cjk(v):
            en_parts.append(strip_tags(v).strip())
    if en_parts:
        return ' — '.join(en_parts)
    return first_text(r'<h1\b[^>]*>([\s\S]*?)</h1>', src)


def derive_meta(src: str, override: dict[str, str] | None) -> tuple[str, str]:
    h1 = _english_only_from_h1(src)
    title = (override or {}).get('title') or (h1 + ' | ChenDermatologist' if h1 else '')
    if not title or has_cjk(title):
        title = 'Dermatology Patient Education | ChenDermatologist'
    if len(title) > 72:
        title = title[:69].rsplit(' ', 1)[0].rstrip(' ,.;:|-') + '…'

    lead = (override or {}).get('desc') or ''
    # Case-insensitive search on the original string (str.lower() can change
    # the length, e.g. 'İ', which would shift the index into src).
    h1_m = re.search(r'</h1>', src, re.I)
    h1_pos = h1_m.start() if h1_m else -1
    if not lead and h1_pos >= 0:
        # Scan up to the first 3 <p> tags after </h1>. For each:
        # 1) prefer the <p>'s own data-en if present and non-CJK
        # 2) otherwise concatenate every nested data-en non-CJK value
        # 3) otherwise fall through to the raw text (which may be CJK)
        tail = src[h1_pos:]
        for p_m in list(re.finditer(r'<p\b([^>]*)>([\s\S]*?)</p>', tail, re.I))[:3]:
            attrs = p_m.group(1)
            inner = p_m.group(2)
            # Own data-en
            attr_de = re.search(r'data-en="([^"]*)"', attrs)
            if attr_de and not has_cjk(attr_de.group(1)):
                lead = attr_de.group(1)
                break
            # Nested data-en concatenation
            nested = [m.group(1) for m in re.finditer(r'data-en="([^"]*)"', inner) if not has_cjk(m.group(1))]
            if nested:
                candidate = ' '.join(strip_tags(x) for x in nested if x.strip())
                if candidate and not has_cjk(candidate):
                    lead = candidate
                    break
            # Fall through to plain text
            raw = strip_tags(inner)
            if raw and not has_cjk(raw):
                lead = raw
                break
    if not lead or has_cjk(lead):
        lead = (override or {}).get('desc') or FALLBACK_EN_DESC
    desc = re.sub(r'\s+', ' ', lead).strip()
    if len(desc) > 170:
        desc = desc[:167].rsplit(' ', 1)[0].rstrip(' ,.;:') + '...'
    if len(desc) < 80:
        desc = (desc + ' ' + FALLBACK_EN_DESC).strip()
        if len(desc) > 170:
            desc = desc[:167].rsplit(' ', 1)[0].rstrip(' ,.;:') + '...'
    return title, desc


def set_meta(src: str, title: str, desc: str) -> str:
    esc_title = html_lib.escape(title, quote=False)
    esc_desc = html_lib.escape(desc, quote=True)
    # lambda replacement (not f-string) so a backslash/digit in the title text
    # can't be parsed as a regex backreference — same guard as the description
    # + og/twitter fields below (a raw f-string here was the last unguarded one).
    src = re.sub(r'<title>[\s\S]*?</title>',
                 lambda m: f'<title>{esc_title}</title>',
                 src, count=1, flags=re.I)
    # 2026-05-17 — use lambda replacement to bypass backreference parsing.
    # esc_desc / esc_title can contain digits like "8 Acne Myths" which combined
    # with the leading r'\1' became `\18` = invalid group reference 18.
    src = re.sub(r'(<meta\s+name="description"\s+content=")[^"]*(")',
                 lambda m: m.group(1) + esc_desc + m.group(2),
                 src, count=1, flags=re.I)
    for field, value in (
        ('og:title', title),
        ('og:description', desc),
        ('twitter:title', title),
        ('twitter:description', desc),
    ):
        src = re.sub(
            rf'(<meta\s+(?:property|name)="{re.escape(field)}"\s+content=")[^"]*(")',
            lambda m: m.group(1) + html_lib.escape(value, quote=True) + m.group(2),
            src,
            count=1,
            flags=re.I,
        )
    # 2026-05-24 — additional meta fields that previously kept ZH content in
    # the /en/ mirror and showed up as raw CJK to GoogleBot + screen-readers.
    # All replace ALL occurrences (count not capped) because OG/twitter pairs
    # often appear twice (open-graph block + dn-og-extras block).
    EN_AUTHOR = 'Dr. Yi-Jia Chen · ChenDermatologist'
    EN_AUTHOR_NAME = 'Dr. Yi-Jia Chen'
    # author meta — replace ZH "陳翊嘉醫師 · ChenDermatologist" forms.
    src = re.sub(
        r'(<meta\s+name="author"\s+content=")[^"]*(")',
        lambda m: m.group(1) + html_lib.escape(EN_AUTHOR, quote=True) + m.group(2),
        src,
        flags=re.I,
    )
    # twitter:data2 = "Written by" value — canonical EN author name.
    src = re.sub(
        r'(<meta\s+name="twitter:data2"\s+content=")[^"]*(")',
        lambda m: m.group(1) + html_lib.escape(EN_AUTHOR_NAME, quote=True) + m.group(2),
        src,
        flags=re.I,
    )
    # og:image:alt + twitter:image:alt — use article EN title as alt text.
    for field in ('og:image:alt', 'twitter:image:alt'):
        src = re.sub(
            rf'(<meta\s+(?:property|name)="{re.escape(field)}"\s+content=")[^"]*(")',
            lambda m: m.group(1) + html_lib.escape(title, quote=True) + m.group(2),
            src,
            flags=re.I,
        )
    # article:tag — articles typically have TWO `<meta property="article:tag">`
    # entries (ZH + EN). On the EN mirror strip the ZH one (any tag whose
    # content contains CJK characters). Run twice to handle adjacent matches.
    cjk_tag_re = re.compile(
        r'<meta\s+property="article:tag"\s+content="[^"]*[一-鿿][^"]*"\s*/?>\s*',
        re.I,
    )
    for _ in range(3):
        new = cjk_tag_re.sub('', src)
        if new == src:
            break
        src = new
    # name="keywords" — comma-separated list often mixes ZH + EN keywords.
    # Drop the CJK-bearing entries, keep the EN ones. If nothing EN survives,
    # fall back to a minimal generic list (Google ignores meta keywords for
    # ranking, but lint/auditors flag CJK in /en/).
    def _clean_keywords(m: re.Match) -> str:
        content = m.group(2)
        parts = [k.strip() for k in content.split(',')]
        en_parts = [k for k in parts if k and not re.search(r'[一-鿿]', k)]
        if not en_parts:
            en_parts = ['dermatology', 'patient education']
        return m.group(1) + ', '.join(en_parts) + m.group(3)
    src = re.sub(
        r'(<meta\s+name="keywords"\s+content=")([^"]*)(")',
        _clean_keywords,
        src,
        flags=re.I,
    )
    return src


def set_noindex(src: str) -> str:
    # 2026-05-18 — include max-image-preview:large + max-snippet:-1 even
    # on noindex pages. Reason: if the page is later flipped to indexable
    # (e.g. translation backfilled), Google sees the SERP directives
    # immediately on the next crawl. Costs nothing on a noindex page.
    content = 'noindex,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1'
    if re.search(r'<meta\s+name="robots"\s+content="[^"]*"', src, re.I):
        src = re.sub(
            r'(<meta\s+name="robots"\s+content=")[^"]*(")',
            r'\1' + content + r'\2',
            src,
            count=1,
            flags=re.I,
        )
    else:
        src = src.replace('</head>', f'<meta name="robots" content="{content}" /></head>', 1)
    # Keep the AdSense account meta off a page we are deliberately de-indexing.
    # CODE_REVIEW TD-51e — this one is LIVE (measured: it matches on 61 of the
    # 64 EN pages, and removes it here). Two sibling regexes that used to follow
    # were not: they stripped inline and external <script> tags referencing the
    # tracker domains, from the era when the GA4/Clarity/AdSense loader was an
    # inline block in every page. The loader now lives in
    # /assets/inline/analytics-loader.js and no HTML carries a tracker domain —
    # measured 0 matches across all 64 EN pages — so they were removed. The
    # comment they carried ("_check_third_party.py forbids loading AdSense /
    # GA4 / Clarity on noindex pages") was itself stale: that rule is now
    # ads-only and is enforced against the resolved loader, not against
    # substrings in the HTML (TD-51a).
    src = re.sub(
        r'<meta\s+name="google-adsense-account"[^>]*/?>',
        '',
        src,
        flags=re.I,
    )
    return src


def is_noindex(src: str) -> bool:
    m = re.search(r'<meta\s+name="robots"\s+content="([^"]*)"', src, re.I)
    return bool(m and 'noindex' in m.group(1).lower())


def hreflang_cluster(zh_canonical_path: str, en_canonical_path: str | None, *,
                     ko_canonical_path: str | None = None, ja_canonical_path: str | None = None) -> str:
    # DECISIONS D-26 (2026-12-13, supersedes D-17): every language version is
    # indexed on its own. The cluster lists each version that exists and is
    # indexable -- zh-Hant (also x-default and zh-Hant-TW), the English mirror
    # when the caller passes its path (callers pass None for a missing or
    # noindex English page), and the generated zh-Hans mirror (D-24) -- and
    # every version carries this same cluster, so the annotations stay
    # reciprocal. The zh-Hans copy inherits the zh-Hant source's cluster;
    # the exam generator (_gen_exam.py) calls this for /exam/** as well.
    # LANG_PREF_SCRIPT follows the cluster because it reads it.
    links = [
        f'<link rel="alternate" hreflang="x-default" href="{DOMAIN}{zh_canonical_path}" />',
        f'<link rel="alternate" hreflang="zh-Hant" href="{DOMAIN}{zh_canonical_path}" />',
        f'<link rel="alternate" hreflang="zh-Hant-TW" href="{DOMAIN}{zh_canonical_path}" />',
    ]
    if en_canonical_path:
        links.append(f'<link rel="alternate" hreflang="en" href="{DOMAIN}{en_canonical_path}" />')
    # The Korean version: /ko/exam/** when the exam generator passes its path
    # (D-28), otherwise a published Korean site page (D-29, _ko_site.py).
    if ko_canonical_path is None:
        from _ko_site import ko_route_if_published
        ko_canonical_path = ko_route_if_published(zh_canonical_path)
    if ko_canonical_path:
        links.append(f'<link rel="alternate" hreflang="ko" href="{DOMAIN}{ko_canonical_path}" />')
    # The Japanese version, by the same rule (D-30).
    if ja_canonical_path is None:
        from _ko_site import ko_route_if_published
        ja_canonical_path = ko_route_if_published(zh_canonical_path, lang='ja')
    if ja_canonical_path:
        links.append(f'<link rel="alternate" hreflang="ja" href="{DOMAIN}{ja_canonical_path}" />')
    if has_hans_mirror(zh_canonical_path):
        links.append(f'<link rel="alternate" hreflang="zh-Hans" href="{DOMAIN}{hans_route_for(zh_canonical_path)}" />')
    if has_hans_mirror(zh_canonical_path) or ko_canonical_path or ja_canonical_path:
        links.append(LANG_PREF_SCRIPT)
    return '\n'.join(links)


# DECISIONS D-24 — remembered explicit language choice. Runs in <head> before
# the body paints. Only a choice the reader made (language menu or suggestion
# bar in blog-shared.js writes `dn_lang_choice`) moves them between zh-Hant and
# zh-Hans, only when they arrive from outside the site (a same-site referrer
# means they followed a link on purpose), and only to the alternate this page
# declares. Crawlers carry no stored choice, so they are never redirected; no
# user-agent or Accept-Language sniffing is involved. English is never an
# automatic target (D-24: English is only suggested, never switched to);
# Korean (D-28) and Japanese (D-30) are, like zh-Hans (D-26(2)).
LANG_PREF_SCRIPT = (
    # html.dn-lazy: a plain visit lays the page out in steps (DN.layoutInSteps, blog-shared.js).
    # Not with a #fragment or a link to a passage (#:~:text=, which location.hash hides), a reload
    # or going back: those need every position at once. Only in Chromium (activationStart), the one
    # engine tested: it names the passage link in n.name and holds the place while heights change.
    "<script id=\"dn-lang-pref\">(function(){try{var n=performance.getEntriesByType('navigation')[0];"
    "if(n&&n.activationStart>=0&&n.type==='navigate'&&!location.hash&&!/:~:/.test(n.name))document.documentElement.classList.add('dn-lazy')}catch(e){}"
    "try{var c=localStorage.getItem('dn_lang_choice'),"
    "d=document.documentElement.lang,h=d==='zh-Hans'?'hans':/^zh/i.test(d)?'zh':/^(ko|ja)$/.test(d)?d:'';"
    "if(!/^(zh|hans|ko|ja)$/.test(c)||!h||c===h)return;var r=document.referrer;"
    "if(r&&new URL(r).host===location.host)return;"
    "var a=document.querySelector('link[hreflang=\"'+(c==='hans'?'zh-Hans':c==='zh'?'zh-Hant':c)+'\"]');"
    "if(!a)return;var u=new URL(a.href);"
    "if(u.host!==location.host&&u.host!=='chendermatologist.com')return;"
    "if(u.pathname!==location.pathname)location.replace(u.pathname+location.search+location.hash)"
    "}catch(e){}})();</script>"
)


def replace_hreflang_cluster(src: str, cluster: str | None) -> str:
    pattern = (r'(<link\s+rel="alternate"\s+hreflang="[^"]*"\s+href="[^"]*"\s*/?>\s*)+'
               r'(?:<script id="dn-lang-pref">[^<]*</script>\s*)?')
    if re.search(pattern, src, re.I):
        return re.sub(pattern, (cluster + '\n') if cluster else '', src, count=1, flags=re.I)
    if cluster:
        return src.replace('</head>', cluster + '\n</head>', 1)
    return src


def extract_faqs(src: str) -> list[dict[str, object]]:
    faqs = []
    for m in re.finditer(r'(<details\b[^>]*>)([\s\S]*?)</details>', src, re.I):
        attrs = attributes(m.group(1))
        # Reading controls and article background are disclosure UI, not FAQ.
        if ('dn-article-details' in attrs.get('class', '').split() or
                attrs.get('id') in {'dn-reading-settings', 'dn-article-details'}):
            continue
        body = m.group(2)
        sm = re.search(r'<summary\b[^>]*>([\s\S]*?)</summary>', body, re.I)
        if not sm:
            continue
        q = strip_tags(sm.group(1))
        a = strip_tags(body[:sm.start()] + body[sm.end():])
        if q and a and not has_cjk(q + a) and len(a) > 10:
            faqs.append({
                '@type': 'Question',
                'name': q,
                'acceptedAnswer': {'@type': 'Answer', 'text': a[:5000]},
            })
    return faqs


def localize_jsonld(src: str, title: str, desc: str) -> str:
    faqs = extract_faqs(src)

    def patch_block(match):
        opening_tag = match.group(1)  # full opening tag, e.g. `<script type="..." id="dn-citations">`
        raw = match.group(2)
        try:
            obj = json.loads(raw)
        except Exception:
            return match.group(0)

        if isinstance(obj, dict):
            typ = obj.get('@type')
            if typ == 'FAQPage':
                if not faqs:
                    return ''
                obj['mainEntity'] = faqs
            if typ == 'BreadcrumbList':
                items = obj.get('itemListElement') or []
                for item in items:
                    if not isinstance(item, dict):
                        continue
                    item_url = item.get('item', '')
                    if item.get('position') == 1:
                        item['name'] = 'Home'
                    elif item_url.endswith('/dashboard'):
                        item['name'] = 'Skin disease in numbers'
                    elif item_url.endswith('/blog/') or item.get('position') == 2:
                        item['name'] = 'Articles'
                    else:
                        item['name'] = title.split('|')[0].strip()
            if 'inLanguage' in obj:
                obj['inLanguage'] = 'en'
            if typ in {'Article', 'BlogPosting', 'MedicalScholarlyArticle', 'MedicalWebPage', 'WebPage'}:
                if 'headline' in obj:
                    obj['headline'] = title
                if 'name' in obj:
                    obj['name'] = title
                if 'description' in obj:
                    obj['description'] = desc

        # Preserve the original opening tag so attributes like
        # id="dn-citations" / id="dn-drug-schema" survive mirroring. Without
        # this, _normalize_citations.py + _normalize_drug_schema.py can't
        # find the existing block on subsequent runs and inject duplicates.
        # JSON strings may contain HTML-like author text. Keep raw-text script
        # delimiters escaped after localization, without changing JSON values.
        encoded = script_json(obj)
        return opening_tag + encoded + '</script>'

    return re.sub(
        r'(<script\s+type="application/ld\+json"[^>]*>)([\s\S]*?)</script>',
        patch_block, src, flags=re.I,
    )


# 2026-05-24 — aria-label translations for SVG figures and other elements
# whose ZH aria-label would otherwise be announced to EN screen-reader
# users. Only translates aria-label values that exactly match a key here;
# unrecognized ZH aria-labels are left as-is (better than a wrong gloss).
ARIA_LABEL_TRANSLATIONS: dict[str, str] = {
    "健保給付表": "NHI coverage table",
    "手腳病灶 × 甲狀腺疾病 2x2 風險矩陣":
        "2x2 risk matrix: hand/foot lesions × thyroid disease — adjusted hazard ratios for vitiligo relapse",
    "患者篩選流程圖":
        "Patient screening flow diagram for the Chang Gung database vitiligo cohort",
    "PDT 三要素與分子機轉：光敏劑 + 光 + 氧氣 → ROS → 細胞凋亡 / 血管損傷 / 免疫活化":
        "PDT three essential elements and molecular mechanism: photosensitizer + light + oxygen → ROS → apoptosis / vascular damage / immune activation",
    "ALA 與 MAL 經 heme 合成路徑代謝為 PpIX 的示意":
        "Schematic: ALA and MAL metabolism via the heme biosynthesis pathway to PpIX",
    "藍光、綠光、紅光與紅外光在皮膚的穿透深度比較":
        "Comparison of penetration depth in skin: blue light, green light, red light, and near-infrared",
    "PDT 12 適應症按證據等級階梯":
        "PDT 12 indications ranked by evidence level on a tiered ladder",
    "PDT 疼痛管理策略階梯":
        "PDT pain-management strategy ladder",
    "疥蟲生命週期與隧道圖：雌蟲在角質層挖隧道產卵，3-4 天孵化，2-3 週成蟲，整個週期 2-3 週":
        "Scabies mite life cycle and burrow diagram: female mite tunnels in stratum corneum and lays eggs; eggs hatch in 3-4 days; adult in 2-3 weeks; full cycle 2-3 weeks",
    "嚴重疥瘡兩型對照圖：廣泛型 profuse scabies 是疥蟲擴散到頭背等不典型部位的紅斑脫屑；結痂型 crusted scabies 是免疫低下患者皮膚出現像乾癬般厚痂、內含數千隻疥蟲":
        "Comparison of two severe scabies subtypes: profuse scabies (mites spread to atypical sites like head and back with erythematous scaling) versus crusted scabies (hyperkeratotic crusted plaques with thousands of mites)",
    "嚴重疥瘡標準治療時程圖：Day 0 ivermectin 200 μg/kg + permethrin 全身塗抹、Day 7 同上、Day 14 ivermectin、Day 18-21 顯微鏡複查、Day 28 治癒判定":
        "Severe scabies standard treatment schedule: Day 0 ivermectin 200 μg/kg + permethrin head-to-toe; Day 7 repeat; Day 14 ivermectin; daily emollient",
    "三組 EASI / SCORAD / pruritus NRS 在 T0、T1、T2 三時間點的柱狀比較圖：長期組第 52 週下降最多；短期組停藥後維持但不再進步；減量組介於兩者之間":
        "Three side-by-side bar charts (EASI / SCORAD / pruritus NRS) at three time points T0 / T1 / T2: the long-term q2w arm shows the greatest decrease by week 52; the short-term arm maintains effect after stopping but does not improve further.",
    "Kaplan-Meier 風格曲線示意：長期 q2w 組 52 週累積無復發率明顯高於短期與減量兩組，部分長期組病人 300 天以上仍無復發":
        "Kaplan-Meier-style curve: cumulative relapse-free rate at 52 weeks is markedly higher in the long-term q2w arm than in the short-term or tapering arms; some long-term patients remain relapse-free beyond 300 days.",
    "五種異位性皮膚炎表型示意圖：classic 對稱屈側、廣泛苔癬化、廣泛發炎、錢幣狀濕疹樣、痒疹結節樣":
        "Five atopic dermatitis phenotypes: classic symmetric flexural, generalized lichenified, generalized inflammatory, nummular eczema-like, and prurigo nodular-like.",
    "Herrera 2026 JAAD：semaglutide / tirzepatide 各種掉髮新發風險 forest plot":
        "Herrera 2026 JAAD: forest plot of relative risks for various new-onset hair-loss types in semaglutide / tirzepatide users",
    "Hill 2026 JAAD：GLP-1 / GIP 對疤痕性禿髮患者各種治療使用率 forest plot":
        "Hill 2026 JAAD: forest plot of treatment-utilization rates for scarring alopecia patients on GLP-1 / GIP",
    "兩篇研究 2x2 概念圖：族群 × 結果":
        "2x2 concept matrix of the two studies: population × outcome",
    "GLP-1RA 對毛囊的雙路徑機轉假說":
        "GLP-1RA dual-pathway hypothesis on hair follicle",
    "GLP-1RA 使用後新發掉髮 RR 隨時間累積":
        "New-onset hair-loss RR accumulating over time after GLP-1RA initiation",
    "口腔黏膜三類分佈圖：硬顎與牙齦為角化的咀嚼性黏膜（粉紅），頰、舌腹、口底、軟顎為非角化的鬆軟黏膜（米黃），舌背與唇紅為特化黏膜（橘紅）":
        "Oral mucosa zones (3 types): keratinized masticatory mucosa over hard palate and gingiva (pink); non-keratinized lining mucosa over buccal, ventral tongue, floor of mouth, and soft palate (cream); specialized mucosa over dorsal tongue and lip vermilion (orange-red).",
    "6 種口腔黏膜疾病示意圖：口腔扁平苔癬白色蕾絲紋路、復發性口瘡圓形潰瘍、口腔白斑均勻白色斑塊、類天疱瘡牙齦剝離與血皰、光線性唇炎下唇粗糙、口腔黑色素斑":
        "6 oral mucosal diseases at a glance: oral lichen planus (white lacy reticulations), recurrent aphthous stomatitis (round ulcer), oral leukoplakia (uniform white patch), mucous membrane pemphigoid (desquamative gingivitis with blood blisters), actinic cheilitis (rough lower lip), and oral melanotic macule.",
    "口腔症狀分流決策圖：依症狀類型導向牙科、皮膚科或口腔外科／耳鼻喉科":
        "Oral symptom triage decision flow: by symptom type, route to dentistry, dermatology, or oral & maxillofacial surgery / ENT.",
    "口腔切片器械與兩種切片技術示意圖：punch trephine 環形切片與 15 號刀片條狀切片":
        "Oral biopsy instruments and two techniques: punch trephine (circular biopsy) and #15 blade (strip biopsy).",
    "USPSTF 證據評級熱度圖：12 列篩檢項目 × 4 個生物製劑類別。深綠 B = 建議；淺綠 C = 個別考量；橘 D = 不建議；灰 I = 證據不足。TNF-α 在結核（B）與 HBV（C）為主要建議；IL-17 在念珠菌與 IBD（C）為主要建議；IL-12/23、IL-23 p19 幾乎全 D；HIV 全 I":
        "USPSTF evidence-grade summary: 12 screening rows across 4 biologic classes. Green B = recommended; uncolored C = case-by-case; red D = not recommended; gray I = insufficient evidence. TNF-α has the most stringent annual TB + HBV recommendations; IL-17 highlights mucocutaneous fungal infection and IBD considerations; IL-12/23 and IL-23 p19 are mostly D; HIV is I.",
    "慢性 B 肝乾癬病人接受生物製劑的 reactivation 風險柱狀比較：未抗病毒預防約 26%、抗病毒預防（entecavir 或 tenofovir）約 7.7%；secukinumab + 預防、ustekinumab + 預防在現有資料中無復活個案；TNF-α 仍有少數復活個案":
        "Bar chart of biologic-associated HBV reactivation risk in psoriasis patients with chronic HBV carriage: 26% without antiviral prophylaxis; 7.7% with antiviral prophylaxis (entecavir or tenofovir); secukinumab + prophylaxis and ustekinumab + prophylaxis show no reactivation cases in current data; TNF-α inhibitors have the most reactivation events.",
    "生物製劑類別決策樹：拿到哪一支生物製劑、要做哪些篩檢與門診詢問。TNF-α → 結核每年 + B 肝；IL-12/23 與 IL-23 → 依個別風險；IL-17 → 問口腔念珠菌 + 腸道症狀。":
        "Biologic class decision tree: required screening and mechanism-of-action questions before initiating any biologic. TNF-α → strict annual TB + HBV screening; IL-12/23 and IL-23 → individual-risk based; IL-17 → mucocutaneous fungal infection prophylaxis + IBD considerations.",
    # Chart descriptions approved by the doctor 2026-12-13 (full-site English, D-26).
    '三種化膿性汗腺炎生物製劑作用標的示意圖：adalimumab 抑制 TNF-α、secukinumab 抑制 IL-17A、bimekizumab 同時抑制 IL-17A 與 IL-17F；HS 隧道高度表現 IL-17 家族細胞激素。':
        'Diagram of the targets of three hidradenitis suppurativa biologics: adalimumab blocks TNF-α, secukinumab blocks IL-17A, and bimekizumab blocks both IL-17A and IL-17F; HS tunnels strongly express IL-17 family cytokines.',
    'BE-HEARD I 與 II 第 16 週 HiSCR 50 達標比例長條圖：BE-HEARD I 每 2 週組 48%、每 4 週組 45%、安慰劑 29%；BE-HEARD II 每 2 週組 52%、每 4 週組 54%、安慰劑 32%。':
        'Bar chart of HiSCR50 response at week 16 in BE-HEARD I and II: BE-HEARD I every-2-weeks 48%, every-4-weeks 45%, placebo 29%; BE-HEARD II every-2-weeks 52%, every-4-weeks 54%, placebo 32%.',
    '五種異位性皮膚炎表現型示意圖：classic 對稱屈側、廣泛苔蘚化、廣泛發炎、錢幣狀濕疹樣、結節性癢疹樣':
        'Diagram of five atopic dermatitis phenotypes: classic symmetric flexural, generalized lichenified, generalized inflammatory, nummular eczema-like, and prurigo nodularis-like.',
    '圓禿 JAK 抑制劑第一、二、三線達標率長條圖：第一種 SALT≤20 為 35.8%、SALT≤10 為 27.4%；第二種 48.8% 與 32.6%；第三種 52.4% 與 38.1%，顯示換藥後達標比例不降反升。':
        'Bar chart of response rates for the first, second and third JAK inhibitor in alopecia areata: first SALT≤20 35.8% and SALT≤10 27.4%; second 48.8% and 32.6%; third 52.4% and 38.1% — response rates did not fall after switching, they rose.',
    '換第二種 JAK 抑制劑達標 SALT≤20 的預測因子森林圖：第一種有反應校正後 OR 3.33（顯著）、家族史 OR 0.30（不顯著）、第一種療程≥18月為趨勢（不顯著）。':
        'Forest plot of predictors of reaching SALT≤20 on a second JAK inhibitor: response to the first agent, adjusted OR 3.33 (significant); family history OR 0.30 (not significant); first course ≥18 months, a trend (not significant).',
    '換藥路徑達標率長條圖：tofacitinib→ritlecitinib 87.5%（n=9）、baricitinib→tofacitinib 100%（n=4）、tofacitinib→baricitinib 51.0%（n=59）、baricitinib→ritlecitinib 42.9%（n=20）、tofacitinib→upadacitinib 0%（n=3）。':
        'Bar chart of response rates by switching sequence: tofacitinib→ritlecitinib 87.5% (n=9), baricitinib→tofacitinib 100% (n=4), tofacitinib→baricitinib 51.0% (n=59), baricitinib→ritlecitinib 42.9% (n=20), tofacitinib→upadacitinib 0% (n=3).',
    '指甲乾癬 6 大常見徵象示意圖：凹點、甲床油滴變色、甲床剝離、甲下角化、指甲碎裂變形、線狀出血，分別標示來自甲基質或甲床的侵犯。':
        'Diagram of six common signs of nail psoriasis: pitting, oil-drop discoloration, onycholysis, subungual hyperkeratosis, crumbling and deformity, and splinter hemorrhages, each marked as nail-matrix or nail-bed involvement.',
    '指甲乾癬病灶內注射示意圖：先做手指神經阻斷麻醉，再依病灶來源把藥注射到甲基質或甲床，藥物在基質形成緩釋 depot。':
        'Diagram of intralesional injection for nail psoriasis: a digital nerve block first, then the drug injected into the nail matrix or nail bed depending on where the lesion arises; in the matrix the drug forms a slow-release depot.',
    '慢性 B 肝乾癬病人接受生物製劑的再活化風險柱狀比較：未抗病毒預防約 26%、抗病毒預防（entecavir 或 tenofovir）約 7.7%；secukinumab + 預防、ustekinumab + 預防在現有資料中無復活個案；TNF-α 仍有少數復活個案':
        'Bar chart comparing hepatitis B reactivation risk in psoriasis patients with chronic hepatitis B on biologics: about 26% without antiviral prophylaxis and about 7.7% with prophylaxis (entecavir or tenofovir); no reactivation in the available data with secukinumab or ustekinumab plus prophylaxis; a few cases still occurred with TNF-α inhibitors.',
    'Spironolactone 治療 ≥45 歲女性的高血鉀風險矩陣：以年齡（45-64 vs ≥65）與共病（無 vs ≥1 項）分為 4 格，最低風險 6.3% 在「45-64 + 無共病」格，最高風險 28.1% 在「≥65 + ≥1 共病」格。':
        'Hyperkalemia risk matrix for spironolactone in women aged ≥45: four cells by age (45–64 vs ≥65) and comorbidity (none vs ≥1); lowest risk 6.3% in "45–64, no comorbidity", highest 28.1% in "≥65, ≥1 comorbidity".',
    'Spironolactone 高血鉀時序圖：起始後 1-4 週（研究分析窗，與仿單建議的 1 週內首次追蹤相近）398 人中實際只有 3 人（0.8%）出現高血鉀；平均高血鉀在 20.5 個月才出現；可能誘因為脫水、新增共病、新增藥物。':
        "Timeline of hyperkalemia on spironolactone: weeks 1–4 after starting (the study's analysis window, close to the label's advice to check within the first week) saw hyperkalemia in only 3 of 398 patients (0.8%); on average hyperkalemia appeared at 20.5 months; possible triggers were dehydration, a new comorbidity or a new drug.",
    'Spironolactone 合併 LDOM 副作用頻率長條圖：多毛 12.3%、姿態性低血壓 12.0%、月經異常 7.4%、水腫 4.6%、頭痛 4.2%、乳房脹痛 4.2%、起疹 3.5%、心悸 3.0%。':
        'Bar chart of side-effect frequency with spironolactone plus low-dose oral minoxidil: hypertrichosis 12.3%, orthostatic hypotension 12.0%, menstrual irregularity 7.4%, edema 4.6%, headache 4.2%, breast tenderness 4.2%, rash 3.5%, palpitations 3.0%.',
    # Glossary search box (2026-12-13).
    '搜尋醫學詞彙': 'Search the glossary',
}


def translate_aria_labels(src: str) -> str:
    """Swap ZH aria-label values for known EN translations."""
    def repl(m: re.Match) -> str:
        label = m.group(1)
        # Extraction parses HTML attributes into decoded labels. Keep legacy
        # raw-entity keys first, then accept the same decoded dictionary value.
        en = ARIA_LABEL_TRANSLATIONS.get(label) or ARIA_LABEL_TRANSLATIONS.get(html_lib.unescape(label))
        if en:
            return f'aria-label="{html_lib.escape(en, quote=True)}"'
        return m.group(0)
    return re.sub(r'aria-label="([^"]+)"', repl, src)


# 2026-05-25 — the EN hub page (en/blog/index.html) had
# Blog / CollectionPage JSON-LD whose `name`/`description`/`url` were still
# ZH, falsely advertising the EN page as Chinese content. Swap to clean
# EN equivalents during the EN mirror generation.
EN_HUB_JSONLD_SWAPS: dict[str, str] = {
    # blog/index.html → en/blog/index.html: Blog @type
    '{"@context":"https://schema.org","@type":"Blog","name":"ChenDermatologist 部落格","url":"https://chendermatologist.com/blog/","description":"陳翊嘉醫師（皮膚科）整理的皮膚科衛教文章。","publisher":{"@type":"Person","name":"陳翊嘉 醫師","url":"https://chendermatologist.com/"}}':
        '{"@context":"https://schema.org","@type":"Blog","name":"ChenDermatologist Blog","url":"https://chendermatologist.com/blog","description":"Plain-language dermatology articles by Dr. Yi-Jia Chen.","inLanguage":"en","publisher":{"@type":"Person","name":"Dr. Yi-Jia Chen","url":"https://chendermatologist.com/"}}',
}


def translate_hub_jsonld(src: str) -> str:
    """Replace ZH Blog/CollectionPage JSON-LD on EN hub pages with EN."""
    for zh, en in EN_HUB_JSONLD_SWAPS.items():
        if zh in src:
            src = src.replace(zh, en)
    return src


def chinese_fragment_map(source: str, english: str) -> dict[str, str]:
    """Map explicit EN identities or generated provenance to primary IDs.

    Hidden proseEn IDs must not appear as Chinese destinations. Ambiguous
    names and unrelated IDs are retained rather than guessed by heading order.
    """
    tags = list(iter_tags(mask_inert_regions(blank_script_style(source))))
    english_ranges = []
    for index, (start, opening) in enumerate(tags):
        if opening.startswith('</') or attributes(opening).get('id') != 'proseEn':
            continue
        depth = 1
        for stop, closing in tags[index + 1:]:
            if tag_name(closing) == tag_name(opening):
                depth += -1 if closing.startswith('</') else 1
            if depth == 0:
                english_ranges.append((start, stop + len(closing)))
                break
    primary = {html_lib.unescape(attributes(tag)['id']) for position, tag in tags
               if not tag.startswith('</') and 'id' in attributes(tag)
               and not any(start <= position < stop for start, stop in english_ranges)}
    result = {}
    for _, tag in iter_tags(mask_inert_regions(blank_script_style(english))):
        attrs = attributes(tag)
        ident = html_lib.unescape(attrs.get('id', ''))
        if not ident or ident in primary:
            continue
        generated_source = html_lib.unescape(attrs.get('data-dn-heading-id', '')) if tag_name(tag) == 'h2' else ''
        choices = {candidate for candidate in
                   (generated_source,
                    ident[3:] if ident.startswith('en-') else '',
                    ident[:-3] if ident.endswith('-en') else '')
                   if candidate in primary}
        if len(choices) == 1:
            result[ident] = choices.pop()
    return result


def add_chinese_fragment_aliases(english: str, fragments: dict[str, str]) -> str:
    """Keep explicit primary heading fragments usable in the English mirror.

    Never rename authored English IDs, guess by heading order, insert HTML
    into SVG, or choose between multiple English destinations for one ID.
    Empty aliases work with native fragment navigation even without JS.
    """
    tags = list(iter_tags(mask_inert_regions(blank_script_style(english))))
    existing = {html_lib.unescape(attributes(tag).get('id', '')) for _, tag in tags if not tag.startswith('</')}
    destinations = {}
    for english_id, primary_id in fragments.items():
        destinations.setdefault(primary_id, []).append(english_id)
    edits = []
    inert_depth = {'template': 0, 'svg': 0, 'math': 0}
    for position, tag in tags:
        name = tag_name(tag)
        if name in inert_depth:
            if tag.startswith('</'):
                inert_depth[name] = max(0, inert_depth[name] - 1)
            elif not tag.rstrip().endswith('/>'):
                inert_depth[name] += 1
            continue
        if any(inert_depth.values()):
            continue
        if tag.startswith('</') or tag_name(tag) not in {'h2', 'h3', 'h4'}:
            continue
        english_id = html_lib.unescape(attributes(tag).get('id', ''))
        primary_id = fragments.get(english_id)
        if not primary_id or primary_id in existing or destinations[primary_id] != [english_id]:
            continue
        alias = ('<span id="' + html_lib.escape(primary_id, quote=True)
                 + '" class="dn-locale-anchor" aria-hidden="true" data-pagefind-ignore></span>')
        edits.append((position, alias))
        existing.add(primary_id)
    for position, alias in reversed(edits):
        english = english[:position] + alias + english[position:]
    return english


# Text that page scripts add after load (diagrams, calculators, author card).
RUNTIME_SOURCE = '_en_runtime.js'
RUNTIME_TABLE = 'data/en/runtime.json'
RUNTIME_FILE = 'assets/en/en-runtime.js'
RUNTIME_MARK = '/*EN_RUNTIME_DATA*/{}'


@functools.lru_cache(maxsize=1)
def runtime_script() -> str:
    engine = Path(ROOT, RUNTIME_SOURCE).read_text(encoding='utf-8')
    if engine.count(RUNTIME_MARK) != 1:
        raise SystemExit(f'{RUNTIME_SOURCE} must hold the marker {RUNTIME_MARK!r} once')
    table = json.loads(Path(ROOT, RUNTIME_TABLE).read_text(encoding='utf-8'))
    text = json.dumps(dict(sorted(table.items())), ensure_ascii=False, separators=(',', ':'))
    # Inside a script: keep "</script" and U+2028/2029 from ending or breaking it.
    text = text.replace('</', '<\\/').replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')
    return (f'// Generated by _gen_en_pages.py from {RUNTIME_SOURCE} and {RUNTIME_TABLE}. Do not edit.\n'
            + engine.replace(RUNTIME_MARK, text))


def add_runtime_script(src: str) -> str:
    """Before blog-shared.js: deferred scripts run in document order, so it
    watches everything the page scripts add."""
    version = hashlib.sha256(runtime_script().encode('utf-8')).hexdigest()[:10]
    tag = f'<script defer src="/{RUNTIME_FILE}?v={version}"></script>\n'
    out, n = re.subn(r'(?=<script\s+src="/blog/blog-shared(?:\.min)?\.js)', lambda m: tag, src, count=1)
    if n != 1:
        raise SystemExit('an English article has no blog-shared.js to anchor its runtime')
    return out


def transform(src: str, zh_canonical_path: str, en_canonical_path: str, source_rel: str | None = None) -> str:
    s = apply_data_en(strip_zh_only(src))
    s = translate_aria_labels(s)
    s = translate_hub_jsonld(s)
    s = prefer_static_english_blocks(s)
    if en_canonical_path.startswith('/en/blog/'):
        # Rebuild copied ZH navigation against the selected EN prose before
        # language-quality checks and before standalone mirror output is used.
        from _normalize_reading_shell import normalize as normalize_reading_shell
        s = normalize_reading_shell(s, english=True)
    if source_rel == 'privacy.html':
        s = replace_privacy_body(s)
    en_title, en_desc = derive_meta(s, EN_OG_OVERRIDES.get(source_rel or ''))
    uses_generic_meta = (
        en_title == 'Dermatology Patient Education | ChenDermatologist'
        or en_desc == FALLBACK_EN_DESC
    )
    s = set_meta(s, en_title, en_desc)
    s = localize_jsonld(s, en_title, en_desc)
    # The physician reviewed the Chinese page, not this translation (D-35).
    s = LD_BLOCK_RE.sub(lambda m: m.group(1) + drop_review_claims(m.group(2)) + m.group(3), s)
    # 2026-05-17 — user opted in to EN indexing. Default is now INDEXABLE;
    # we only force noindex when the EN page fails a quality guard:
    #   - generic meta (title/desc still has zh fallback)
    #   - too much visible CJK left after applyTextOnly (means data-en
    #     translations are missing for big chunks; that page renders as zh
    #     in English locale → low-quality penalty risk)
    # When a specific slug needs to stay noindex (e.g. an in-progress
    # translation), add it to EN_NOINDEX_BLOCKLIST below.
    #
    # 2026-05-26 — added EN_INDEX_ALLOWLIST for explicitly bilingual reference
    # pages (Mandarin↔English glossary, calculator tools listing the Chinese
    # generic name alongside English term, EN homepage hub). These trip the
    # 500-CJK threshold by design but the title/description/structured data
    # are still pure English — Google's Search Console kept flagging them as
    # "Excluded by noindex tag", which was technically correct but blocked
    # the entire /en/ subtree from earning crawl signal via the EN home hub.
    # The generic-meta guard still applies (a page with fallback title/desc
    # stays noindex even if allowlisted — that's a stronger quality signal).
    EN_NOINDEX_BLOCKLIST: set[str] = set()
    EN_INDEX_ALLOWLIST: set[str] = {
        'index.html',     # EN homepage hub
        'tools.html',     # Clinical calculator landing (PASI/DLQI/SCORAD…)
        'glossary.html',  # Mandarin↔English dermatology glossary
    }
    blocked = (source_rel or '') in EN_NOINDEX_BLOCKLIST
    allow_high_cjk = (source_rel or '') in EN_INDEX_ALLOWLIST
    if blocked or uses_generic_meta or (not allow_high_cjk and visible_cjk_count(s) > 500):
        s = set_noindex(s)

    s = re.sub(r'<html\s+lang="[^"]*"', '<html lang="en"', s, count=1)

    # DECISIONS D-26 (supersedes D-17): the English page is indexed on its own,
    # so its canonical and og:url name the English URL itself. The page-level
    # JSON-LD URLs follow (localize_page_urls below; _normalize_schema.py
    # --include-en and _localize_en_jsonld.py keep them on the canonical).
    new_canonical = f'{DOMAIN}{en_canonical_path}'
    # CODE_REVIEW — lambda replacement (not a raw f-string) so a backslash or
    # digit sequence in new_canonical can't be parsed as a regex backreference.
    s = re.sub(
        r'<link\s+rel="canonical"\s+href="[^"]*"\s*/?>',
        lambda m: f'<link rel="canonical" href="{new_canonical}" />',
        s,
        count=1,
    )
    s = re.sub(
        r'(<meta\s+property="og:url"\s+content=")[^"]*(")',
        lambda m: m.group(1) + new_canonical + m.group(2),
        s,
        count=1,
        flags=re.I,
    )
    s = localize_page_urls(s, zh_canonical_path, en_canonical_path)

    s = replace_hreflang_cluster(s, None if is_noindex(s) else hreflang_cluster(zh_canonical_path, en_canonical_path))

    s = re.sub(
        r'(<script\s+src="/blog/blog-shared(?:\.min)?\.js[^"]*"[^>]*></script>)',
        EN_LANG_BOOTSTRAP + '\n\\1',
        s,
    )
    if en_canonical_path.startswith('/en/blog/'):
        s = add_runtime_script(s)
    s = rewrite_en_internal_links(s)

    fragment_map = chinese_fragment_map(src, s)
    s = add_chinese_fragment_aliases(s, fragment_map)
    fragments = html_lib.escape(json.dumps(fragment_map, ensure_ascii=False), quote=True)
    banner = EN_BANNER.replace('href="#"', 'href="' + html_lib.escape(zh_canonical_path, quote=True) + '" data-dn-zh-fragments="' + fragments + '"', 1)
    if '<main id="main-content">' in s:
        s = s.replace('<main id="main-content">', '<main id="main-content">\n' + banner, 1)
    else:
        s = re.sub(r'(</header>)', lambda m: m.group(1) + '\n' + banner, s, count=1)

    s = re.sub(r'<meta property="og:locale" content="[^"]*" ?/?>', '<meta property="og:locale" content="en_US" />', s, count=1)
    s = re.sub(r'<meta property="og:locale:alternate" content="[^"]*" ?/?>', '<meta property="og:locale:alternate" content="zh_TW" />', s, count=1)
    # The zh home page's site name carries a Chinese tagline; English pages use the bare name.
    s = re.sub(r'(<meta property="og:site_name" content=")[^"]*[\u4e00-\u9fff][^"]*(")', r'\1ChenDermatologist\2', s)
    return s


def sync_source_hreflang(pairs: list[tuple[str, str, str]]) -> int:
    changed = 0
    for source_file, zh_canonical, en_canonical in pairs:
        en_file = os.path.join(ROOT, en_canonical.strip('/').replace('/', os.sep) + '.html')
        if not os.path.exists(en_file):
            # /en -> en/index.html, /en/blog -> en/blog/index.html
            en_file = os.path.join(ROOT, en_canonical.strip('/').replace('/', os.sep), 'index.html')
        # CODE_REVIEW — use Path.read_text() context-manager equivalent
        # so file handle is released immediately. Previous open(...).read()
        # leaked handles on long runs (60+ articles per call).
        en_indexable = False
        if os.path.exists(en_file):
            en_indexable = not is_noindex(Path(en_file).read_text(encoding='utf-8'))
        with open(source_file, 'r', encoding='utf-8') as fp:
            src = fp.read()
        # A noindex source (unpublished draft) is no cluster member (D-26), so it
        # carries no hreflang links, like its noindex English mirror.
        cluster = None if is_noindex(src) else hreflang_cluster(zh_canonical, en_canonical if en_indexable else None)
        next_src = replace_hreflang_cluster(src, cluster)
        if next_src != src:
            with open(source_file, 'w', encoding='utf-8') as fp:
                fp.write(next_src)
            changed += 1
    return changed


def get_unpublished_slugs() -> set[str]:
    """Read blog-shared.js and return slugs that have {unpublished:true} in
    the DN.ARTICLES catalog. Matches _gen_feeds.get_unpublished_slugs."""
    js_path = os.path.join(ROOT, 'blog', 'blog-shared.js')
    try:
        with open(js_path, 'r', encoding='utf-8') as fh:
            src = fh.read()
    except FileNotFoundError:
        return set()
    m = re.search(r"DN\.ARTICLES\s*=\s*\[([\s\S]*?)\];", src)
    if not m:
        return set()
    unpublished: set[str] = set()
    for line in m.group(1).splitlines():
        if not re.search(r"\bunpublished\s*:\s*true\b", line):
            continue
        slug_m = re.search(r"slug:'([^']+)'", line)
        if slug_m:
            unpublished.add(slug_m.group(1))
    return unpublished


def main() -> None:
    n = 0
    pairs: list[tuple[str, str, str]] = []
    en_dir = os.path.join(ROOT, 'en')
    blog_en_dir = os.path.join(en_dir, 'blog')
    os.makedirs(blog_en_dir, exist_ok=True)
    runtime = Path(ROOT, RUNTIME_FILE)
    runtime.parent.mkdir(parents=True, exist_ok=True)
    runtime.write_text(runtime_script(), encoding='utf-8', newline='\n')
    unpublished = get_unpublished_slugs()
    if unpublished:
        print(f'Skipping unpublished slugs from /en/ mirror: {sorted(unpublished)}')

    top_files = [f for f in os.listdir(ROOT) if f.endswith('.html') and f not in SKIP and not f.startswith('_')]
    for f in top_files:
        zh_path = os.path.join(ROOT, f)
        if f == 'index.html':
            zh_canonical = '/'
            en_canonical = '/en'
        else:
            stem = f[:-5]
            zh_canonical = '/' + stem
            en_canonical = '/en/' + stem
        with open(zh_path, 'r', encoding='utf-8') as fp:
            html = fp.read()
        en_html = transform(html, zh_canonical, en_canonical, source_rel=f)
        with open(os.path.join(en_dir, f), 'w', encoding='utf-8') as fp:
            fp.write(en_html)
        pairs.append((zh_path, zh_canonical, en_canonical))
        n += 1

    blog_dir = os.path.join(ROOT, 'blog')
    blog_files = [f for f in os.listdir(blog_dir) if f.endswith('.html')]
    for f in blog_files:
        # Always regenerate the EN mirror (even for unpublished articles).
        # Unpublished articles still need a /en/ URL because:
        #  (a) the homepage / index static HTML still links to them, and the
        #      internal-link audit would fail if the target page is missing;
        #  (b) admin can still navigate to the article; the runtime banner +
        #      hide-unpublished-cards CSS hide them from public listings.
        zh_path = os.path.join(blog_dir, f)
        if f == 'index.html':
            zh_canonical = '/blog'
            # 2026-05-25 — drop trailing slash to match (a) sitemap.xml
            # entry "/en/blog" (no slash) and (b) ZH canonical style. The
            # inconsistency caused _check_sitemap.py to fail on hreflang
            # vs canonical mismatch.
            en_canonical = '/en/blog'
        else:
            stem = f[:-5]
            zh_canonical = '/blog/' + stem
            en_canonical = '/en/blog/' + stem
        with open(zh_path, 'r', encoding='utf-8') as fp:
            html = fp.read()
        en_html = transform(html, zh_canonical, en_canonical, source_rel='blog/' + f)
        with open(os.path.join(blog_en_dir, f), 'w', encoding='utf-8') as fp:
            fp.write(en_html)
        pairs.append((zh_path, zh_canonical, en_canonical))
        n += 1

    # Resolve fragment links only after ALL mirrors exist, so results do not
    # depend on filesystem traversal order or the previous build's EN files.
    from _check_internal_links import calculator_anchors, needs_zh_fragment
    calculators, anchor_cache = calculator_anchors(), {}
    for target in sorted(Path(en_dir).rglob('*.html')):
        text = target.read_text(encoding='utf-8')
        def patch_fragment(match):
            prefix, quote, href = match.groups()
            if href.startswith('/en/') and needs_zh_fragment(href, anchor_cache, calculators):
                return prefix + quote + href[3:] + quote
            return match.group(0)
        text = re.sub(r'(<a\b[^>]*\bhref=)(["\'])([^"\']+)\2', patch_fragment, text, flags=re.I)
        target.write_text(text, encoding='utf-8')
    print(f'Generated {n} /en/ pages')
    changed = sync_source_hreflang(pairs)
    if changed:
        print(f'Updated hreflang clusters in {changed} source pages')


if __name__ == '__main__':
    main()
