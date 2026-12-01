# mc-tier0-demo-battery-kb

Static DCAT-AP 3.0.1 catalogue of the Zenodo community
[battery-knowledge-base](https://zenodo.org/communities/battery-knowledge-base), served from
GitHub Pages. It tests whether a publisher with only a GitHub account can meet
[Materials Commons Tier 0](https://materialscommons-staging.github.io/mc-dsp-tiers/)
(early pre-release), and records where the profile does not fit Zenodo or GitHub Pages.

| Resource | URL |
|---|---|
| Catalogue | https://materialscommons-staging.github.io/mc-tier0-demo-battery-kb/catalogue.jsonld |
| Discovery document | https://materialscommons-staging.github.io/mc-tier0-demo-battery-kb/.well-known/mc-dcat-ap |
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
uv run --no-project --with pyshacl python validate.py                    # published catalogue
uv run --no-project --with pyshacl python validate.py catalogue.jsonld   # local file
```

`generate.py` uses the standard library only. It reads the Zenodo REST API with the
`application/vnd.inveniordm.v1+json` serialization and writes `catalogue.jsonld`,
`.well-known/mc-dcat-ap` and `report.json`. `validate.py` runs the pinned DCAT-AP shapes
(`dcat-ap-SHACL.ttl` and `ranges.ttl`) and the Tier 0 graph rules.

## Findings

Snapshot of 2026-12-01: 18 records, 16 in the catalogue with 306 distributions, 2 excluded.

### GitHub Pages

- **Discovery is not at the origin.** Tier 0 requires `<origin>/.well-known/mc-dcat-ap`. A
  project site lives under `/<repo>/`, so the document here is at
  `/mc-tier0-demo-battery-kb/.well-known/mc-dcat-ap` and
  `https://materialscommons-staging.github.io/.well-known/mc-dcat-ap` returns 404. Only the
  owner of the `<org>.github.io` repository or a custom domain can serve the origin path, and
  that file is shared by every project of the organisation.
- **Discovery media type.** Pages picks `Content-Type` from the file extension. The fixed
  name `mc-dcat-ap` has none and is served as `application/octet-stream`. Tier 0 requires
  `application/json`.
- **Catalogue media type.** `.jsonld` is served as `application/ld+json` without the
  `profile` parameter Tier 0 requires. Pages cannot add parameters or a `Link` header.
- Fine on Pages: `200`, `HEAD`, `Access-Control-Allow-Origin: *`, `ETag`, `Last-Modified`,
  `Cache-Control: max-age=600`, `304` on `If-None-Match`. `.nojekyll` is needed so that
  `.well-known/` is published.

### Zenodo

- **One distribution per file breaks the distinct-format rule.** Tier 0 10.2 requires
  distinct `dct:format` values among the distributions of one dataset. 14 of 16 datasets
  repeat a format, for example 95 Parquet files in one record. A Zenodo record is a set of
  files, so the rule only holds for single-file records.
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
- **No SHA-256.** Zenodo exposes MD5 only, and Tier 0 accepts SHA-256 only. Checksums are
  omitted; computing them would mean downloading several GB per record.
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
- **Dangling shapes.** The published 3.0.1 shapes reference 5 property shapes they never
  define, and pyshacl refuses to run. `validate.py` drops those references.
- Controlled vocabularies are not covered by the DCAT-AP 3.0.1 shapes. `validate.py` checks
  formats against the pinned EU File Type list.

## Licence

Catalogue, discovery document, report and README: [CC BY 4.0](LICENSE-CC-BY-4.0.txt).
Scripts: [MIT](LICENSE). The catalogue metadata is taken from Zenodo, where record metadata
is CC0. Files in `vocab/` keep their own licences.
