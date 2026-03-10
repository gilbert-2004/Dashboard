import base64
import io

import pandas as pd

from services import ServiceError


def decode_uploaded_excel(contents: str) -> pd.DataFrame:
    if not contents:
        raise ServiceError("Aucun fichier recu.")

    try:
        _, content_string = contents.split(",", 1)
        decoded = base64.b64decode(content_string)
        return pd.read_excel(io.BytesIO(decoded))
    except Exception as exc:
        raise ServiceError("Fichier Excel corrompu ou format non supporte.") from exc
