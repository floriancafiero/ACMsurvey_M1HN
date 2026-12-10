#!/usr/bin/env python3
"""HPER — collecte bibliographique locale (Python >= 3.9).
Installation : python -m pip install requests
Aperçu      : python hper_collecte.py --preview
Pilote      : python hper_collecte.py
Collecte    : python hper_collecte.py --mode collecte
Une clé OpenAlex gratuite est nécessaire pour la pagination :
https://openalex.org/settings/api
Variables facultatives : OPENALEX_API_KEY, S2_API_KEY.
Ne pas commiter les clés ni les exports contenant des résumés.
"""
import argparse
import csv
import getpass
import json
import os
import re
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from collections import defaultdict

import requests

# Les quinze équations v3 sont intégrées : aucun CSV d'entrée nécessaire.
QUERIES = [
    {
        "id": "RL-A",
        "axe": "record linkage",
        "role": "Principal",
        "openalex": "(\"record linkage\" OR \"record linking\" OR \"census linkage\" OR \"census linking\" OR \"census record linkage\" OR \"historical census linkage\" OR \"record matching\" OR \"data linkage\") AND (\"historical census\" OR \"historical censuses\" OR \"historical demography\" OR \"historical population\" OR \"historical records\")",
        "semantic_scholar": "(\"record linkage\" | \"record linking\" | \"census linkage\" | \"census linking\" | \"census record linkage\" | \"historical census linkage\" | \"record matching\" | \"data linkage\") + (\"historical census\" | \"historical censuses\" | \"historical demography\" | \"historical population\" | \"historical records\")"
    },
    {
        "id": "RL-B",
        "axe": "record linkage",
        "role": "Principal",
        "openalex": "(\"nominal record linkage\" OR \"nominative record linkage\" OR \"nominal linkage\" OR \"historical record linkage\" OR \"historical record linking\" OR \"historical census linkage\" OR \"nominative linkage\" OR \"nominal data record linkage\" OR \"historical record matching\")",
        "semantic_scholar": "(\"nominal record linkage\" | \"nominative record linkage\" | \"nominal linkage\" | \"historical record linkage\" | \"historical record linking\" | \"historical census linkage\" | \"nominative linkage\" | \"nominal data record linkage\" | \"historical record matching\")"
    },
    {
        "id": "RL-C",
        "axe": "record linkage",
        "role": "Principal",
        "openalex": "(\"family reconstitution\" OR \"family reconstruction\") AND (\"record linkage\" OR \"linking\" OR \"matching\" OR \"automatic\" OR \"automated\" OR \"computerized\" OR \"computerised\" OR \"algorithm\" OR \"semi automatic\" OR \"system\" OR \"computer assisted\")",
        "semantic_scholar": "(\"family reconstitution\" | \"family reconstruction\") + (\"record linkage\" | \"linking\" | \"matching\" | \"automatic\" | \"automated\" | \"computerized\" | \"computerised\" | \"algorithm\" | \"semi automatic\" | \"system\" | \"computer assisted\")"
    },
    {
        "id": "RL-D",
        "axe": "record linkage",
        "role": "Principal",
        "openalex": "(\"record linkage\" OR \"record linking\" OR \"person matching\" OR \"entity resolution\") AND (\"parish registers\" OR \"civil registration\" OR \"civil certificates\" OR \"historical birth\" OR \"genealogical data\" OR \"genealogy\" OR \"population registers\")",
        "semantic_scholar": "(\"record linkage\" | \"record linking\" | \"person matching\" | \"entity resolution\") + (\"parish registers\" | \"civil registration\" | \"civil certificates\" | \"historical birth\" | \"genealogical data\" | \"genealogy\" | \"population registers\")"
    },
    {
        "id": "RL-E",
        "axe": "record linkage",
        "role": "Complément : formulations sans nom de tâche",
        "openalex": "(\"linking individuals\" OR \"linking persons\" OR \"linking historical records\" OR \"linking historical data\" OR \"linking historical censuses\" OR \"linking complex historical\" OR \"automated linking of historical data\" OR \"link historical records\" OR \"linking vital events\" OR \"linking historical population\")",
        "semantic_scholar": "(\"linking individuals\" | \"linking persons\" | \"linking historical records\" | \"linking historical data\" | \"linking historical censuses\" | \"linking complex historical\" | \"automated linking of historical data\" | \"link historical records\" | \"linking vital events\" | \"linking historical population\")"
    },
    {
        "id": "EL-A",
        "axe": "entity linking",
        "role": "Principal",
        "openalex": "(\"entity linking\" OR \"named entity linking\" OR \"entity disambiguation\" OR \"named entity disambiguation\" OR \"entity recognition and linking\") AND (\"historical texts\" OR \"historical documents\" OR \"historical newspapers\" OR \"historic newspaper\" OR \"historical press\" OR \"historical archives\" OR \"historical corpora\" OR \"historical newswire\" OR \"historical entity linking\" OR \"historical newspaper\" OR \"historical text\" OR \"classical chinese\" OR \"historical periodicals\" OR \"historical document\" OR \"retro digitized\")",
        "semantic_scholar": "(\"entity linking\" | \"named entity linking\" | \"entity disambiguation\" | \"named entity disambiguation\" | \"entity recognition and linking\") + (\"historical texts\" | \"historical documents\" | \"historical newspapers\" | \"historic newspaper\" | \"historical press\" | \"historical archives\" | \"historical corpora\" | \"historical newswire\" | \"historical entity linking\" | \"historical newspaper\" | \"historical text\" | \"classical chinese\" | \"historical periodicals\" | \"historical document\" | \"retro digitized\")"
    },
    {
        "id": "EL-B",
        "axe": "entity linking",
        "role": "Principal ; contrôler contexte historique",
        "openalex": "(\"person name disambiguation\" OR \"personal name disambiguation\" OR \"person disambiguation\" OR \"cross-document coreference\" OR \"cross document coreference\" OR \"entity coreference\" OR \"person name resolution\" OR \"person name ambiguity\" OR \"person centric mining\" OR \"entity coreference and disambiguation\" OR \"named entity coreference\") AND (\"historical\" OR \"medieval\" OR \"early modern\" OR \"classical Chinese\" OR \"prosopography\" OR \"archival documents\")",
        "semantic_scholar": "(\"person name disambiguation\" | \"personal name disambiguation\" | \"person disambiguation\" | \"cross-document coreference\" | \"cross document coreference\" | \"entity coreference\" | \"person name resolution\" | \"person name ambiguity\" | \"person centric mining\" | \"entity coreference and disambiguation\" | \"named entity coreference\") + (\"historical\" | \"medieval\" | \"early modern\" | \"classical Chinese\" | \"prosopography\" | \"archival documents\")"
    },
    {
        "id": "EL-C",
        "axe": "entity linking",
        "role": "Complément sources non journalistiques",
        "openalex": "(\"entity linking\" OR \"entity disambiguation\" OR \"person linking\" OR \"record linkage\") AND (\"medieval texts\" OR \"early modern text\" OR \"classical Chinese\" OR \"historical correspondence\" OR \"historical letters\" OR \"historical documents\" OR \"archival documents\")",
        "semantic_scholar": "(\"entity linking\" | \"entity disambiguation\" | \"person linking\" | \"record linkage\") + (\"medieval texts\" | \"early modern text\" | \"classical Chinese\" | \"historical correspondence\" | \"historical letters\" | \"historical documents\" | \"archival documents\")"
    },
    {
        "id": "ER-A",
        "axe": "entity reconciliation",
        "role": "Principal",
        "openalex": "(\"entity reconciliation\" OR \"entity matching\" OR \"entity resolution\" OR \"record linkage\" OR \"person matching\" OR \"reconciling\" OR \"integrating\" OR \"reconciliation\" OR \"person reconstruction\" OR \"person reconstructions\" OR \"person linkage\" OR \"person linking\" OR \"linking historical persons\") AND (\"historical person registers\" OR \"historical persons\" OR \"historical people\" OR \"prosopography\" OR \"prosopographical\" OR \"biographical registers\" OR \"biographical databases\" OR \"historical person records\" OR \"historical person register\" OR \"archival documents\" OR \"historical biographies\")",
        "semantic_scholar": "(\"entity reconciliation\" | \"entity matching\" | \"entity resolution\" | \"record linkage\" | \"person matching\" | \"reconciling\" | \"integrating\" | \"reconciliation\" | \"person reconstruction\" | \"person reconstructions\" | \"person linkage\" | \"person linking\" | \"linking historical persons\") + (\"historical person registers\" | \"historical persons\" | \"historical people\" | \"prosopography\" | \"prosopographical\" | \"biographical registers\" | \"biographical databases\" | \"historical person records\" | \"historical person register\" | \"archival documents\" | \"historical biographies\")"
    },
    {
        "id": "ER-B",
        "axe": "entity reconciliation",
        "role": "Principal ; vérifier présence de personnes",
        "openalex": "(\"entity alignment\" OR \"instance matching\" OR \"entity resolution\" OR \"entity reconciliation\" OR \"identity resolution\") AND (\"historical knowledge graphs\" OR \"historical data\" OR \"historical linked data\" OR \"cultural heritage\" OR \"archival records\" OR \"amsterdam archival records\" OR \"historical archival records\" OR \"historical knowledge graph\" OR \"time machine\")",
        "semantic_scholar": "(\"entity alignment\" | \"instance matching\" | \"entity resolution\" | \"entity reconciliation\" | \"identity resolution\") + (\"historical knowledge graphs\" | \"historical data\" | \"historical linked data\" | \"cultural heritage\" | \"archival records\" | \"amsterdam archival records\" | \"historical archival records\" | \"historical knowledge graph\" | \"time machine\")"
    },
    {
        "id": "ER-C",
        "axe": "entity reconciliation",
        "role": "Complément ; risque de bruit",
        "openalex": "(\"authority matching\" OR \"authority reconciliation\" OR \"authority file matching\" OR \"entity matching\" OR \"authority control\") AND (\"person records\" OR \"person names\" OR \"historical persons\" OR \"biographical data\" OR \"name authority files\")",
        "semantic_scholar": "(\"authority matching\" | \"authority reconciliation\" | \"authority file matching\" | \"entity matching\" | \"authority control\") + (\"person records\" | \"person names\" | \"historical persons\" | \"biographical data\" | \"name authority files\")"
    },
    {
        "id": "ML-A",
        "axe": "multilingue",
        "role": "Complément ; autres langues à enrichir",
        "openalex": "(\"appariement nominatif\" OR \"couplage nominatif\" OR \"jumelage nominatif\" OR \"reconstitution automatique des familles\" OR \"namentliche Verknüpfung\" OR \"historische Personenverknüpfung\" OR \"enlace nominativo\" OR \"reconstituição de famílias\")",
        "semantic_scholar": "(\"appariement nominatif\" | \"couplage nominatif\" | \"jumelage nominatif\" | \"reconstitution automatique des familles\" | \"namentliche Verknüpfung\" | \"historische Personenverknüpfung\" | \"enlace nominativo\" | \"reconstituição de famílias\")"
    },
    {
        "id": "RL-F",
        "axe": "record linkage",
        "role": "complément ciblé ; contrôle du bruit",
        "openalex": "(\"linking\" OR \"linkage\" OR \"matching\") AND (\"historical data\" OR \"historical birth\" OR \"historical sources\" OR \"historical records\" OR \"historical census\" OR \"historical censuses\") AND (\"automated\" OR \"automatic\" OR \"census\" OR \"family\" OR \"population\" OR \"person\" OR \"individuals\")",
        "semantic_scholar": "(\"linking\" | \"linkage\" | \"matching\") + (\"historical data\" | \"historical birth\" | \"historical sources\" | \"historical records\" | \"historical census\" | \"historical censuses\") + (\"automated\" | \"automatic\" | \"census\" | \"family\" | \"population\" | \"person\" | \"individuals\")"
    },
    {
        "id": "EL-D",
        "axe": "entity linking",
        "role": "complément transversal ; vérifier personnes",
        "openalex": "(\"entity linking\" OR \"entity disambiguation\" OR \"coreference\" OR \"entity linkers\" OR \"entity resolution\" OR \"record linkage\") AND (\"historical sources\" OR \"historical data\" OR \"historical press\" OR \"historical documents\" OR \"historical texts\" OR \"historical newspapers\" OR \"medieval\" OR \"early modern\" OR \"classical chinese\" OR \"historical archives\")",
        "semantic_scholar": "(\"entity linking\" | \"entity disambiguation\" | \"coreference\" | \"entity linkers\" | \"entity resolution\" | \"record linkage\") + (\"historical sources\" | \"historical data\" | \"historical press\" | \"historical documents\" | \"historical texts\" | \"historical newspapers\" | \"medieval\" | \"early modern\" | \"classical chinese\" | \"historical archives\")"
    },
    {
        "id": "ER-D",
        "axe": "entity reconciliation",
        "role": "complément transversal ; vérifier personnes",
        "openalex": "(\"record linkage\" OR \"entity resolution\" OR \"entity disambiguation\" OR \"entity matching\" OR \"entity alignment\" OR \"person reconstruction\" OR \"person reconstructions\") AND (\"prosopographischen\" OR \"prosopography\" OR \"prosopographical\" OR \"archival records\" OR \"golden age\" OR \"historical knowledge graph\" OR \"historical knowledge graphs\" OR \"historical person registers\" OR \"time machine\")",
        "semantic_scholar": "(\"record linkage\" | \"entity resolution\" | \"entity disambiguation\" | \"entity matching\" | \"entity alignment\" | \"person reconstruction\" | \"person reconstructions\") + (\"prosopographischen\" | \"prosopography\" | \"prosopographical\" | \"archival records\" | \"golden age\" | \"historical knowledge graph\" | \"historical knowledge graphs\" | \"historical person registers\" | \"time machine\")"
    }
]

SOURCES = ("openalex", "semantic_scholar")
OA = "https://api.openalex.org/works"
S2 = "https://api.semanticscholar.org/graph/v1/paper/search/bulk"
S2_FIELDS = "paperId,title,authors,year,externalIds,abstract,venue,url,openAccessPdf"
FIELDS = ["source", "source_id", "title", "authors", "year", "doi", "abstract",
          "venue", "url", "oa_url"]
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "HPER-academic-survey/1.0"})
def now():
    return datetime.now(timezone.utc).isoformat()

def write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)

def request_json(url, params, headers, source):
    """Retry borné, sans exposer de clé dans les journaux."""
    for attempt in range(6):
        try:
            time.sleep(1.1 if source == "semantic_scholar" else 0.35)
            response = SESSION.get(url, params=params, headers=headers, timeout=60)
        except requests.RequestException:
            if attempt == 5:
                raise RuntimeError("Échec réseau après six tentatives") from None
            time.sleep(min(60, 2 ** (attempt + 1)))
            continue
        if response.status_code in (429, 500, 502, 503, 504):
            if attempt == 5:
                raise RuntimeError(f"HTTP {response.status_code} après six tentatives")
            try:
                delay = float(response.headers.get("Retry-After", "0"))
            except ValueError:
                delay = 0
            if delay > 120:
                raise RuntimeError("Quota temporairement épuisé ; relancer ultérieurement")
            time.sleep(max(delay, min(60, 2 ** (attempt + 1))))
            continue
        if not response.ok:
            raise RuntimeError(f"HTTP {response.status_code} (clé, quota ou requête à vérifier)")
        return response.json()
    raise RuntimeError("Requête inachevée")

def doi_norm(value):
    return re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "",
                  str(value or "").strip().lower()).rstrip(".")

def norm(value):
    text = unicodedata.normalize("NFKC", str(value or "").casefold())
    return " ".join(re.findall(r"[^\W_]+", text))

def oa_abstract(index):
    positions = {}
    for word, indexes in (index or {}).items():
        for i in indexes:
            positions[i] = word
    return " ".join(positions[i] for i in sorted(positions))

def normalize_record(source, x):
    if source == "openalex":
        loc = x.get("primary_location") or {}
        return dict(source=source, source_id=x.get("id"), title=x.get("display_name"),
                    authors="; ".join((a.get("author") or {}).get("display_name") or ""
                                      for a in x.get("authorships", [])),
                    year=x.get("publication_year"), doi=doi_norm(x.get("doi")),
                    abstract=oa_abstract(x.get("abstract_inverted_index")),
                    venue=(loc.get("source") or {}).get("display_name"),
                    url=loc.get("landing_page_url") or x.get("id"),
                    oa_url=(x.get("open_access") or {}).get("oa_url"))
    return dict(source=source, source_id=x.get("paperId"), title=x.get("title"),
                authors="; ".join(a.get("name") or "" for a in (x.get("authors") or [])),
                year=x.get("year"), doi=doi_norm((x.get("externalIds") or {}).get("DOI")),
                abstract=x.get("abstract"), venue=x.get("venue"), url=x.get("url"),
                oa_url=(x.get("openAccessPdf") or {}).get("url"))

def collect(source, query, cap, key, out):
    """Conserve les pages brutes et les notices retenues, même en cas d'erreur."""
    page = 0
    records = []
    total = None
    status, error = "complete", ""
    cursor = "*" if source == "openalex" else None
    seen = set()
    started = now()
    try:
        while True:
            if source == "openalex":
                params = {"search.title_and_abstract": query[source],
                          "per_page": min(100, max(1, cap - len(records))) if cap else 100,
                          "cursor": cursor}
                headers = {"Authorization": "Bearer " + key} if key else {}
                data = request_json(OA, params, headers, source)
                meta = data.get("meta", {})
                batch = data["results"]
                reported = meta.get("count")
                nxt = meta.get("next_cursor")
            else:
                params = {"query": query[source], "fields": S2_FIELDS}
                if cursor:
                    params["token"] = cursor
                headers = {"x-api-key": key} if key else {}
                data = request_json(S2, params, headers, source)
                batch = data["data"]
                reported = data.get("total")
                nxt = data.get("token")
            page += 1
            (out / "pages" / f"{source}_{query['id']}_{page:04d}.json").write_text(
                json.dumps(data, ensure_ascii=False), encoding="utf-8")
            if page == 1:
                total = reported
            remaining = cap - len(records) if cap else len(batch)
            for x in batch[:remaining]:
                row = normalize_record(source, x)
                row.update(query_id=query["id"], axe=query["axe"])
                records.append(row)
            if source == "openalex" and meta.get("timed_out"):
                status, error = "incomplete", "OpenAlex signale timed_out"
                break
            if cap and len(records) >= cap:
                if nxt or len(batch) > remaining or (total is not None and total > len(records)):
                    status = "capped"
                break
            if not nxt or not batch:
                if source == "openalex" and total is not None and total > len(records):
                    status, error = "incomplete", "Fin de pagination avant le total annoncé"
                break
            if nxt in seen:
                status, error = "incomplete", "Jeton de pagination répété"
                break
            seen.add(nxt)
            cursor = nxt
    except Exception as exc:
        status = "error"
        error = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
    return records, dict(source=source, query_id=query["id"], axe=query["axe"],
                         query=query[source], debut_utc=started, fin_utc=now(),
                         total_annonce=total, notices=len(records), pages=page,
                         statut=status, erreur=error)

def deduplicate(raw):
    """DOI en priorité ; titre exact normalisé + année si DOI absent.
    Ne fusionne jamais deux DOI différents. Les cas douteux restent à contrôler.
    """
    groups = {}
    by_title = defaultdict(set)
    for i, r in enumerate(raw):
        title_key = (norm(r["title"]), str(r["year"] or ""))
        if r["doi"]:
            key = "doi:" + r["doi"]
            groups.setdefault(key, []).append((i, r))
            if all(title_key):
                by_title[title_key].add(key)
    for i, r in enumerate(raw):
        if r["doi"]:
            continue
        title_key = (norm(r["title"]), str(r["year"] or ""))
        matches = by_title[title_key]
        if all(title_key) and len(matches) == 1:
            key = next(iter(matches))
        elif all(title_key):
            key = "title:" + "|".join(title_key)
        else:
            key = "id:" + r["source"] + ":" + str(r["source_id"] or i)
        groups.setdefault(key, []).append((i, r))
    articles, provenance = [], []
    for n, (key, members) in enumerate(sorted(groups.items()), 1):
        aid = f"HPER-{n:06d}"
        ordered = sorted((r for _, r in members),
                         key=lambda r: (bool(r["doi"]), sum(bool(r[f]) for f in FIELDS)),
                         reverse=True)
        best = ordered[0].copy()
        for f in FIELDS:
            if not best.get(f):
                best[f] = next((r[f] for r in ordered if r.get(f)), "")
        best.update(article_id=aid,
                    sources=";".join(sorted({r["source"] for r in ordered})),
                    queries=";".join(sorted({r["query_id"] for r in ordered})),
                    axes=";".join(sorted({r["axe"] for r in ordered})),
                    dedup_key=key, decision="", motif="", annotation="")
        articles.append(best)
        for i, r in members:
            provenance.append(dict(article_id=aid, raw_row=i+1, source=r["source"],
                                   source_id=r["source_id"], query_id=r["query_id"]))
    return articles, provenance

def self_test():
    assert len(QUERIES) == 15 and len({q["id"] for q in QUERIES}) == 15
    assert oa_abstract({"test": [1], "Un": [0]}) == "Un test"
    def row(source, doi, source_id):
        return dict.fromkeys(FIELDS, "") | dict(source=source, source_id=source_id,
            doi=doi, title="Test", year=2020, query_id="RL-A", axe="record linkage")
    a, p = deduplicate([row("openalex", "10.1/test", "1"),
                       row("semantic_scholar", "", "2"),
                       row("openalex", "10.1/other", "3")])
    assert len(a) == 3 and len(p) == 3
    a, p = deduplicate([row("openalex", "10.1/test", "1"),
                       row("semantic_scholar", "", "2")])
    assert len(a) == 1 and len(p) == 2
    print("Autotests OK")

def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mode", choices=["pilote", "collecte"], default="pilote")
    parser.add_argument("--sources", nargs="+", choices=SOURCES, default=list(SOURCES))
    parser.add_argument("--queries", nargs="+", choices=[q["id"] for q in QUERIES])
    parser.add_argument("--cap", type=int, help="Plafond par requête et base (0 = sans plafond)")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    queries = [q for q in QUERIES if not args.queries or q["id"] in args.queries]
    cap = args.cap if args.cap is not None else (25 if args.mode == "pilote" else 0)
    if cap < 0:
        parser.error("--cap doit être positif ou nul")
    if args.preview:
        for q in queries:
            for source in args.sources:
                print(q["id"], source, q[source], sep="\t")
        return 0
    keys = {"openalex": os.getenv("OPENALEX_API_KEY", ""),
            "semantic_scholar": os.getenv("S2_API_KEY", "")}
    if "openalex" in args.sources and not keys["openalex"] and sys.stdin.isatty():
        keys["openalex"] = getpass.getpass("Clé OpenAlex gratuite (Entrée pour essai sans clé) : ")
    if "openalex" in args.sources and not keys["openalex"] and (not cap or cap > 100):
        parser.error("Une clé gratuite OpenAlex est nécessaire pour la pagination.")
    out = args.out or Path("HPER_" + args.mode + "_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    out.mkdir(parents=True, exist_ok=False)
    (out / "pages").mkdir()
    (out / "configuration.json").write_text(json.dumps(
        dict(mode=args.mode, cap=cap, sources=args.sources, queries=queries, date=now()),
        ensure_ascii=False, indent=2), encoding="utf-8")
    raw, journal = [], []
    for source in dict.fromkeys(args.sources):
        for q in queries:
            print(f"{source} / {q['id']} ...", flush=True)
            rows, log = collect(source, q, cap, keys[source], out)
            raw.extend(rows)
            journal.append(log)
            write_csv(out / "journal_recherches.csv", journal,
                      ["source", "query_id", "axe", "query", "debut_utc", "fin_utc",
                       "total_annonce", "notices", "pages", "statut", "erreur"])
            write_csv(out / "notices_brutes.csv", raw, FIELDS + ["query_id", "axe"])
            print(log["statut"], log["notices"], "/", log["total_annonce"], log["erreur"], flush=True)
    articles, provenance = deduplicate(raw)
    write_csv(out / "articles_a_examiner.csv", articles,
              ["article_id"] + FIELDS + ["sources", "queries", "axes", "dedup_key",
                                        "decision", "motif", "annotation"])
    write_csv(out / "provenance.csv", provenance,
              ["article_id", "raw_row", "source", "source_id", "query_id"])
    print(f"{len(raw)} notices -> {len(articles)} articles candidats ; dossier {out}")
    print("Pilote : les 25 premiers résultats ne sont pas un échantillon aléatoire.")
    failed = any(r["statut"] in ("error", "incomplete") for r in journal)
    if failed:
        print("ATTENTION : collecte incomplète ; consulter le journal.", file=sys.stderr)
    return 2 if failed else 0

if __name__ == "__main__":
    sys.exit(main())
