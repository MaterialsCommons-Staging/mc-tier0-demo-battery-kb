"""Build a Materials Commons Tier 0 DCAT-AP catalogue from a Zenodo community.

Usage: python generate.py

Writes catalogue.jsonld, report.json and discovery.json. discovery.json is the
discovery document; it is published from the organisation site repository at
https://materialscommons-staging.github.io/.well-known/mc-dcat-ap.json
Standard library only.
"""

import html
import json
import re
import urllib.parse
import urllib.request
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

COMMUNITY = "battery-knowledge-base"
ZENODO = "https://zenodo.org"
BASE = "https://materialscommons-staging.github.io/mc-tier0-demo-battery-kb/"
ENDPOINT = BASE + "catalogue.jsonld"
CATALOGUE_ID = ENDPOINT + "#catalogue"
SERVICE_ID = ENDPOINT + "#service"
PUBLISHER_ID = f"{ZENODO}/communities/{COMMUNITY}"

TIER0 = "tag:materialscommons.eu,2026:mc-dcat-ap/prototype-tier-0"
DCATAP = "https://semiceu.github.io/DCAT-AP/releases/3.0.1/"
FILE_TYPE = "http://publications.europa.eu/resource/authority/file-type/"
IANA = "https://www.iana.org/assignments/media-types/"
ACCESS_PUBLIC = "http://publications.europa.eu/resource/authority/access-right/PUBLIC"
EU_LICENCE = "http://publications.europa.eu/resource/authority/licence/"
CC_BY_4 = EU_LICENCE + "CC_BY_4_0"

# File name extension to (EU File Type code, IANA media type).
# Files whose syntax is plain text or JSON are mapped to that syntax.
# Vendor formats without an EU or IANA entry fall back to OCTET.
FORMATS = {
    "csv": ("CSV", "text/csv"),
    "parquet": ("PARQUET", "application/vnd.apache.parquet"),
    "zip": ("ZIP", "application/zip"),
    "json": ("JSON", "application/json"),
    "ipynb": ("JSON", "application/json"),
    "jsonld": ("JSON_LD", "application/ld+json"),
    "htm": ("HTML", "text/html"),
    "html": ("HTML", "text/html"),
    "xlsx": ("XLSX", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "txt": ("TXT", "text/plain"),
    "py": ("TXT", "text/plain"),
    "md": ("MARKDOWN", "text/markdown"),
    "pdf": ("PDF", "application/pdf"),
    "png": ("PNG", "image/png"),
    "jpg": ("JPEG", "image/jpeg"),
    "jpeg": ("JPEG", "image/jpeg"),
    "tif": ("TIFF", "image/tiff"),
    "tiff": ("TIFF", "image/tiff"),
}
FALLBACK_FORMAT = ("OCTET", "application/octet-stream")

# Zenodo licence ids with an entry in the EU Licence authority list.
LICENCES = {
    "cc-by-4.0": EU_LICENCE + "CC_BY_4_0",
    "odc-by-1.0": EU_LICENCE + "ODC_BY",
}

CONTEXT = {
    "@version": 1.1,
    "@protected": True,
    "dcat": "http://www.w3.org/ns/dcat#",
    "dct": "http://purl.org/dc/terms/",
    "foaf": "http://xmlns.com/foaf/0.1/",
    "skos": "http://www.w3.org/2004/02/skos/core#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "Catalog": "dcat:Catalog",
    "Dataset": "dcat:Dataset",
    "Distribution": "dcat:Distribution",
    "DataService": "dcat:DataService",
    "Agent": "foaf:Agent",
    "Document": "foaf:Document",
    "Standard": "dct:Standard",
    "MediaType": "dct:MediaType",
    "MediaTypeOrExtent": "dct:MediaTypeOrExtent",
    "LicenseDocument": "dct:LicenseDocument",
    "RightsStatement": "dct:RightsStatement",
    "Concept": "skos:Concept",
    "title": "dct:title",
    "description": "dct:description",
    "identifier": "dct:identifier",
    "name": "foaf:name",
    "prefLabel": "skos:prefLabel",
    "keyword": {"@id": "dcat:keyword", "@container": "@set"},
    "version": "dcat:version",
    "issued": "dct:issued",
    "modified": {"@id": "dct:modified", "@type": "xsd:dateTime"},
    "publisher": {"@id": "dct:publisher", "@type": "@id"},
    "creator": {"@id": "dct:creator", "@type": "@id", "@container": "@set"},
    "homepage": {"@id": "foaf:homepage", "@type": "@id"},
    "landingPage": {"@id": "dcat:landingPage", "@type": "@id"},
    "dataset": {"@id": "dcat:dataset", "@type": "@id", "@container": "@set"},
    "distribution": {"@id": "dcat:distribution", "@type": "@id", "@container": "@set"},
    "service": {"@id": "dcat:service", "@type": "@id", "@container": "@set"},
    "format": {"@id": "dct:format", "@type": "@id"},
    "mediaType": {"@id": "dcat:mediaType", "@type": "@id"},
    "accessURL": {"@id": "dcat:accessURL", "@type": "@id"},
    "downloadURL": {"@id": "dcat:downloadURL", "@type": "@id"},
    "byteSize": {"@id": "dcat:byteSize", "@type": "xsd:nonNegativeInteger"},
    "license": {"@id": "dct:license", "@type": "@id"},
    "accessRights": {"@id": "dct:accessRights", "@type": "@id"},
    "endpointURL": {"@id": "dcat:endpointURL", "@type": "@id"},
    "servesDataset": {"@id": "dcat:servesDataset", "@type": "@id", "@container": "@set"},
    "conformsTo": {"@id": "dct:conformsTo", "@type": "@id", "@container": "@set"},
}


def get_json(url):
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.inveniordm.v1+json",
        "User-Agent": "mc-tier0-demo",
    })
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)


def fetch_records():
    url = f"{ZENODO}/api/records?communities={COMMUNITY}&size=25&sort=newest"
    records = []
    while url:
        page = get_json(url)
        records.extend(page["hits"]["hits"])
        url = page.get("links", {}).get("next")
    return records, page["hits"]["total"]


class _Text(HTMLParser):
    BREAKS = {"p", "br", "li", "div", "h1", "h2", "h3", "h4", "tr"}

    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in self.BREAKS:
            self.parts.append("\n")

    def handle_data(self, data):
        self.parts.append(data)


def plain_text(markup):
    parser = _Text()
    parser.feed(markup or "")
    text = html.unescape("".join(parser.parts))
    lines = [re.sub(r"[ \t\r\f\v]+", " ", ln).strip() for ln in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def date_literal(value):
    types = {4: "xsd:gYear", 7: "xsd:gYearMonth", 10: "xsd:date"}
    return {"@value": value, "@type": types[len(value)]}


def licence_iri(rights):
    if "id" in rights:
        return LICENCES.get(rights["id"]) or rights.get("props", {}).get("url")
    return rights.get("link")


def file_format(key):
    ext = key.rsplit(".", 1)[-1].lower() if "." in key else ""
    return FORMATS.get(ext, FALLBACK_FORMAT)


def agent(entry):
    person = entry["person_or_org"]
    node = {"@type": "Agent", "name": person.get("name") or person.get("family_name")}
    for ident in person.get("identifiers", []):
        if ident.get("scheme") == "orcid":
            node["@id"] = "https://orcid.org/" + ident["identifier"]
        elif ident.get("scheme") == "ror" and "@id" not in node:
            node["@id"] = "https://ror.org/" + ident["identifier"]
    return node


def build_dataset(rec):
    """Return (dataset node, None) or (None, reason for exclusion)."""
    md = rec["metadata"]
    access = rec["access"]
    if access.get("record") != "public" or access.get("files") != "public":
        return None, (f"access record={access.get('record')} files={access.get('files')} "
                      f"status={access.get('status')}; Zenodo restricted access is an "
                      "access-request and session model, not RFC 9728 bearer-token gating")
    if not rec["files"].get("enabled") or not rec["files"].get("entries"):
        return None, "record has no files, so no distribution with a download URL"
    rights = md.get("rights") or []
    licences = sorted({licence_iri(r) for r in rights if licence_iri(r)})
    if not licences:
        return None, "no licence in metadata.rights; dct:license is required per distribution"
    if len(licences) > 1:
        return None, ("several licences in metadata.rights (" + ", ".join(licences) +
                      ") without a per-file assignment; dct:license is 1 per distribution")
    licence = licences[0]
    doi = rec["pids"]["doi"]["identifier"]
    recid = rec["id"]

    distributions = []
    for key in sorted(rec["files"]["entries"]):
        entry = rec["files"]["entries"][key]
        code, media = file_format(key)
        file_url = f"{ZENODO}/api/records/{recid}/files/{urllib.parse.quote(key, safe='')}"
        content_url = file_url + "/content"
        distributions.append({
            "@id": file_url,
            "@type": "Distribution",
            "title": key,
            "format": {"@id": FILE_TYPE + code, "@type": "MediaTypeOrExtent"},
            "mediaType": {"@id": IANA + media, "@type": "MediaType"},
            "accessURL": content_url,
            "downloadURL": content_url,
            "byteSize": str(entry["size"]),
            "license": {"@id": licence, "@type": "LicenseDocument"},
        })

    node = {
        "@id": "https://doi.org/" + doi,
        "@type": "Dataset",
        "identifier": doi,
        "title": md["title"],
        "description": plain_text(md.get("description")) or md["title"],
        "publisher": PUBLISHER_ID,
        "creator": [agent(c) for c in md.get("creators", [])],
        "issued": date_literal(md["publication_date"]),
        "modified": rec["updated"],
        "landingPage": {"@id": f"{ZENODO}/records/{recid}", "@type": "Document"},
        "accessRights": {
            "@id": ACCESS_PUBLIC,
            "@type": ["Concept", "RightsStatement"],
            "prefLabel": {"@value": "public", "@language": "en"},
        },
        "distribution": distributions,
    }
    keywords = [s["subject"] for s in md.get("subjects", []) if s.get("subject")]
    if keywords:
        node["keyword"] = keywords
    if md.get("version"):
        node["version"] = md["version"]
    return node, None


def main():
    root = Path(__file__).parent
    community = get_json(f"{ZENODO}/api/communities/{COMMUNITY}")
    records, total = fetch_records()
    records.sort(key=lambda r: int(r["id"]))

    datasets, excluded, notes = [], [], []
    for rec in records:
        node, reason = build_dataset(rec)
        doi = rec["pids"]["doi"]["identifier"]
        if reason:
            excluded.append({"record": f"{ZENODO}/records/{rec['id']}", "doi": doi, "reason": reason})
            continue
        datasets.append(node)
        fmt = Counter(d["format"]["@id"].rsplit("/", 1)[-1] for d in node["distribution"])
        dup = {k: v for k, v in fmt.items() if v > 1}
        if dup:
            notes.append({"dataset": node["@id"], "rule": "Tier 0 10.2 distinct dct:format per dataset",
                          "repeated_formats": dup})
        if not plain_text(rec["metadata"].get("description")):
            notes.append({"dataset": node["@id"], "rule": "description missing, title used"})

    standards = [{"@id": TIER0, "@type": "Standard"}, {"@id": DCATAP, "@type": "Standard"}]
    meta = community["metadata"]
    catalogue = {
        "@context": CONTEXT,
        "@id": CATALOGUE_ID,
        "@type": "Catalog",
        "title": meta["title"] + " (Materials Commons Tier 0 catalogue)",
        "description": (f"DCAT-AP 3.0.1 description of the records in the Zenodo community "
                        f"{meta['title']}, generated from the Zenodo REST API. "
                        + plain_text(meta.get("description"))),
        "publisher": {"@id": PUBLISHER_ID, "@type": "Agent", "name": meta["title"]},
        "homepage": {"@id": PUBLISHER_ID, "@type": "Document"},
        "license": {"@id": CC_BY_4, "@type": "LicenseDocument"},
        "modified": max(r["updated"] for r in records),
        "conformsTo": standards,
        "dataset": datasets,
        "service": [{
            "@id": SERVICE_ID,
            "@type": "DataService",
            "title": meta["title"] + " Tier 0 catalogue file",
            "endpointURL": {"@id": ENDPOINT, "@type": "rdfs:Resource"},
            "conformsTo": standards,
            "servesDataset": [d["@id"] for d in datasets],
        }],
    }
    discovery = {"services": [{
        "version": "3.0.1",
        "profile": TIER0,
        "endpoint": ENDPOINT,
        "catalogueId": CATALOGUE_ID,
        "serviceId": SERVICE_ID,
    }]}
    report = {
        "source": f"{ZENODO}/api/records?communities={COMMUNITY}",
        "records_total": total,
        "records_fetched": len(records),
        "datasets": len(datasets),
        "distributions": sum(len(d["distribution"]) for d in datasets),
        "excluded": excluded,
        "nonconformance": notes,
    }

    def dump(path, obj):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    dump(root / "catalogue.jsonld", catalogue)
    dump(root / "discovery.json", discovery)
    dump(root / "report.json", report)
    print(f"{len(datasets)} datasets, {report['distributions']} distributions, "
          f"{len(excluded)} excluded, {len(notes)} nonconformance notes")


if __name__ == "__main__":
    main()
