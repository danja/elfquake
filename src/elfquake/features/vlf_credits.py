"""Credit source observations wherever a jointly trained encoder is used."""
import csv
from pathlib import Path

MOSHIRI_DOI = "10.34515/DATA.GND-0032-0002-0201_v01"
MOSHIRI_CREDIT = (
    "K. Shiokawa and Y. Otsuka (2022), Moshiri, Japan, ground ELF/VLF crossed-loop "
    "magnetic field data, ERG Science Center, ISEE, Nagoya University. "
    f"https://doi.org/{MOSHIRI_DOI}. Scientific research only. "
    "Contact Kazuo Shiokawa before publication or presentation."
)


def tile_credits(rows):
    stations = {row["station"].lower() for row in rows if row["source"] == "isee_japan"}
    return [MOSHIRI_CREDIT] if stations & {"mos", "moshiri"} else []


def embedding_credits(source: str, path: Path | None):
    if source != "embeddings" or path is None:
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        rows = csv.DictReader(handle)
        if "encoder_data_credit" in (rows.fieldnames or []):
            credit = next(rows, {}).get("encoder_data_credit")
            return [credit] if credit else []
        # Older joint exports carry station identifiers but no explicit credit.
        return tile_credits(rows)
