"""Bounded TXT/Markdown/text-PDF import, without OCR or embedding startup."""
from io import BytesIO
from pathlib import Path
from pypdf import PdfReader
import config


def extract_text(filename, content):
    if len(content) > config.MAX_UPLOAD:
        raise ValueError('Le fichier dépasse 5 Mo.')
    extension = Path(filename or '').suffix.lower()
    if extension in ('.txt', '.md'):
        try:
            text = content.decode('utf-8-sig')
        except UnicodeDecodeError:
            raise ValueError('Le fichier doit être encodé en UTF-8.') from None
    elif extension == '.pdf':
        try:
            reader = PdfReader(BytesIO(content))
            if reader.is_encrypted:
                raise ValueError('PDF chiffré.')
            if len(reader.pages) > 50:
                raise ValueError('PDF limité à 50 pages.')
            parts = []
            for page in reader.pages:
                parts.append(page.extract_text() or '')
                if sum(map(len, parts)) > config.MAX_TEXT:
                    raise ValueError('Texte trop long.')
            text = '\n\n'.join(parts)
        except Exception:
            raise ValueError('PDF illisible, chiffré ou trop volumineux. Importez un PDF texte de 50 pages maximum.') from None
    else:
        raise ValueError('Formats acceptés : TXT, Markdown et PDF texte.')
    if len(text.strip()) < 10:
        raise ValueError('Aucun texte exploitable. Les PDF scannés nécessitent un OCR non inclus dans cette version.')
    if len(text) > config.MAX_TEXT:
        raise ValueError(f'Le texte dépasse la limite de {config.MAX_TEXT} caractères.')
    return text
