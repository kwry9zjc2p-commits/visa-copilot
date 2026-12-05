from abc import ABC,abstractmethod
class OCREngine(ABC):
    @abstractmethod
    def extract(self,path:str)->str: pass
class DummyOCR(OCREngine):
    """OCR fictif pour dev/test — retourne un texte fixe, jamais de vrai contenu."""
    def extract(self,path:str)->str:
        return "Nom: DUPONT Jean\nDate d'expiration: 31/12/2027\nDevise: EUR\nMontant: 1500"
class TesseractOCR(OCREngine):
    """OCR réel via Tesseract (à activer si installé)."""
    def extract(self,path:str)->str:
        try:
            import pytesseract
            from PIL import Image
            if path.endswith(".pdf"):
                # PDF: nécessite pdf2image ou fitz — non inclus par défaut
                raise NotImplementedError("PDF OCR nécessite pdf2image/fitz")
            img=Image.open(path)
            return pytesseract.image_to_string(img)
        except Exception:
            return ""
_engine:OCREngine=DummyOCR()
def set_engine(e:OCREngine): global _engine;_engine=e
def extract_text(path:str)->str:
    return _engine.extract(path)
