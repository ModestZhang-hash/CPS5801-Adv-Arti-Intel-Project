import pathlib, urllib.request, urllib.error, datetime, json, hashlib
base = pathlib.Path(__file__).resolve().parent
items = [
 ("STABILITY_FUNDING_2022", "https://stability.ai/news-updates/stability-ai-announces-101-million-in-funding-for-open-source-artificial-intelligence"),
 ("DELAWARE_HODES_2026", "https://www.courts.delaware.gov/opinions/download.aspx?id=396760"),
 ("COMPANIES_HOUSE_OVERVIEW", "https://find-and-update.company-information.service.gov.uk/company/12295325"),
 ("COMPANIES_HOUSE_ACCOUNTS_2023", "https://find-and-update.company-information.service.gov.uk/company/12295325/filing-history/MzQ0NzEyNTE1NWFkaXF6a2N4/document?download=1&format=pdf"),
 ("COMPANIES_HOUSE_ACCOUNTS_2022", "https://find-and-update.company-information.service.gov.uk/company/12295325/filing-history/MzM5NTIwMTYxMWFkaXF6a2N4/document?download=1&format=pdf"),
]
results = []
for key, url in items:
    started = datetime.datetime.now(datetime.timezone.utc).isoformat()
    rec = {"key": key, "url": url, "access_started_utc": started, "human_examination": False, "snapshot_limit": "Research source-access capture; not a T0 snapshot or human review."}
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=45) as response:
            body = response.read()
            ctype = response.headers.get("Content-Type", "")
            suffix = ".pdf" if "pdf" in ctype else ".html"
            filename = key + suffix
            (base / filename).write_bytes(body)
            rec.update({"http_status": response.status, "final_url": response.geturl(), "content_type": ctype, "headers": dict(response.headers), "snapshot_path": str(base / filename), "response_sha256": hashlib.sha256(body).hexdigest(), "response_bytes": len(body), "looks_like_pdf": body.startswith(b"%PDF")})
    except Exception as exc:
        rec.update({"error_type": type(exc).__name__, "error": str(exc)})
    rec["access_ended_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    (base / (key + ".access.json")).write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    results.append(rec)
(base / "HTTP_CAPTURE_RESULTS.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps([{k: r.get(k) for k in ("key", "http_status", "content_type", "response_bytes", "response_sha256", "looks_like_pdf", "error")} for r in results], ensure_ascii=False, indent=2))

