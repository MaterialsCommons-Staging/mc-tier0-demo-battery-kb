"""Validate a Tier 0 catalogue against pinned DCAT-AP 3.0.1 shapes and Tier 0 rules.

Usage: uv run --with pyshacl python validate.py [catalogue path]

Without an argument the catalogue is located through the discovery document at
https://materialscommons-staging.github.io/.well-known/mc-dcat-ap.json and
retrieved from the endpoint named there. With a path, the local catalogue is
checked against the local discovery.json.
Exit code 0 when DCAT-AP SHACL conforms, 1 otherwise.
"""

import json
import sys
import urllib.request
from collections import Counter
from pathlib import Path

from pyshacl import validate
from rdflib import RDF, Graph, Namespace, URIRef
from rdflib.namespace import DCAT, DCTERMS, FOAF, SKOS

HERE = Path(__file__).parent
DISCOVERY_URL = "https://materialscommons-staging.github.io/.well-known/mc-dcat-ap.json"
TIER0 = URIRef("tag:materialscommons.eu,2026:mc-dcat-ap/prototype-tier-0")
DCATAP = URIRef("https://semiceu.github.io/DCAT-AP/releases/3.0.1/")
FILE_TYPE = "http://publications.europa.eu/resource/authority/file-type/"
IANA = "https://www.iana.org/assignments/media-types/"
ACCESS = "http://publications.europa.eu/resource/authority/access-right/"
XSD = Namespace("http://www.w3.org/2001/XMLSchema#")
SH = Namespace("http://www.w3.org/ns/shacl#")


def fetch(url, accept):
    req = urllib.request.Request(url, headers={"Accept": accept})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read().decode("utf-8")


def select(discovery):
    entries = [e for e in discovery["services"] if e.get("profile") == str(TIER0) and e.get("version") == "3.0.1"]
    if not entries:
        sys.exit("discovery document has no Tier 0 3.0.1 entry")
    return entries[0]


def self_identifies(doc, g, url):
    """A Tier 0 file names itself: a DataService whose endpointURL IRI is the retrieval URL
    and whose conformsTo includes the Tier 0 profile. A DSP catalogue fails this, because its
    context is the DSP context and its endpointURL values expand as literals."""
    contexts = doc.get("@context")
    contexts = contexts if isinstance(contexts, list) else [contexts]
    dsp = any(isinstance(c, str) and "w3id.org/dspace" in c for c in contexts)
    services = [s for s in g.subjects(DCAT.endpointURL, URIRef(url)) if (s, RDF.type, DCAT.DataService) in g]
    return not dsp and any((s, DCTERMS.conformsTo, TIER0) in g for s in services)


def shacl(data):
    shapes = Graph()
    shapes.parse(HERE / "vocab" / "dcat-ap-SHACL.ttl", format="turtle")
    shapes.parse(HERE / "vocab" / "ranges.ttl", format="turtle")
    # The published 3.0.1 shapes reference property shapes they never define.
    # pyshacl rejects those, so the dangling references are dropped and counted.
    dangling = [(s, p) for s, p in shapes.subject_objects(SH.property) if (p, SH.path, None) not in shapes]
    for s, p in dangling:
        shapes.remove((s, SH.property, p))
    conforms, _, text = validate(data, shacl_graph=shapes, inference="none", advanced=True)
    return conforms, text, len(dangling)


def tier0(g, entry):
    """Return a list of (rule, ok, detail) for the graph-level Tier 0 rules."""
    out = []
    file_types = Graph().parse(HERE / "vocab" / "file-type.rdf", format="xml")
    known = {str(o) for o in file_types.objects(None, SKOS.hasTopConcept)}

    cats = list(g.subjects(RDF.type, DCAT.Catalog))
    cat = cats[0] if len(cats) == 1 else None
    out.append(("one catalogue, id matches discovery", cat is not None and str(cat) == entry["catalogueId"], str(cats)))
    for p in (DCTERMS.title, DCTERMS.description, DCTERMS.publisher, DCAT.dataset, DCAT.service):
        out.append((f"catalogue has {g.qname(p)}", (cat, p, None) in g, ""))
    conf = set(g.objects(cat, DCTERMS.conformsTo))
    out.append(("catalogue conformsTo Tier 0 and DCAT-AP", {TIER0, DCATAP} <= conf, ""))
    std_ok = all((s, RDF.type, DCTERMS.Standard) in g for s in g.objects(None, DCTERMS.conformsTo))
    out.append(("every conformsTo value is a dct:Standard", std_ok, ""))

    pub = g.value(cat, DCTERMS.publisher)
    out.append(("publisher is a named foaf:Agent", (pub, RDF.type, FOAF.Agent) in g and bool(g.value(pub, FOAF.name)), str(pub)))
    datasets = set(g.objects(cat, DCAT.dataset))
    same_pub = all(set(g.objects(d, DCTERMS.publisher)) == {pub} for d in datasets)
    out.append(("every dataset uses the catalogue publisher", same_pub, ""))

    bad_ds, dup_fmt, bad_dist = [], [], []
    for d in datasets:
        dists = list(g.objects(d, DCAT.distribution))
        if not (g.value(d, DCTERMS.title) and g.value(d, DCTERMS.description) and dists):
            bad_ds.append(str(d))
        fmts = Counter(g.value(x, DCTERMS.format) for x in dists)
        if any(v > 1 for v in fmts.values()):
            dup_fmt.append(str(d))
        for x in dists:
            fmt, mt = g.value(x, DCTERMS.format), g.value(x, DCAT.mediaType)
            acc, dl, lic = g.value(x, DCAT.accessURL), g.value(x, DCAT.downloadURL), g.value(x, DCTERMS.license)
            ok = (
                isinstance(fmt, URIRef) and str(fmt) in known
                and (fmt, RDF.type, DCTERMS.MediaTypeOrExtent) in g
                and isinstance(mt, URIRef) and str(mt).startswith(IANA)
                and (mt, RDF.type, DCTERMS.MediaType) in g
                and isinstance(dl, URIRef) and str(dl).startswith("https://") and acc == dl
                and isinstance(lic, URIRef) and (lic, RDF.type, DCTERMS.LicenseDocument) in g
                and len(list(g.objects(x, DCTERMS.license))) == 1
            )
            size = g.value(x, DCAT.byteSize)
            if size is not None and size.datatype != XSD.nonNegativeInteger:
                ok = False
            if not ok:
                bad_dist.append(str(x))
    out.append(("datasets have title, description, distribution", not bad_ds, ", ".join(bad_ds)))
    out.append(("distributions: EU format, IANA type, licence, accessURL == downloadURL", not bad_dist, ", ".join(bad_dist[:5])))
    out.append(("distributions of one dataset have distinct formats", not dup_fmt, f"{len(dup_fmt)} of {len(datasets)} datasets repeat a format"))
    untitled = [str(d) for d in dup_fmt
                if len({g.value(x, DCTERMS.title) for x in g.objects(URIRef(d), DCAT.distribution)})
                < len(list(g.objects(URIRef(d), DCAT.distribution)))]
    out.append(("distributions sharing a format have distinct titles (proposed)", not untitled, ", ".join(untitled)))

    svc = URIRef(entry["serviceId"])
    ep = g.value(svc, DCAT.endpointURL)
    out.append(("catalogue service endpointURL is an IRI equal to discovery endpoint", isinstance(ep, URIRef) and str(ep) == entry["endpoint"], str(ep)))
    served = set(g.objects(svc, DCAT.servesDataset))
    out.append(("catalogue service serves every dataset, conformsTo both profiles",
                served == datasets and {TIER0, DCATAP} <= set(g.objects(svc, DCTERMS.conformsTo)), ""))

    rights = set(g.objects(None, DCTERMS.accessRights))
    rights_ok = all(str(r).startswith(ACCESS) and not str(r).endswith("NON_PUBLIC") and (r, RDF.type, SKOS.Concept) in g for r in rights)
    out.append(("accessRights from EU authority, skos:Concept, not NON_PUBLIC", rights_ok, ", ".join(map(str, rights))))
    return out


def main():
    if len(sys.argv) > 1:
        entry = select(json.loads((HERE / "discovery.json").read_text(encoding="utf-8")))
        target = entry["endpoint"]
        text = Path(sys.argv[1]).read_text(encoding="utf-8")
    else:
        entry = select(json.loads(fetch(DISCOVERY_URL, "application/json")))
        target = entry["endpoint"]
        text = fetch(target, "application/ld+json")
    doc = json.loads(text)
    g = Graph().parse(data=text, format="json-ld")
    print(f"{target}: {len(g)} triples")
    conforms, text, dangling = shacl(g)
    print(f"DCAT-AP 3.0.1 SHACL (dcat-ap-SHACL.ttl + ranges.ttl, {dangling} dangling sh:property references dropped):",
          "conforms" if conforms else "VIOLATIONS")
    if not conforms:
        print(text)
    checks = tier0(g, entry) + [("in-band: document identifies itself as Tier 0 (proposed)", self_identifies(doc, g, target), "")]
    for rule, ok, detail in checks:
        print(f"  {'PASS' if ok else 'FAIL'}  {rule}" + (f"  [{detail}]" if detail and not ok else ""))
    sys.exit(0 if conforms else 1)


if __name__ == "__main__":
    main()
