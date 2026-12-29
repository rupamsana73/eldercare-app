"""Local English OCR. Only the build downloads the pinned language model."""
import os
import shutil
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "tessdata"
MODEL = DATA / "eng.traineddata"
REV = "87416418657359cb625c412a48b6e1d6d41c29bd"


def binary():
    return shutil.which("tesseract") or next((
        str(path) for root in ("ProgramFiles", "ProgramFiles(x86)")
        if os.getenv(root)
        for path in [Path(os.environ[root]) / "Tesseract-OCR" / "tesseract.exe"]
        if path.is_file()
    ), None)


def available():
    if MODEL.is_file():
        try:
            import tesserocr
            return True
        except (ImportError, OSError):
            pass
    return bool(binary())


def read(image):
    if MODEL.is_file():
        import tesserocr
        with tesserocr.PyTessBaseAPI(path=str(DATA), lang="eng") as engine:
            engine.SetImage(image)
            return engine.GetUTF8Text()
    import pytesseract
    pytesseract.pytesseract.tesseract_cmd = binary() or "tesseract"
    return pytesseract.image_to_string(image, lang="eng", timeout=15)


def prepare():
    import requests
    from PIL import Image, ImageDraw, ImageFont
    DATA.mkdir(exist_ok=True)
    if not MODEL.exists():
        response = requests.get(
            f"https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/{REV}/eng.traineddata",
            timeout=30,
        )
        response.raise_for_status()
        temp = MODEL.with_suffix(".tmp")
        temp.write_bytes(response.content)
        temp.replace(MODEL)
    sample = Image.new("RGB", (640, 120), "white")
    ImageDraw.Draw(sample).text((24, 20), "Sample 12345", fill="black", font=ImageFont.load_default(size=54))
    if "12345" not in read(sample):
        raise RuntimeError("English OCR smoke test failed")
    print("English OCR smoke test passed")
