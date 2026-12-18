"""Preflight semantic visual-to-transcript alignment audit for veraxi-ymmp scripts."""
import json
import re
import sys
from pathlib import Path

# Semantic keyword rules: asset_substr -> (required_any_keywords, forbidden_keywords)
ASSET_RULES = {
    "tenbai.png": (["転売", "オークション", "せどり"], []),
    "gacha.png": (["ガチャ", "運", "博打", "賭け"], []),
    "banzai.png": (["生き残", "成功", "順風", "100万", "最強", "独り占め", "広まった"], []),
    "bankrupt.png": (["夜逃げ"], []),
    "flying_money.png": (["億", "兆", "予算", "資金", "お金", "株", "年俸", "高すぎ"], []),
    "shazai.png": (["謝罪", "辞任", "本音", "契約", "免除", "スルー", "後悔"], []),
    "factory.png": (["工場", "製造", "TSMC", "Foundry"], []),
    "ai_robot.png": (["AI", "ChatGPT", "CUDA", "ディープラーニング"], []),
    "chart_down.png": (["赤字", "下落", "大惨敗", "捨て", "逃し", "逆転", "見送り"], []),
    "chart_up.png": (["売上", "利益", "成長", "伸び", "100倍", "波", "走り続け"], []),
    "shock_pc.png": (["PC", "グラボ", "GPU", "チップ", "CPU", "Mac", "交代", "ヤバ", "ルール", "ほんとう", "電源", "Intel HD", "3Dゲーム", "ファン", "ゴミ"], []),
    "smartphone_shock.png": (["スマホ", "iPhone", "携帯"], []),
    "handshake.png": (["救", "恩人", "契約", "決断", "協議", "出資"], []),
    "lightbulb.png": (["転機", "発見", "ひらめ", "流れが変わ", "走り続け"], []),
    "angry_boss.png": (["怒", "疑問", "反対", "プライド", "社内政治", "四角形", "決定打", "愚か", "見送り", "赤字", "損失", "SEC", "通知"], []),
    "meeting_sleep.png": (["大企業病", "社内政治", "管理職", "未来を逃"], []),
    "semiconductor.png": (["チップ", "NV1", "NV2", "NV3", "RIVA", "半導体", "プロセス", "四角形"], []),
    "engineer_pc.png": (["動画", "開発", "設計", "プログラム", "コード"], []),
    "kw_01.png": (["倒産", "30日", "危機", "生き残"], []),
    "kw_02.png": (["NVIDIA", "エヌビディア", "インテル", "Intel", "逆転"], ["中古ショップ", "安いPC", "グラボ積んでない"]),
    "kw_03.png": (["セガ", "入交", "500万ドル", "日本企業", "恩人", "NV2"], []),
    "kw_04.png": (["RIVA", "エミュレータ", "試作", "NV3", "背水の陣", "突貫開発"], []),
    "kw_05.png": (["CPU", "GPU", "作業員", "並列", "順番"], []),
    "kw_06.png": (["CUDA", "クーダ", "0億ドル", "汎用"], []),
    "kw_07.png": (["AlexNet", "画像認識", "ヒントン", "ルカン", "転機"], []),
    "kw_08.png": (["iPhone", "スマホ", "ジョブズ", "携帯電話", "オッテリーニ"], []),
    "kw_09.png": (["OpenAI", "Microsoft", "15%", "30%", "出資", "株"], []),
    "kw_10.png": (["2,159億", "1,201億", "529億", "売上", "利益", "決算"], []),
    "kw_11.png": (["大企業病", "プライド", "危機感", "逆転", "波を逃した"], []),
    "kw_12.png": (["ジェンスン", "フアン", "フラット", "辞任", "年俸"], []),
    "photo_sega_saturn": (["セガ", "NV1", "NV2", "チップ", "四角形", "ゲーム", "返品", "入交"], []),
    "photo_iphone": (["iPhone", "スマホ", "ジョブズ", "携帯電話", "オッテリーニ"], []),
    "photo_tsmc": (["TSMC", "AMD", "工場", "製造", "ファウンドリ", "IDM"], []),
    "photo_riva128": (["RIVA", "100万個", "GeForce", "開発", "試作"], []),
    "slide_06.png": (["NV1", "返品", "25万", "24万9千", "プログラミング", "機能"], []),
    "slide_07.png": (["DirectX", "三角形", "四角形", "標準"], []),
    "card_01_nv1_fail": (["NV1", "返品", "99.6", "25万", "24万9千", "孤立"], []),
    "card_02_cuda_bet": (["CUDA", "0億ドル", "市場", "投資", "株主"], []),
    "card_03_alexnet_100x": (["ヒントン", "ルカン", "ゴッドファーザー", "100倍", "スタンフォード"], []),
    "card_04_intel_miss_3x": (["インテル", "独走", "波", "愚か", "お金持ち"], []),
    "card_05_openai_15pct": (["OpenAI", "15%", "30%", "10億ドル", "協議"], []),
    "card_06_big_corp": (["大企業病", "社内政治", "管理職", "x86", "評価"], []),
    "card_07_intel_110b": (["110億", "GAAP", "Non-GAAP", "CHIPS", "Foundry", "赤字"], []),
    "card_08_sec_megaspeed": (["SEC", "Megaspeed", "対中", "規制", "内部統制", "10-Q"], []),
}


def audit_script(script_path: Path) -> list[str]:
    data = json.loads(script_path.read_text(encoding="utf-8-sig"))
    cuts = data if isinstance(data, list) else data.get("cuts", [])
    issues: list[str] = []
    seen_long: dict[str, int] = {}
    streak_img, streak_len = "", 0
    for i, c in enumerate(cuts):
        txt = c.get("text", "").strip()
        sp = c.get("character") or c.get("speaker") or ""
        img = c.get("image") or ""
        npc = c.get("npc_image") or ""

        if img and npc:
            issues.append(f"[{i:03d}] double-layer collision: image={img} AND npc_image={npc}")
        if sp == "春日部つむぎ" and (
            any(k in txt for k in ("のだ", "わよ", "ですわ"))
            or re.search(r"(?:だ|わ|の)[。！？]$", txt)
            or "だが" in txt
        ):
            issues.append(f"[{i:03d}] persona mismatch ({sp}): {txt[:40]}")
        elif sp == "四国めたん" and (
            any(k in txt for k in ("のだ", "っす"))
            or re.search(r"だ[。！？]", txt)
        ):
            issues.append(f"[{i:03d}] persona mismatch ({sp}): {txt[:40]}")
        elif sp == "ずんだもん" and (
            any(k in txt for k in ("っす", "ですわ", "のだぞ", "だぞ", "待つなのだ"))
            or re.search(r"ぞ[！？。]*$", txt)
        ):
            issues.append(f"[{i:03d}] persona mismatch ({sp}): {txt[:40]}")
        if any(bad in txt for bad in ("小売が動かず", "0億ドルに賭けた", "【", "】")):
            issues.append(f"[{i:03d}] translation-ese / AI-slop phrase: {txt[:40]}")
        tts = c.get("tts_text") or ""
        if " " in tts or "\u3000" in tts:
            issues.append(f"[{i:03d}] space in tts_text causes 0.35s VoiceVox pause: {tts[:40]}")
        if "なのだ" in txt and tts and "なのだ" not in tts:
            issues.append(f"[{i:03d}] tts_text dropped なのだ: {tts[:40]}")
        qp = script_path.parent / "audio" / f"{i:03d}_{sp}.query.json"
        if qp.exists():
            try:
                qdata = json.loads(qp.read_text(encoding="utf-8"))
                ph = ["".join(mm.get("text", "") for mm in ap.get("moras", [])) for ap in qdata.get("accent_phrases", [])]
                for k in range(len(ph) - 1):
                    if len(ph[k]) >= 3 and ph[k] == ph[k + 1]:
                        issues.append(f"[{i:03d}] duplicate spoken phrase in audio_query ({ph[k]}): {txt[:40]}")
                for k in range(len(ph) - 3):
                    if ph[k : k + 2] == ph[k + 2 : k + 4] and sum(len(x) for x in ph[k : k + 2]) >= 5:
                        issues.append(f"[{i:03d}] duplicate spoken 2-phrase in audio_query ({''.join(ph[k:k+2])}): {txt[:40]}")
            except Exception:
                pass

        if len(txt) >= 12:
            if txt in seen_long:
                issues.append(f"[{i:03d}] duplicate dialogue (same as {seen_long[txt]:03d}): {txt[:40]}")
            seen_long[txt] = i

        if img and img == streak_img:
            streak_len += 1
            if streak_len >= 4:
                issues.append(f"[{i:03d}] visual streak >=4x ({img})")
        else:
            streak_img, streak_len = img, (1 if img else 0)

        # Monotonic reveal guard: *_p1.png must NEVER follow its full .png
        if i > 0 and img.endswith("_p1.png"):
            prev_img = cuts[i - 1].get("image") or ""
            if prev_img == img.replace("_p1.png", ".png"):
                issues.append(f"[{i:03d}] backwards progressive reveal ({prev_img} -> {img})")

        if "kw_12" in img and i < int(len(cuts) * 0.75) and not any(k in txt for k in ("年俸", "辞任")):
            issues.append(f"[{i:03d}] premature 2026 spoiler ({img}): {txt[:40]}")

        # Strict question-cut spoiler guard: pure "?" questions (not "!?" reactions) must not introduce a new card_* / title_* / slide_*
        if i >= 18 and txt.endswith(("？", "のだ？", "のか？")) and not txt.endswith("！？") and img.startswith(("broll/title_", "broll/slide_", "broll/card_")):
            prev_base = (cuts[i - 1].get("image") or "").replace("_p1.png", ".png")
            cur_base = img.replace("_p1.png", ".png")
            if cur_base != prev_base:
                issues.append(f"[{i:03d}] question-cut spoiler ({img}): {txt[:40]}")

        for field in ("image", "npc_image"):
            val = c.get(field) or ""
            if not val:
                continue
            for substr, (req_any, forbid) in ASSET_RULES.items():
                if substr in val:
                    if any(fk in txt for fk in forbid):
                        issues.append(f"[{i:03d}] {field}={val} forbidden keyword in: {txt[:45]}")
                    elif req_any and not any(rk in txt for rk in req_any):
                        issues.append(f"[{i:03d}] {field}={val} no topic match in: {txt[:45]}")

    # Zero non-contiguous text-card reuse guard
    seen_cards: set[str] = set()
    prev_base = ""
    for i, c in enumerate(cuts):
        base = (c.get("image") or "").replace("_p1.png", ".png")
        if base.startswith("broll/") and "photos/" not in base:
            if base != prev_base and base in seen_cards:
                issues.append(f"[{i:03d}] repeated text card ({base}) outside its contiguous run")
            seen_cards.add(base)
        prev_base = base

    # A -> None -> A visual continuity guard (prevents disappear-reappear flicker)
    for i in range(1, len(cuts) - 1):
        if cuts[i].get("image") is None and cuts[i - 1].get("image") and cuts[i - 1].get("image") == cuts[i + 1].get("image"):
            issues.append(f"[{i:03d}] A->None->A visual gap ({cuts[i - 1].get('image')})")

    # Mislabeled irasutoya blocklist (files whose actual pixels don't match their filename)
    mislabeled_irasutoya = {"lightbulb.png", "shock_pc.png", "thinking.png", "chart_down.png", "banzai.png", "smartphone_shock.png"}
    for i, c in enumerate(cuts):
        img_name = Path(str(c.get("image") or "")).name
        if img_name in mislabeled_irasutoya:
            issues.append(f"[{i:03d}] mislabeled/unverified irasutoya asset ({img_name})")

    # Cold open Cut 0 SFX restraint (avoid unmotivated impact SFX on opening line)
    if cuts and cuts[0].get("sfx") and "don" in str(cuts[0].get("sfx")).lower():
        issues.append("[000] unnecessary impact/don SFX on Cut #0 opening line")
    return issues


if __name__ == "__main__":
    p = Path(sys.argv[1])
    errs = audit_script(p)
    print(f"Audit found {len(errs)} visual-alignment issue(s).")
    for e in errs:
        print(" ", e)
    sys.exit(1 if errs else 0)
