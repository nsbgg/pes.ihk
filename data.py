# pes_ihk_fetch.py
# Fetch + parse IHK Prüfungsstatistik (pes.ihk.de) for termin/beruf and 3 PMs
# Output format: list of 3 dicts (pm1, pm2, pm3) with totals, notes, AP1/AP2.

import json
import re
from copy import deepcopy
from typing import Any, Dict, List
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup

URL = "https://pes.ihk.de/Auswertung.cfm"

TEMPLATE: Dict[str, Any] = {
    "anzahlDerTeilnehmer": "",
    "anzahlDerTeilnehmeBestanden": "",
    "gesamtpunktzahlDurchschnitt": "",
    "note": {"1": "", "2": "", "3": "", "4": "", "5": "", "6": ""},
    "ap1": {"einrichtungArbeitsplatz": ""},
    "ap2": {
        "planenSoftwareprojekt": "",
        "planenSoftwareprodukt": "",
        "entwicklungAlgorithmen": "",
        "wiso": "",
    },
}

TITLE_TO_PATH = {
    "Anzahl der Teilnehmer": "anzahlDerTeilnehmer",
    "davon bestanden": "anzahlDerTeilnehmeBestanden",
    "Durchschnitt der Gesamtpunktzahl": "gesamtpunktzahlDurchschnitt",
    "Einrichten eines IT-gestützten Arbeitsplatzes": "ap1.einrichtungArbeitsplatz",
    "Planen und Umsetzen eines Softwareprojektes": "ap2.planenSoftwareprojekt",
    "Planen eines Softwareproduktes": "ap2.planenSoftwareprodukt",
    "Entwicklung und Umsetzung von Algorithmen": "ap2.entwicklungAlgorithmen",
    "Wirtschafts- und Sozialkunde": "ap2.wiso",
}

NOTE_RE = re.compile(r"^Note\s*([1-6])$", re.IGNORECASE)


def read_json(path: str | Path = "ihk.json") -> Any:
    """
    Read and parse ihk.json.

    :param path: Path to ihk.json (default: ./ihk.json)
    :return: Parsed JSON content (dict or list)
    :raises FileNotFoundError: if file does not exist
    :raises json.JSONDecodeError: if JSON is invalid
    """
    path = Path(path)

    if not path.exists():
        raise FileNotFoundError(f"ihk.json not found at: {path.resolve()}")

    with path.open("r", encoding="utf-8") as f:
        return json.load(f)

def write_file(data: Any, filename: str, overwrite: bool = False) -> Path:
    """
    Write data to a JSON file.

    :param data: Data to write (list / dict)
    :param filename: Output filename (e.g. "ihk_20244.json")
    :param overwrite: If False, fail when file exists
    :return: Path to written file
    """
    path = Path(filename)

    if path.exists() and not overwrite:
        raise FileExistsError(f"File already exists: {path}")

    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    return path

def norm(s: str) -> str:
    if not s:
        return ""
    s = s.replace("\xa0", " ")
    return re.sub(r"\s+", " ", s).strip()


def to_int_or_empty(s: str):
    s = norm(s)
    if not s:
        return ""
    # take first integer (handles "89,2 %" too but will return 89)
    m = re.search(r"\d+", s)
    return int(m.group(0)) if m else ""


def set_nested(obj: Dict[str, Any], path: str, value: Any) -> None:
    cur = obj
    parts = path.split(".")
    for p in parts[:-1]:
        cur = cur.setdefault(p, {})
    cur[parts[-1]] = value


def fetch_html(search: Dict[str, str]) -> str:
    """
    IMPORTANT: use GET params (matches browser onchange behavior)
    search must contain: termin, beruf, pm1, pm2, pm3
    """
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": "Mozilla/5.0",
            "Accept-Language": "de-DE,de;q=0.9",
            "Referer": "https://pes.ihk.de/",
        }
    )

    session.get("https://pes.ihk.de/", params={"termin": search["termin"]}, timeout=30)

    params = {
        "termin": search["termin"],
        "Beruf": search["beruf"],
        "pm1": search["pm1"],
        "pm2": search["pm2"],
        "pm3": search["pm3"],
    }
    r = session.get(URL, params=params, timeout=30)
    r.raise_for_status()
    return r.text


def parse_three_pms(html: str, search: Dict[str, str]) -> List[Dict[str, Any]]:
    soup = BeautifulSoup(html, "lxml")

    # Initialize results for pm1/pm2/pm3
    pms = [search["pm1"], search["pm2"], search["pm3"]]
    results: List[Dict[str, Any]] = []
    for pm in pms:
        obj = {"termin": search["termin"], "pm": pm, "beruf": search["beruf"]}
        obj.update(deepcopy(TEMPLATE))
        results.append(obj)

    # Parse all table rows
    for tr in soup.find_all("tr"):
        tds = tr.find_all("td")
        if not tds:
            continue

        # ---- A) Regular rows rendered either as 4 tds OR 8 tds (colspan=2 layout)
        # label + pm1 + pm2 + pm3
        if len(tds) in (4, 8):
            title = norm(tds[0].get_text(" ", strip=True))
            if not title:
                continue

            path = TITLE_TO_PATH.get(title)
            if path:
                if len(tds) == 4:
                    vals = [
                        to_int_or_empty(tds[1].get_text(" ", strip=True)),
                        to_int_or_empty(tds[2].get_text(" ", strip=True)),
                        to_int_or_empty(tds[3].get_text(" ", strip=True)),
                    ]
                else:
                    # 8-td layout:
                    # tds[0] label (colspan=2)
                    # values at tds[2], tds[4], tds[6] (each colspan=2)
                    vals = [
                        to_int_or_empty(tds[2].get_text(" ", strip=True)),
                        to_int_or_empty(tds[4].get_text(" ", strip=True)),
                        to_int_or_empty(tds[6].get_text(" ", strip=True)),
                    ]

                for i in range(3):
                    set_nested(results[i], path, vals[i])

        # ---- B) Note rows: can be 7 or 8 tds; "Note X" cell position varies
        texts = [norm(td.get_text(" ", strip=True)) for td in tds]
        note_idx = None
        grade = None
        for j, t in enumerate(texts):
            m = NOTE_RE.match(t)
            if m:
                note_idx = j
                grade = m.group(1)
                break
        if note_idx is not None and grade is not None:
            base = note_idx + 1
            # expect: count, (pct), count, (pct), count, (pct)
            if base + 4 < len(texts):
                counts = [
                    to_int_or_empty(texts[base + 0]),
                    to_int_or_empty(texts[base + 2]),
                    to_int_or_empty(texts[base + 4]),
                ]
                for i in range(3):
                    results[i]["note"][grade] = counts[i]

    return results


def fetch_and_parse(search: Dict[str, str]) -> List[Dict[str, Any]]:
    html = fetch_html(search)
    return parse_three_pms(html, search)


def getDataForYear(termin: str, beruf: str) -> List[Dict[str, Any]]:
    ihk_data = read_json("ihk.json")
    results = []
    for i in range(0, len(ihk_data), 3):
        group = ihk_data[i : i + 3]

        if group:
            group_len = len(group)
            search = {
                "termin": termin,
                "beruf": beruf,
                "pm1": group[0]["id"] if group_len > 0 else 999,
                "pm2": group[1]["id"] if group_len > 1 and group[1]["id"] else 999,
                "pm3": group[2]["id"] if group_len > 2 and group[2]["id"] else 999,
            }
            # print(search)
            # res = [search["pm1"], search["pm2"], search["pm3"]]

            data = fetch_and_parse(search)
            # print(data)
            results_by_pm = {r["pm"]: r for r in results}
            results_by_pm.update({d["pm"]: d for d in data})
            results[:] = list(results_by_pm.values())

    # print(results)
    return results

def fetch_base(termin: str, beruf: str) -> bool | None:
    try:
        search = {
                    "termin": termin,
                    "beruf": beruf,
                    "pm1": 999,
                    "pm2": 999,
                    "pm3": 999,
                }
        data = fetch_html(search) 
        if not data:
            print("[WARN] No data returned for base request:", search)
            return False
        return True
    except Exception as e:
        print("[ERROR] Base fetch failed:", e)
        return None


if __name__ == "__main__":
    # Example: Schleswig-Holstein, Hamburg, Niedersachsen
    # search = {
    #     "termin": "20242",  # Winter 2024/2025
    #     "beruf": "701701000000",  # FIAE
    #     "pm1": "1",
    #     "pm2": "2",
    #     "pm3": "3",
    # }

    # data = fetch_and_parse(search)
    # print(json.dumps(data, ensure_ascii=False, indent=2))
    berufe = [701701000000, 512001000000]

    year_start = 2009
    year_end = 2025
    
    results_all = {}

    for year in range(year_start, year_end + 1):
        termine = [f"{year}2", f"{year}4"]  # Summer and Winter terms
        for termin in termine:
            for beruf in berufe:
                if fetch_base(termin, str(beruf)):
                    data = getDataForYear(termin, str(beruf))
                    results_all[f"{termin}_{beruf}"] = data
                else:
                    print(f"[INFO] No data for termin {termin}, beruf {beruf}")
     
    write_file(results_all, "ihk_all_data.json", overwrite=True)

    # getDataForYear("20244", "701701000000")
