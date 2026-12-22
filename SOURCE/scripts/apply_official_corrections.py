"""Correct the corpus against official lists, on top of the vietnam-provinces catalogue.

1. Commune level before the 2025 reform: the package kept 26 codes that no longer existed on 30/06/2025, missed 10
   and had 18 outdated names. The Statistics Office list of that date replaces them (data/raw/2026-12-22-nso).
2. Conversion links for the communes and the five island districts that had none, from the Statistics Office change notes.
3. Tourism: address text cleaned, addresses that use pre-2025 units marked, duplicate places merged.

Running it twice gives the same files. Run it after any rebuild from the package, then rebuild the KG and the vectors.
"""
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re

from vn_assistant.administrative_codes import fold_query
from vn_assistant.corpus_update import (CATALOGUE_VERSION, CURRENT_SNAPSHOT_DATE, EFFECTIVE_DATE, LEGACY_DATE, _record,
                                        document_from_record, write_jsonl)
from vn_assistant.dataio import iter_records
from vn_assistant.normalization import clean_text

ROOT = Path(__file__).resolve().parents[2]
NSO_LIST = ROOT / "data/raw/2026-12-22-nso/danh_muc_xa_2025-06-30.csv"
NSO = {"source": "Cục Thống kê — danh mục ĐVHC ngày 30/06/2025", "url": "https://danhmuchanhchinh.nso.gov.vn/"}
NSO_COMPARE = {"source": "Cục Thống kê — đối chiếu ĐVHC", "url": "https://danhmuchanhchinh.nso.gov.vn/Doi_Chieu_Moi.aspx"}

# The Statistics Office list has no Bắc Giang. Resolution 1191/NQ-UBTVQH15 lists the communes of Thành phố Bắc Giang
# without these three, and gives the province 192 units (143 xã, 35 phường, 14 thị trấn).
BAC_GIANG_ENDED = {"07693", "07732", "07744"}
# Resolutions 1280 and 1365/NQ-UBTVQH15 changed these two districts before the 2025 reform.
DISTRICT_NAMES = {"123": "Thị xã Mộc Châu", "754": "Thành phố Phú Mỹ"}
# old commune code -> (current codes, only a part moved). Each pair is stated in the Statistics Office change note of the new unit.
WARD_LINKS = {
    "01651": (["01648"], False), "02482": (["02494"], False), "03980": (["03980"], False), "03983": (["04033"], False),
    "03984": (["03982"], False), "26929": (["26929"], False), "26953": (["26956"], False), "27076": (["27058", "27073"], True),
    "27226": (["27226"], False), "27232": (["27232"], False), "27367": (["27367"], False), "27373": (["27373"], False),
}
# District -> special zone: these five districts had no commune, so the whole district became the zone.
DISTRICT_LINKS = {"318": "11948", "471": "19742", "498": "20333", "536": "21548", "755": "26732"}

_SITE = "https://csdl.vietnamtourism.gov.vn/dest/?item="
# Keys are item numbers of the "dest" directory. Address fields that held a sentence about the place; only the location in that sentence is kept.
ADDRESS_TEXT = {
    "53": "Hoàn Kiếm, Quận Hoàn Kiếm, Thành phố Hà Nội",
    "886": "Xóm Phia Đén, Thành Công, Huyện Nguyên Bình, Cao Bằng",
    "883": "Xã Quốc Toản, Huyện Trà Lĩnh, Cao Bằng",
    "830": "Khu Viêm Xá (làng Diềm), Thành phố Bắc Ninh",
    "1004": "Núi Động Tranh, Huyện Nam Đàn, Nghệ An",
    "1263": "Hoành Sơn, Hà Tĩnh",
    "970": "Xã Hải Phú cũ, Hải Lăng, Quảng Trị",
    "961": "Kinh Thành Huế, Thành phố Huế",
    "1052": "Đăk Rơ Wa, Thành phố Kon Tum, Kon Tum",
    "1050": "Khu du lịch sinh thái Măng Đen, Huyện Kon Plông, Kon Tum",
    "1034": "Quốc lộ 14B, Hội Phú, Gia Lai",
    "1266": "Vịnh Vĩnh Hy, Vĩnh Hải, Khánh Hoà",
    "1265": "Bắc Nha Trang, Khánh Hoà",
    "934": "Thành phố Cam Ranh và huyện Cam Lâm, Khánh Hoà",
    "1269": "Gần Quốc lộ 28B, Tà Hine, Lâm Đồng",
    "1069": "Tà Đùng, Huyện Đăk Glong, Đắc Nông",
    "17": "Huyện Côn Đảo, Bà Rịa - Vũng Tàu",
    "1078": "Tỉnh lộ 887, Ấp 2, Thành phố Bến Tre, Bến Tre",
    "1074": "Rạch Ông Me, ấp Phước Ngươn A, Huyện Long Hồ, Vĩnh Long",
    "253": "Huyện Kiên Hải, An Giang",
    "697": "Thành phố Phú Quốc, An Giang",
    "696": "Quần đảo An Thới, Thành phố Phú Quốc, An Giang",
    "695": "Quần đảo An Thới, Thành phố Phú Quốc, An Giang",
    "694": "Quần đảo An Thới, Thành phố Phú Quốc, An Giang",
    "631": "Xã Sơn Trạch (nay là Thị trấn Phong Nha), Huyện Bố Trạch, Quảng Trị",
    "636": "Các xã Gia Luận, Việt Hải, Trân Châu, Xuân Đám, Phù Long, Hiền Hào và thị trấn Cát Bà, Huyện Cát Hải, Thành phố Hải Phòng",
    "370": "Các xã Thành Công, Quang Thành, Phan Thanh, Hưng Đạo và thị trấn Tĩnh Túc, Huyện Nguyên Bình, Cao Bằng",
    "880": "Núi Phia Nhằm, Huyện Trùng Khánh, Cao Bằng",
    "817": "Huyện Bạch Thông, Bắc Kạn",
    "816": "Vườn quốc gia Ba Bể, Huyện Ba Bể, Bắc Kạn",
    "815": "Thị trấn Chợ Mới, Huyện Chợ Mới, Bắc Kạn",
    "814": "Huyện Chợ Đồn, Bắc Kạn",
    "812": "Huyện Ba Bể, Bắc Kạn",
    "842": "Khu 10, Thành phố Bắc Ninh",
    "847": "Sườn núi Tiêu, Thị xã Từ Sơn",
    "629": "Vườn quốc gia Pù Mát, Huyện Con Cuông, Nghệ An",
    "967": "Xã Vĩnh Kim (nay là xã Kim Thạch), Vĩnh Linh, Quảng Trị",
    "965": "Thôn A Sóc, Hướng Lập, Quảng Trị",
    "982": "Vườn Quốc gia Phong Nha - Kẻ Bàng, Huyện Bố Trạch, Quảng Trị",
    "981": "Dãy núi Hoành Sơn, Huyện Quảng Trạch, Quảng Trị",
    "916": "TP Quy Nhơn, huyện Tuy Phước và huyện Phù Cát, Gia Lai",
    "662": "Huyện Chư Păh",
    "189": "Biển Hồ, Thành phố Pleiku",
    "661": "Ấp Bình Định, Sơn Lang, Huyện KBang",
    "907": "Khối núi Đại Lãnh, dãy núi Đèo Cả, Huyện Đông Hòa, Phú Yên",
    "616": "Chân đèo Cả, Phú Yên",
    "1022": "Xóm Chung, Huyện Đức Trọng, Lâm Đồng",
    "152": "Xã Bưng Riềng, Huyện Xuyên Mộc, Bà Rịa - Vũng Tàu",
    "689": "Huyện Tháp Mười",
    "552": "Các xã Tân Công Sinh, Phú Đức, Phú Thọ, Phú Thành A, Phú Thành B, Phú Hiệp, Tràm Chim, Huyện Tam Nông",
    "688": "Thành phố Sa Đéc",
    "15": "Cù lao trên sông Mỹ Tho, Huyện Châu Thành, Bến Tre",
    "693": "Huyện Kiên Lương, An Giang",
    "692": "Đồi Tà Pạ, Huyện Tri Tôn",
    "691": "Huyện Tịnh Biên",
    "690": "Chân núi Tà Pạ và Cô Tô, Huyện Tri Tôn",
    "687": "Thôn 8, Huyện Bù Đăng, Bình Phước",
}
# Current address published by the site itself, where the unit names alone cannot give it.
CURRENT_ADDRESS = {"1": ("Số 58 phố Quốc Tử Giám, Phường Văn Miếu - Quốc Tử Giám, Thành phố Hà Nội", "https://vanmieu.gov.vn/vi")}
# Kept record -> the second record of the same place in the same directory.
DUPLICATES = {"1285": "960", "https://csdl.vietnamtourism.gov.vn/area/?item=30": "1280"}
OLD_UNITS_NOTE = "ghi theo đơn vị hành chính trước 01/07/2025"

_UNIT = re.compile(r"^(?:xa|phuong|thi tran|tt|dac khu|huyen|quan|thi xa|thanh pho|tp|tinh)\s+")


def core(name):
    return _UNIT.sub("", re.sub(r"\W+", " ", fold_query(name)).strip())


def kind_of(name):
    return next(kind for kind in ("thị trấn", "phường", "xã") if name.casefold().startswith(kind))


def legacy_ward(data):
    data = dict(data, division_type=kind_of(data["name"]))
    data["description"] = (f"Theo danh mục trước sắp xếp tháng 7/2025, {data['name']} có mã {data['code']}, cấp ward, "
                           f"thuộc {data['province_name']}. Mốc snapshot: {LEGACY_DATE}.")
    return _record("administrative_snapshot", data, **NSO)


def correct_administration(records):
    with NSO_LIST.open(encoding="utf-8", newline="") as stream:
        official = {row["code"]: row for row in csv.DictReader(stream)}
    is_unit = lambda r, level, snapshot: r["record_type"] == "administrative_snapshot" and (r["data"]["level"], r["data"]["snapshot"]) == (level, snapshot)
    districts = {r["data"]["code"]: r["data"] for r in records if is_unit(r, "district", "legacy")}
    new_wards = {r["data"]["code"]: r["data"] for r in records if is_unit(r, "ward", "reorganized2025")}
    notes = {r["data"]["code"]: r["data"] for r in records if r["record_type"] == "administrative_reference"}
    stats, renamed, kept, output = Counter(), {}, set(), []
    for record in records:
        data = record["data"]
        if is_unit(record, "district", "legacy") and data["code"] in DISTRICT_NAMES and data["name"] != DISTRICT_NAMES[data["code"]]:
            name = DISTRICT_NAMES[data["code"]]
            data = dict(data, name=name, division_type=name.rsplit(" ", 2)[0].lower(), description=data["description"].replace(data["name"], name))
            districts[data["code"]] = data
            record = _record("administrative_snapshot", data, **NSO)
            stats["districts_renamed"] += 1
        elif is_unit(record, "ward", "legacy"):
            code, row = data["code"], official.get(data["code"])
            if code in BAC_GIANG_ENDED or (row is None and data["province_name"] != "Tỉnh Bắc Giang"):
                stats["wards_removed"] += 1
                continue
            kept.add(code)
            district = DISTRICT_NAMES.get(data["district_code"], data["district_name"])
            if row and row["name"].casefold() != clean_text(data["name"]).casefold():
                renamed[code] = row["name"]
                record = legacy_ward(dict(data, name=row["name"], district_name=district))
                stats["wards_renamed"] += 1
            elif district != data["district_name"]:
                record = dict(record, data=dict(data, district_name=district))
        output.append(record)
    for code in sorted(official.keys() - kept):
        row, district = official[code], districts[official[code]["district_code"]]
        output.append(legacy_ward({
            "snapshot": "legacy", "level": "ward", "name": row["name"], "code": code, "province_code": district["province_code"],
            "province_name": district["province_name"], "catalogue_version": CATALOGUE_VERSION, "snapshot_date": LEGACY_DATE,
            "country": "VN", "valid_to": LEGACY_DATE, "district_code": district["code"], "district_name": district["name"]}))
        stats["wards_added"] += 1
    for index, record in enumerate(output):
        data = record["data"]
        if record["record_type"] == "administrative_conversion" and data["level"] == "ward" and data["old_code"] in renamed:
            name = renamed[data["old_code"]]
            output[index] = _record("administrative_conversion", dict(
                data, old_name=name, name=name, description=data["description"].replace(data["old_name"], name)))
    linked = {(r["data"]["level"], r["data"]["old_code"], r["data"]["new_code"]) for r in output if r["record_type"] == "administrative_conversion"}
    old_wards = {r["data"]["code"]: r["data"] for r in output if is_unit(r, "ward", "legacy")}
    links = [("ward", old_wards[old], new, partial) for old, (news, partial) in WARD_LINKS.items() for new in news]
    links += [("district", districts[old], new, False) for old, new in DISTRICT_LINKS.items()]
    for level, old, new, partial in links:
        if (level, old["code"], new) in linked:
            continue
        note, target = notes[new], new_wards[new]
        part = "một phần" if partial else "toàn bộ"
        output.append(_record("administrative_conversion", {
            "level": level, "old_code": old["code"], "new_code": new, "old_name": old["name"], "new_name": target["name"], "name": old["name"],
            "code": f"{old['code']}-{new}", "is_partial": partial, "valid_from": EFFECTIVE_DATE, "catalogue_version": CATALOGUE_VERSION, "country": "VN",
            "legal_reference": note["legal_reference"],
            "description": f"Bảng đối chiếu của Cục Thống kê ({note['legal_reference']}): {part} {old['name']}, mã cũ {old['code']}, "
                           f"được sắp xếp vào {target['name']}, mã mới {new}, áp dụng từ 01/07/2025."}, **NSO_COMPARE))
        stats[f"{level}_links_added"] += 1
    return output, stats


def address_resolver(records):
    """Return f(tourism data) -> (uses pre-2025 units?, current commune and province when exactly one is possible)."""
    snapshot = lambda level, name: [r["data"] for r in records if r["record_type"] == "administrative_snapshot"
                                    and (r["data"]["level"], r["data"]["snapshot"]) == (level, name)]
    old_provinces = {core(p["name"]): p["code"] for p in snapshot("province", "legacy")}
    old_wards, targets, successors, current = defaultdict(set), defaultdict(set), defaultdict(set), defaultdict(set)
    names = {w["code"]: w["name"] for w in snapshot("ward", "current")}
    for ward in snapshot("ward", "current"):
        current[ward["province_code"], core(ward["name"])].add(ward["code"])
    for record in records:
        if record["record_type"] == "administrative_conversion":
            data = record["data"]
            (successors if data["level"] == "province" else targets)[data["old_code"]].add(data["new_code"])
    districts = defaultdict(set)
    for ward in snapshot("ward", "legacy"):
        for province in successors[ward["province_code"]]:
            old_wards[province, core(ward["district_name"]), core(ward["name"])].add(ward["code"])
            districts[province].add(core(ward["district_name"]))

    def resolve(data):
        province, province_core = data["province_code"], core(data["province_name"])
        now = re.search(r"\(nay là (?:xã|phường|đặc khu) ([^,)]+)", data["address"], re.I)
        parts = [part.strip() for part in re.sub(r"\([^)]*\)", "", data["address"]).split(",") if part.strip()]
        folded = [fold_query(part) for part in parts]
        named = [core(part) for part, text in zip(parts, folded)
                 if re.search(r"^(?:huyen|quan|thi xa)\s", text) or (re.match(r"(?:thanh pho|tp)\s", text) and (core(part) != province_core or data["province_name"].startswith("Tỉnh")))]
        old_province = bool(parts) and core(parts[-1]) in old_provinces and core(parts[-1]) != province_core
        old_words = bool(re.search(r"\b(?:quan|huyen|thi xa|thi tran)\s", " ".join(folded)))
        if not (named or old_province or old_words or now):
            return False, ""
        codes = current[province, core(now[1])] if now else set()
        if not now and len(named) == 1 and named[0] in districts[province]:
            hits = [old_wards.get((province, named[0], core(part)), set()) for part in parts if core(part) != named[0] or re.match(r"(?:xa|phuong|thi tran)\s", fold_query(part))]
            codes = {new for wards in hits for old in wards for new in targets[old]}
        return True, f"{names[next(iter(codes))]}, {data['province_name']}" if len(codes) == 1 else ""
    return resolve


def correct_tourism(records):
    stats = Counter()
    by_item = {r["source_url"].removeprefix(_SITE): r for r in records if r["record_type"] == "tourism_place"}
    dropped = set()
    for keep, duplicate in DUPLICATES.items():
        if duplicate in by_item:
            kept, other = by_item[keep], by_item[duplicate]
            kept["data"]["description"] += "\n" + other["data"]["description"]
            kept["data"]["merged_source_urls"] = [other["source_url"]]
            dropped.add(other["record_id"])
            stats["duplicates_merged"] += 1
    resolve = address_resolver(records)
    output = []
    for record in records:
        if record["record_id"] in dropped:
            continue
        if record["record_type"] == "tourism_place":
            data, item = record["data"], record["source_url"].removeprefix(_SITE)
            original = data.setdefault("address_original", data["address"])
            parts = [clean_text(part) for part in ADDRESS_TEXT.get(item, original).split(",")]
            # The source repeats a unit ("Thành phố Huế, Thành phố Huế") and leaves empty parts (", , Cà Mau").
            data["address"] = ", ".join(part for index, part in enumerate(parts) if part and part.casefold() not in {p.casefold() for p in parts[:index]})
            legacy, now = resolve(data)
            if item in CURRENT_ADDRESS:
                now, data["current_address_source_url"] = CURRENT_ADDRESS[item]
            data["address_time_scope"] = "pre-2025 administrative units" if legacy else "no pre-2025 unit found in the source address"
            for key, value in (("address_note", OLD_UNITS_NOTE if legacy else ""), ("current_address", now)):
                data.pop(key, None)
                if value:
                    data[key] = value
            stats["addresses_text_cleaned"] += item in ADDRESS_TEXT
            stats["addresses_with_old_units"] += legacy
            stats["current_address_known"] += bool(now)
        output.append(record)
    stats["tourism_places"] = sum(r["record_type"] == "tourism_place" for r in output)
    return output, stats


if __name__ == "__main__":
    structured, documents = ROOT / "data/structured_records.jsonl", ROOT / "data/rag_dataset_final.jsonl"
    records, admin = correct_administration(list(iter_records(structured)))
    records, tourism = correct_tourism(records)
    if len({r["record_id"] for r in records}) != len(records):
        raise ValueError("Duplicate record id after correction")
    legacy = Counter(r["data"]["division_type"] for r in records if r["record_type"] == "administrative_snapshot"
                     and (r["data"]["level"], r["data"]["snapshot"]) == ("ward", "legacy"))
    if sum(legacy.values()) != 10035:
        raise ValueError(f"Expected 10.035 commune-level units before the reform, got {legacy}")
    write_jsonl(structured, records)
    write_jsonl(documents, (document_from_record(r) for r in records))
    report = {"records": len(records), "legacy_wards": dict(legacy), **admin, **tourism}
    (ROOT / "artifacts/maintenance/official_corrections_2026-12-22.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
