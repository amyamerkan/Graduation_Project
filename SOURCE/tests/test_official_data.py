"""The corpus is compared with files and figures that do not come from the KG."""
from collections import Counter
import csv
import importlib.util
from pathlib import Path

import pytest

from vn_assistant.administrative_codes import fold_query
from vn_assistant.dataio import iter_records

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("corrections", ROOT / "SOURCE/scripts/apply_official_corrections.py")
corrections = importlib.util.module_from_spec(spec)
spec.loader.exec_module(corrections)


@pytest.fixture(scope="module")
def records():
    return list(iter_records(ROOT / "data/structured_records.jsonl"))


def units(records, level, snapshot):
    return {r["data"]["code"]: r["data"] for r in records if r["record_type"] == "administrative_snapshot"
            and (r["data"]["level"], r["data"]["snapshot"]) == (level, snapshot)}


def test_communes_before_the_reform_match_the_statistics_office(records):
    with corrections.NSO_LIST.open(encoding="utf-8", newline="") as stream:
        official = {row["code"]: row["name"].casefold() for row in csv.DictReader(stream)}
    wards = units(records, "ward", "legacy")
    # The office reissued Bắc Giang's code; Resolution 1191/NQ-UBTVQH15 states its 192 communes.
    bac_giang = Counter(w["division_type"] for w in wards.values() if w["province_name"] == "Tỉnh Bắc Giang")
    assert bac_giang == {"xã": 143, "phường": 35, "thị trấn": 14}
    assert {code: w["name"].casefold() for code, w in wards.items() if w["province_name"] != "Tỉnh Bắc Giang"} == official
    assert Counter(w["division_type"] for w in wards.values()) == {"xã": 7692, "phường": 1726, "thị trấn": 617}


def test_every_commune_is_linked_across_the_reform(records):
    links = [r["data"] for r in records if r["record_type"] == "administrative_conversion"]
    old = {link["old_code"] for link in links if link["level"] == "ward"}
    new = {link["new_code"] for link in links if link["level"] in {"ward", "district"}}
    assert old == set(units(records, "ward", "legacy"))
    assert new == set(units(records, "ward", "reorganized2025"))
    assert {link["old_code"]: link["new_name"] for link in links if link["level"] == "district"} == {
        "318": "Đặc khu Bạch Long Vĩ", "471": "Đặc khu Cồn Cỏ", "498": "Đặc khu Hoàng Sa", "536": "Đặc khu Lý Sơn", "755": "Đặc khu Côn Đảo"}


def test_reform_date_snapshot_matches_resolution_202(records):
    provinces = Counter(p["name"].split()[0] for p in units(records, "province", "reorganized2025").values())
    wards = Counter(w["division_type"] for w in units(records, "ward", "reorganized2025").values())
    assert provinces == {"Tỉnh": 28, "Thành": 6}
    assert wards == {"xã": 2621, "phường": 687, "đặc khu": 13}


def test_tourism_addresses_are_clean_and_dated(records):
    places = [r["data"] for r in records if r["record_type"] == "tourism_place"]
    names = Counter((fold_query(p["name"]), p["province_code"]) for p in places)
    assert not [name for name, count in names.items() if count > 1]
    for place in places:
        parts = place["address"].split(",")
        assert all(part.strip() for part in parts) and max(map(len, parts)) <= 60, place["address"]
        assert place["address_original"]
        if " huyện " in f" {place['address'].casefold()}" or "quận " in place["address"].casefold():
            assert place["address_note"] == corrections.OLD_UNITS_NOTE


def test_corrections_are_idempotent(records):
    again, admin = corrections.correct_administration(records)
    again, tourism = corrections.correct_tourism(again)
    assert again == records and not admin and "duplicates_merged" not in tourism


def test_shipped_provinces_follow_resolution_202(records):
    # The list of the resolution lives in test_domain_update, whose own fixture needs the vietnam_provinces package.
    from test_domain_update import test_province_mergers_against_resolution_202 as follows_resolution
    follows_resolution(records)
