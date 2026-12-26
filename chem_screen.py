# /// script
# requires-python = ">=3.11"
# dependencies = ["rdkit"]
# ///
import json
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

from rdkit import Chem
from rdkit.Chem import QED, Descriptors, FilterCatalog, Lipinski

COMPOUNDS = [
    ("Nifedipine", "Western · Step 1 CCB"),
    ("Sildenafil", "Western · Step 2 PDE-5i"),
    ("Tadalafil", "Western · Step 2 PDE-5i (Cialis)"),
    ("Bosentan", "Western · Step 3 ERA"),
    ("Nintedanib", "Western · Multi-Kinase Antifibrotic"),
    ("Atorvastatin", "Repurposed · Endothelial"),
    ("Aprocitentan", "White-Space · Next-Gen EDNRA/B"),
    ("Deucravacitinib", "White-Space · Selective TYK2"),
    ("Belumosudil", "Early Frontier · ROCK2 Inhibitor"),
    ("Tanshinone IIA", "TCM · Danshen"),
    ("Curcumin", "TCM + Ayurveda · Turmeric"),
    ("Withaferin A", "Ayurveda · Ashwagandha"),
    ("Triptolide", "TCM · Thunder God Vine"),
    ("Asiaticoside", "TCM + Ayurveda · Centella"),
]

UA = {"User-Agent": "Mozilla/5.0 (compatible; SCLERO37/1.0)"}


def fetch_smiles(name):
    url = f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{quote(name)}/property/CanonicalSMILES,ConnectivitySMILES/JSON"
    data = json.loads(urlopen(Request(url, headers=UA), timeout=20).read())
    prop = data["PropertyTable"]["Properties"][0]
    return prop.get("CanonicalSMILES") or prop.get("ConnectivitySMILES") or prop.get("SMILES")


def main():
    root = Path("/Volumes/G-DRIVE SSD/SCLERO37-rebuild")
    lic = root / ".licenses" / "cheminformatics_core_LICENSE.txt"
    if not lic.exists():
        lic.parent.mkdir(parents=True, exist_ok=True)
        lic.write_text(
            f"Cheminformatics Terms Notice recorded {datetime.now().astimezone().isoformat(timespec='seconds')}\n"
            "RDKit (BSD 3-Clause, https://www.rdkit.org/), PubChem PUG REST, ChEMBL (CC BY-SA 3.0).\n"
            "Research use only.\n"
        )

    pains_params = FilterCatalog.FilterCatalogParams()
    pains_params.AddCatalog(FilterCatalog.FilterCatalogParams.FilterCatalogs.PAINS)
    pains_cat = FilterCatalog.FilterCatalog(pains_params)

    brenk_params = FilterCatalog.FilterCatalogParams()
    brenk_params.AddCatalog(FilterCatalog.FilterCatalogParams.FilterCatalogs.BRENK)
    brenk_cat = FilterCatalog.FilterCatalog(brenk_params)

    c = sqlite3.connect(root / "db" / "research.sqlite")
    c.execute("""
        create table if not exists chem_screening(
            name text primary key,
            category text,
            smiles text,
            mw real,
            clogp real,
            tpsa real,
            hbd integer,
            hba integer,
            rotb integer,
            qed real,
            lipinski_violations integer,
            pains_alerts text,
            brenk_alerts text,
            druggability_grade text,
            updated text
        )
    """)

    ts = datetime.now().astimezone().isoformat(timespec="seconds")
    out = []
    for name, cat in COMPOUNDS:
        time.sleep(0.25)
        smi = fetch_smiles(name)
        mol = Chem.MolFromSmiles(smi)
        if mol is None:
            continue
        mw = round(Descriptors.MolWt(mol), 1)
        clogp = round(Descriptors.MolLogP(mol), 2)
        tpsa = round(Descriptors.TPSA(mol), 1)
        hbd = int(Lipinski.NumHDonors(mol))
        hba = int(Lipinski.NumHAcceptors(mol))
        rotb = int(Lipinski.NumRotatableBonds(mol))
        qed = round(QED.qed(mol), 3)
        lip = sum([mw > 500, clogp > 5.0, hbd > 5, hba > 10])
        pains = sorted({m.GetDescription() for m in pains_cat.GetMatches(mol)})
        brenk = sorted({m.GetDescription() for m in brenk_cat.GetMatches(mol)})
        if pains:
            grade = "PAINS_FLAG"
        elif len(brenk) >= 2 or lip >= 2:
            grade = "CAUTION"
        elif brenk or lip == 1:
            grade = "MODERATE"
        else:
            grade = "CLEAN_DRUGLIKE"

        with c:
            c.execute(
                """insert or replace into chem_screening(
                    name,category,smiles,mw,clogp,tpsa,hbd,hba,rotb,qed,
                    lipinski_violations,pains_alerts,brenk_alerts,druggability_grade,updated
                ) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    name, cat, smi, mw, clogp, tpsa, hbd, hba, rotb, qed,
                    lip, json.dumps(pains), json.dumps(brenk), grade, ts,
                ),
            )
        out.append({
            "name": name, "category": cat, "mw": mw, "clogp": clogp, "tpsa": tpsa,
            "qed": qed, "lipinski": lip, "pains": pains, "brenk": brenk, "grade": grade,
        })
    c.close()
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
