import os, uuid
from pathlib import Path
STORAGE_DIR=os.getenv("STORAGE_DIR","./storage")
def save_file(content:bytes,doc_id:str,ext:str)->str:
    """Sauvegarde le fichier hors de la DB. En dev : disque local. En prod : S3 (à implémenter)."""
    Path(STORAGE_DIR).mkdir(parents=True,exist_ok=True)
    path=os.path.join(STORAGE_DIR,f"{doc_id}{ext}")
    with open(path,"wb") as f: f.write(content)
    return path
def delete_file(path:str):
    if os.path.exists(path): os.remove(path)
