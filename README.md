# mc-tier0-demo-battery-kb

Static DCAT-AP 3.0.1 catalogue of the Zenodo community
[battery-knowledge-base](https://zenodo.org/communities/battery-knowledge-base), served from
GitHub Pages. It tests whether a publisher with only a GitHub account can meet
[Materials Commons Tier 0](https://materialscommons-staging.github.io/mc-dsp-tiers/)
(early pre-release), and records where the profile does not fit Zenodo or GitHub Pages.

| Resource | URL |
|---|---|
| Catalogue | https://materialscommons-staging.github.io/mc-tier0-demo-battery-kb/catalogue.jsonld |
| Discovery document | https://materialscommons-staging.github.io/.well-known/mc-dcat-ap.json |
| Discovery, path-suffix form | https://materialscommons-staging.github.io/.well-known/mc-dcat-ap/mc-tier0-demo-battery-kb |
| Build report | [report.json](report.json) |

## Contents

- One `dcat:Dataset` per Zenodo record, identified by its DOI (`https://doi.org/...`).
- One `dcat:Distribution` per file, with `dcat:downloadURL` and `dcat:accessURL` set to the
  Zenodo file content URL, plus format, media type, licence and byte size.
- Publisher of the catalogue and of every dataset: the Zenodo community. Record creators are
  kept as `dct:creator`.
- `vocab/`: pinned DCAT-AP 3.0.1 SHACL shapes and the EU File Type list, with source,
  retrieval date, licence and SHA-256 in `vocab/sources.json`.

## Regenerate and validate

```sh
python generate.py
uv run --no-project --with pyshacl python validate.py                    # via published discovery
uv run --no-project --with pyshacl python validate.py catalogue.jsonld   # local files
```

`generate.py` uses the standard library only. It reads the Zenodo REST API with the
`application/vnd.inveniordm.v1+json` serialization and writes `catalogue.jsonld`,
`report.json` and `discovery.json`. The discovery document is published from the
organisation site repository
[materialscommons-staging.github.io](https://github.com/MaterialsCommons-Staging/materialscommons-staging.github.io);
copy `discovery.json` there after regenerating.

`validate.py` reads the discovery document, selects the entry by profile and version, fetches
the catalogue from the endpoint named there, and runs the pinned DCAT-AP shapes
(`dcat-ap-SHACL.ttl` and `ranges.ttl`) and the Tier 0 graph rules. Checks marked
"proposed" test rules that the current profile text does not contain.

## Findings

Snapshot of 2026-12-01: 18 records, 16 in the catalogue with 306 distributions, 2 excluded.

### GitHub Pages

- **Discovery needs the organisation site.** Tier 0 requires `<origin>/.well-known/mc-dcat-ap`,
  and RFC 8615 Section 3 states that `/foo/.well-known/example` is not a well-known URI. A
  project site lives under `/<repo>/`, so the document has to come from the
  `<org>.github.io` repository, which every project of the organisation shares, or from a
  custom domain.
- **Discovery media type.** Pages picks `Content-Type` from the file extension. A file named
  `mc-dcat-ap` is served as `application/octet-stream`; Tier 0 requires `application/json`.
  The demo publishes `/.well-known/mc-dcat-ap.json`, which Pages serves as
  `application/json; charset=utf-8`. That name differs from the current profile text.
- **Path-suffix form.** `/.well-known/mc-dcat-ap/mc-tier0-demo-battery-kb`, following
  RFC 8414 and RFC 9728, is served as `application/octet-stream`. With it in place,
  `/.well-known/mc-dcat-ap` answers `301` to the directory, because a static path cannot be
  a file and a directory at once.
- **Catalogue media type.** `.jsonld` is served as `application/ld+json` without the
  `profile` parameter Tier 0 requires. Pages cannot add parameters or a `Link` header.
- Fine on Pages: `200`, `HEAD`, `Access-Control-Allow-Origin: *`, `ETag`, `Last-Modified`,
  `Cache-Control: max-age=600`, `304` on `If-None-Match`. The organisation site needs
  `.nojekyll` so that `.well-known/` is published.

### Zenodo

- **One distribution per file breaks the distinct-format rule.** Tier 0 10.2 requires
  distinct `dct:format` values among the distributions of one dataset. 14 of 16 datasets
  repeat a format, for example 95 Parquet files in one record. A Zenodo record is a set of
  files, so the rule only holds for single-file records. DCAT-AP 3.0.1 has no such rule.
  Every distribution carries the file name as `dct:title`, so distributions that share a
  format are still distinguishable. A single archive per record is not available: Zenodo's
  `files-archive` endpoint answers `403`.
- **Licence missing.** Record 15804680 has no licence in its metadata. It is excluded,
  because `dct:license` is required on every distribution.
- **Two licences.** Record 20323533 lists CC BY 4.0 and ODC-BY 1.0 with no assignment to
  files. Tier 0 and DCAT-AP allow one licence per distribution. The record is excluded.
- **Licence hidden in the default API format.** Record 24005755 has a custom licence
  (CDLA-Permissive-2.0). The default `/api/records` JSON omits `metadata.license` for it;
  only `metadata.rights` in the InvenioRDM serialization carries the link.
- **Served media types differ from the catalogue.** Zenodo serves CSV and HTML as
  `text/plain; charset=utf-8`, and ZIP, Parquet and JSON-LD as `application/octet-stream`.
  Tier 0 13.1 requires the download to return the advertised media type.
- **No SHA-256.** Zenodo exposes MD5 only, and Tier 0 accepts SHA-256 only. DCAT-AP accepts
  any SPDX algorithm. Checksums are omitted; computing SHA-256 would mean downloading about
  80 GB.
- **No `ETag` on downloads.** `Last-Modified`, `Content-Length` matching `dcat:byteSize` and
  byte ranges (`206`) are present.
- **Formats without a vocabulary entry.** Cycler files (`.mpt`, `.nda`, `.res`, `.ccs`) and
  files without extension have no EU File Type or IANA entry and are mapped to `OCTET` and
  `application/octet-stream`. Zenodo itself labels Parquet, notebooks and JSON-LD as
  `application/octet-stream`, so formats are derived from file extensions.
- **Access.** All 18 records are open. A restricted or embargoed record would be excluded:
  Zenodo restricted access works through access requests and sessions, and does not answer
  with an RFC 9728 bearer challenge, so the Tier 0 gating mechanism cannot describe it.
- One record is software and one a data paper. Tier 0 knows only `dcat:Dataset`, so both are
  described as datasets.

### Profile against DCAT-AP shapes

- **`skos:prefLabel` on access rights.** Tier 0 requires the access-rights value to be typed
  `skos:Concept`. The DCAT-AP Concept shape then requires `skos:prefLabel`, which the profile
  and its example omit. The catalogue copies the label from the EU authority.
- **Access-rights class.** The DCAT-AP range for `dct:accessRights` is `dct:RightsStatement`,
  a class the profile does not mention. The value carries both types.
- **`endpointURL` class.** `ranges.ttl` requires the value of `dcat:endpointURL` to have class
  `rdfs:Resource`. Without RDFS inference the endpoint has to be typed explicitly.
- **Checksum algorithm.** Tier 0 10.3 names
  `https://spdx.org/rdf/terms#checksumAlgorithm_sha256`. The SPDX namespace is `http://`,
  and the DCAT-AP shapes require the algorithm to be typed `spdx:ChecksumAlgorithm`, which
  Tier 0 does not ask for.
- **Profile examples.** Appendix A.1 of the profile fails `ranges.ttl` on `endpointURL`, and
  A.2 also fails on `skos:prefLabel` and `dct:RightsStatement`.
- **Dangling shapes.** The published 3.0.1 shapes reference 5 property shapes they never
  define, and pyshacl refuses to run. `validate.py` drops those references.
- Controlled vocabularies are not covered by the DCAT-AP 3.0.1 shapes. `validate.py` checks
  formats against the pinned EU File Type list.

## Licence

Catalogue, discovery document, report and README: [CC BY 4.0](LICENSE-CC-BY-4.0.txt).
Scripts: [MIT](LICENSE). The catalogue metadata is taken from Zenodo, where record metadata
is CC0. Files in `vocab/` keep their own licences.
