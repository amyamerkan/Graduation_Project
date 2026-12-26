"""Resolve a pre-reform locality through the dated relationships in the live graph."""
from collections import defaultdict
import re
from rdflib import Namespace, RDF
from .administrative_codes import fold_query
from .normalization import clean_text

VN = Namespace("https://w3id.org/vn-assistant/ontology#")
# Require the local administrative hierarchy, not a match to a street or hamlet name.
_WARD = r"(?:xa|phuong|thi tran)"
_DISTRICT = r"(?:huyen|quan|thi xa|thanh pho)"
_PROVINCE = r"(?:tinh|thanh pho)"
_NAME = r"[a-z0-9'’–-]+(?: [a-z0-9'’–-]+){0,6}?"
_SEPARATOR = r"(?: *, *| +)"
_ADDRESS = re.compile(
    rf"\b(?P<ward>{_WARD} {_NAME}){_SEPARATOR}(?P<district>{_DISTRICT} {_NAME})"
    rf"{_SEPARATOR}(?P<province>{_PROVINCE} {_NAME})"
    r"(?= *[?.!,;:]|$| (?:cu|nay|hien|bay|thuoc|sau|gio|doi|se|duoc|tro thanh|la (?:xa|phuong|thi tran)|sap nhap)\b)")
_PROVINCE_ONLY = re.compile(
    rf"\b(?P<province>{_PROVINCE} {_NAME}) (?:(?:cu|nay|hien nay|bay gio|gio|sau sap nhap) )?"
    r"(?:thuoc|chuyen ve|ve|tro thanh|nay la|la|nhap vao) (?:don vi hanh chinh )?(?:cap )?(?:tinh|thanh pho) (?:nao|gi)\b")
_CHANGE = re.compile(r"\b(?:sau (?:dot |khi )?(?:sap xep|sap nhap|sat nhap|hop nhat)|dia chi (?:cu|moi)|"
                     r"hai cap|2 cap|nay (?:thuoc|la)|gio (?:thuoc|la)|doi (?:thanh|sang)|chuyen ve|nhap vao)\b")


def _key(name):
    # Only normalize a trailing ordinal when it follows a full unit name.
    text = re.sub(r"\s*[-–]\s*", "-",fold_query(name).replace("’","'"))
    text = re.sub(r"\s*'\s*", "'",text)
    return re.sub(r"(?<= )i{1,3}$", lambda m:str(len(m[0])), text) if text.count(" ")>=2 else text


def parse_conversion(question):
    original = re.sub(r"\btp\.? +", "thành phố ", clean_text(question).casefold())
    text = fold_query(original)
    if len(text)>2000 or re.search(r"\b(?:truoc|sau) (?:ngay |thang )?\d|\b(?:19|20)(?!25\b)\d{2}\b",text):
        return None
    if not (_CHANGE.search(text) or "thuoc don vi hanh chinh cap" in text):
        return None
    if re.search(
        r"\b(?:truoc khi|truoc dot|truoc nam|nam (?!2025\b)\d{4}|ma (?:so|hanh chinh)|dien tich|dan so|bao nhieu|"
        r"khoang cach|ban kinh|du lich|thoi tiet|gia ve|ma buu)\b|\d[./-]\d", text
    ):
        return None
    addresses = list(_ADDRESS.finditer(text))
    if len(addresses)==1:
        hit = addresses[0]
        # Never silently drop a second locality, e.g. a comparison.
        if re.search(r"\b(?:va|hoac|so voi) (?:xa|phuong|thi tran|tinh|thanh pho) ", text):
            return None
        params = {k:_key(v) for k,v in hit.groupdict().items()}
        # Keep the original spelling to distinguish e.g. Văn and Vạn.
        if len(original) == len(text):
            params["spelling"] = original[slice(*hit.span("ward"))]
        return params
    # Keep simple current-province queries on the existing catalogue route.
    if not re.search(r"\b(?:dia ban|sau|don vi hanh chinh cap)\b", text):
        return None
    provinces = list(_PROVINCE_ONLY.finditer(text))
    if not addresses and len(provinces)==1 and not re.search(r"\b(?:xa|phuong|huyen|quan|thi tran|dia chi)\b",text):
        return {"province":_key(provinces[0]["province"])}
    return None


def _one(graph, subject, predicate):
    values = set(graph.objects(subject, predicate))
    return values.pop() if len(values)==1 else None


class ConversionIndex:
    """Index only candidate nodes. Re-read parentage, transitions and names at verification."""
    def __init__(self, graph):
        self.graph = graph
        self.names = defaultdict(set)
        for kind in (VN.HistoricalAdministrativeUnit, VN.HistoricalProvince):
            for unit in graph.subjects(RDF.type, kind):
                for name in graph.objects(unit, VN.name):
                    self.names[kind,_key(str(name))].add(unit)

    def resolve(self, params):
        g = self.graph
        ward = bool(params.get('ward'))
        kind = VN.HistoricalAdministrativeUnit if ward else VN.HistoricalProvince
        target_name = params['ward'] if ward else params['province']
        def matches(node, field):
            name = _one(g,node,VN.name) if node else None
            return name and _key(str(name))==params[field]
        candidates = []
        for old in self.names.get((kind,target_name),()):
            if (old,RDF.type,kind) not in g:
                continue
            if ward:
                district = _one(g,old,VN.locatedIn)
                if not matches(old,'ward') or not matches(district,'district'):
                    continue
                province = _one(g,district,VN.locatedIn)
            else:
                province = old
            if matches(province,'province'):
                candidates.append(old)
        if len(candidates)>1 and ward and params.get("spelling"):
            candidates = [u for u in candidates if str(_one(g,u,VN.name)).casefold()==params["spelling"]]
        if len(candidates)!=1:
            return []
        old = candidates[0]
        targets = {v for predicate in (VN.mergedInto,VN.reorganizedInto,VN.partlyMergedInto)
                   for v in g.objects(old,predicate)}
        if len(targets)!=1:
            return []
        new = targets.pop()
        if (new,RDF.type,VN.Ward if ward else VN.Province) not in g:
            return []
        name, code = _one(g,new,VN.name), _one(g,new,VN.code)
        if not name or not code or str(_one(g,new,VN.snapshotDate))!='2025-07-01':
            return []
        row = dict(oldUnit=str(old),newUnit=str(new),oldName=str(_one(g,old,VN.name)),
                   newName=str(name),newCode=str(code),snapshotDate='2025-07-01')
        if (old,VN.partlyMergedInto,new) in g:
            # A partial edge alone cannot locate a house. Only report catalogue
            # continuity when both names AND codes agree and there is one target.
            if str(_one(g,old,VN.code)) != str(code) or row["oldName"].casefold().replace("’","'")!=str(name).casefold().replace("’","'"):
                return []
            row["transitionType"] = "trùng tên và mã"
        if ward:
            parent = _one(g,new,VN.locatedIn)
            parent_name = _one(g,parent,VN.name) if parent else None
            if not parent_name or (parent,RDF.type,VN.Province) not in g:
                return []
            row.update(province=str(parent),provinceName=str(parent_name))
        else:
            partners = {str(n) for pred in (VN.reorganizedInto,VN.mergedInto)
                        for u in g.subjects(pred,new) if u!=old and (u,RDF.type,VN.HistoricalProvince) in g
                        for n in g.objects(u,VN.name)}
            if partners:
                row["mergedWith"] = ", ".join(sorted(partners))
        return [row]
