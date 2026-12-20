"""Make a redacted, trimmed Akademisk kvart test fixture from a saved ad page (M9).

    python3 -I scripts/ak-fixture.py RAW.html OUT.html

An ad page shows the landlord's name, and its embedded data also holds their email, phone,
landlord id, the street address and the description. The fixture keeps only real parts the
parser reads: the rent, the union marker, postal code and town, the "Om bostaden" rows, and
one flight chunk whose ad object keeps only listed public facts (KEEP) and made-up personal
fields. It then
checks that no original personal value (nor a 25-character piece of a description) is left,
and refuses to write otherwise. Keep RAW outside the repo.
"""

import json
import re
import sys

PLACEHOLDER = {
    "address": "testgatan 1",
    "adressSearchString": "testgatan 1",
    "contactPerson": "Test Testsson",
    "contactEmail": "test@example.com",
    "contactPhone": "0700000000",
    "landlord": "00000000-0000-0000-0000-000000000000",
    "description": "Beskrivning borttagen (testdata).",
    "descriptionEn": "Description removed (test data).",
    "descriptionSv": "Beskrivning borttagen (testdata).",
    "descriptionSearchString": "beskrivning borttagen (testdata).",
    "images": [],
    "imagesURLs": [],
}
# Public listing facts kept as they are. Every other key is dropped, so a field AK adds later
# (a new contact field, say) never reaches a fixture unseen (review, 2026-12-20).
KEEP = {
    "id",
    "housingType",
    "contractType",
    "area",
    "postalArea",
    "postalCode",
    "rent",
    "rooms",
    "size",
    "moveInDate",
    "moveOutDate",
    "updatedAt",
    "latestPublishDate",
    "createdAt",
    "status",
    "kitchenDetails",
    "toiletDetails",
    "showerDetails",
    "furnished",
    "isSSSBAddress",
    "floor",
    "numberOfRePublishes",
    "companySlug",
    "hasPrivateKitchen",
    "hasPrivateEntrance",
    "hasPrivateBathroom",
    "ownEntrance",
    "amenities",
    "spokenLanguages",
    "electricityIncluded",
    "heatingIncluded",
    "internetIncluded",
    "waterIncluded",
}
_PUSH = re.compile(r"<script>self\.__next_f\.push\((\[.*?\])\)</script>", re.S)
_ROWS = re.compile(
    r'<div class="housingDetailedView_infoRow__\w+"><p>[^<]*</p><span>[^<]*</span></div>'
)
_RENT = re.compile(r'<p class="housingDetailedView_rentText__\w+">[^<]*</p>')
_AREA = re.compile(r'<p class="housingDetailedView_areaText__\w+">[^<]*</p>')
_UNION = re.compile(r'<p class="housingDetailedView_unionRequiredText__\w+">[^<]*</p>')


def _flight(page: str) -> tuple[str, dict]:
    chunks = [json.loads(c) for c in _PUSH.findall(page)]
    hits = [c[1] for c in chunks if len(c) > 1 and isinstance(c[1], str) and '{"ad":{' in c[1]]
    if len(hits) != 1 or hits[0].count('{"ad":{') != 1:
        sys.exit("expected one chunk with one ad object")
    chunk = hits[0]
    at = chunk.index('{"ad":{') + len('{"ad":')
    obj, end = json.JSONDecoder().raw_decode(chunk[at:])
    row_start = chunk.rfind("\n", 0, at) + 1
    row_end = chunk.find("\n", at + end)
    row_end = len(chunk) if row_end < 0 else row_end + 1
    red = {k: PLACEHOLDER[k] if k in PLACEHOLDER else v for k, v in obj.items() if k in KEEP}
    red.update(PLACEHOLDER)
    new = chunk[row_start:at] + json.dumps(red, ensure_ascii=False, separators=(",", ":"))
    return new + chunk[at + end : row_end], obj


def build(page: str) -> str:
    row, obj = _flight(page)
    body = re.sub(r"<script.*?</script>", "", page, flags=re.S)
    rent, area, union, rows = (r.findall(body) for r in (_RENT, _AREA, _UNION, _ROWS))
    if len(rent) != 1 or len(area) != 2 or len(union) > 1 or not rows:
        sys.exit("page layout changed: rent, area or info rows not found")
    push = json.dumps([1, row], ensure_ascii=False)
    out = (
        '<!DOCTYPE html><html lang="sv"><head><meta charset="utf-8"/>'
        "<title>Testgatan 1 | Akademisk kvart</title></head><body>"
        "<!-- Trimmed and redacted test fixture (scripts/ak-fixture.py): real layout, "
        "made-up landlord, address and description. -->"
        '<div class="housingDetailedView_header"><p>Testgatan 1</p>'
        + rent[0]
        + "".join(f"<div>{u}</div>" for u in union)
        + "".join(area)
        + '<div class="housingDetailedView_info">'
        + "".join(rows)
        + "</div></div>"
        + "<script>self.__next_f.push([0])</script>"
        + f"<script>self.__next_f.push({push})</script>"
        + "</body></html>\n"
    )
    _check(out, obj)
    return out


def _check(out: str, obj: dict) -> None:
    low = out.casefold()
    for k, fake in PLACEHOLDER.items():
        v = obj.get(k)
        if not isinstance(v, str) or not v.strip() or v == fake:
            continue
        probes = {v, v[:20]} | ({v[i : i + 25] for i in range(0, len(v) - 25, 25)})
        for p in probes:
            p = p.strip()
            if len(p) >= 6 and p.casefold() in low:
                sys.exit(f"redaction failed: part of {k} is still in the fixture")
    for img in obj.get("images") or []:
        if isinstance(img, str) and img and img in out:
            sys.exit("redaction failed: an image id is still in the fixture")


if __name__ == "__main__":
    raw, dst = sys.argv[1:3]
    with open(raw, encoding="utf-8") as f:
        text = build(f.read())
    with open(dst, "w", encoding="utf-8") as f:
        f.write(text)
