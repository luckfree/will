#!/usr/bin/env python3
"""
Find a QR code in an image (including within a larger picture) and extract decoded data.
Supports common formats (PNG, JPEG, etc.) and HEIC (e.g. iPhone photos).
"""

from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlparse

import cv2
import numpy as np


def load_image(path: Path) -> np.ndarray | None:
    """Load image as BGR numpy array. Handles HEIC via pillow-heif."""
    path = Path(path)
    suffix = path.suffix.lower()

    if suffix in (".heic", ".heif"):
        try:
            import pillow_heif
            pillow_heif.register_heif_opener()
            from PIL import Image
            pil_img = Image.open(path)
            if pil_img.mode != "RGB":
                pil_img = pil_img.convert("RGB")
            arr = np.array(pil_img)
            return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
        except ImportError:
            raise ImportError("HEIC support requires: pip install pillow-heif") from None
    else:
        img = cv2.imread(str(path))
        if img is None:
            raise ValueError(f"Could not load image: {path}")
        return img


def _looks_like_http_url(s: str) -> bool:
    if s.upper().startswith("WIFI:"):
        return False
    try:
        p = urlparse(s if "://" in s else "https://" + s)
        if p.scheme in ("http", "https") or s.lower().startswith("www."):
            return True
    except Exception:
        pass
    # Hostname-like string (e.g. example.com or example.com/path)
    return "." in s and " " not in s and len(s) < 2048


def _parse_qr_payload(data: str) -> dict[str, str]:
    """Turn decoded QR string into a flat name -> value map."""
    d = data.strip()
    out: dict[str, str] = {"raw": d}

    upper = d.upper()
    if upper.startswith("WIFI:"):
        out["type"] = "wifi"
        rest = d[5:]
        for part in rest.split(";"):
            part = part.strip()
            if not part or part == "":
                continue
            if ":" in part:
                k, _, v = part.partition(":")
                key = k.strip().upper()
                if key:
                    out[key.lower()] = v.strip()
        return out

    if upper.startswith("BEGIN:VCARD"):
        out["type"] = "vcard"
        for line in d.replace("\r\n", "\n").split("\n"):
            line = line.strip()
            if ":" not in line:
                continue
            k, _, v = line.partition(":")
            k = k.strip().upper()
            v = v.strip()
            if k and v and not k.startswith("BEGIN") and not k.startswith("END"):
                out[k.lower()] = v
        return out

    low = d.lower()
    if low.startswith("mailto:"):
        out["type"] = "mailto"
        rest = d[7:]
        if "?" in rest:
            addr, q = rest.split("?", 1)
            out["email"] = unquote(addr)
            for qk, qv in parse_qsl(q, keep_blank_values=True):
                out[f"mailto_{qk.lower()}"] = qv
        else:
            out["email"] = unquote(rest)
        return out

    if low.startswith("tel:"):
        out["type"] = "tel"
        out["number"] = d[4:].strip()
        return out

    if low.startswith("sms:") or low.startswith("smsto:"):
        out["type"] = "sms"
        rest = d.split(":", 1)[1]
        if "?" in rest:
            num, q = rest.split("?", 1)
            out["number"] = num.strip()
            for qk, qv in parse_qsl(q, keep_blank_values=True):
                out[f"sms_{qk.lower()}"] = qv
        else:
            out["number"] = rest.strip()
        return out

    if _looks_like_http_url(d):
        out["type"] = "url"
        normalized = d if "://" in d else "https://" + d
        out["url"] = d if d.lower().startswith("http") else normalized
        p = urlparse(normalized)
        out["scheme"] = p.scheme or ""
        out["netloc"] = p.netloc or ""
        out["path"] = p.path or ""
        if p.query:
            out["query"] = p.query
            for qk, qv in parse_qsl(p.query, keep_blank_values=True):
                out[f"q_{qk}"] = qv
        if p.fragment:
            out["fragment"] = p.fragment
        return out

    out["type"] = "text"
    return out


def extract_url_from_qr(image: np.ndarray) -> dict[str, str] | None:
    """
    Find a QR code in the image and return a dictionary of field names to values.

    Always includes ``raw`` (full decoded string). For URLs, includes ``url``,
    components (``scheme``, ``netloc``, ``path``, …), and each query parameter
    as ``q_<param_name>``. Other common formats: ``wifi``, ``vcard``, ``mailto``,
    ``tel``, ``sms``.

    Returns None if no QR code is found.
    """
    detector = cv2.QRCodeDetector()
    data, points, _ = detector.detectAndDecode(image)

    if not data or not data.strip():
        return None

    return _parse_qr_payload(data)


def find_qr_url(image_path: str | Path) -> dict[str, str] | None:
    """
    Load image from path, find QR code, and return decoded fields as a dict.
    """
    img = load_image(Path(image_path))
    return extract_url_from_qr(img)

import os

def list_only_files(directory_path):
    files_list = []
    # Iterate over all entries in the directory
    for entry_name in os.listdir(directory_path):
        # Create the full path to check if the entry is a file
        full_path = os.path.join(directory_path, entry_name)
        if os.path.isfile(full_path):
            files_list.append(entry_name)
    return files_list
def main():
    import sys

    # path = "/Users/eric/projects/will/QR/IMG_4590.heic"  # returns:  "https://1a4.com/GkEQMAACONAACDE4zQo"
    path = "/Users/eric/projects/will/QR/"  # returns:

    files = list_only_files(path)
    print(files)
    for file in files:
        print(f"trying to decode QR code from file:--- {file} ---")
        if file != ".DS_Store":
            try:
                qr_decoded = find_qr_url(path + file)
                print(qr_decoded)
            except Exception as e:
                print(f"-- {file}: error - {e}")
        else:
            print(f"skipping {file} because it is a .DS_Store")
    # path = "/Users/eric/projects/will/QR/"  # returns:
    # qr_decoded = find_qr_url(path)
    # print(qr_decoded)


    # qr_dir = Path(__file__).resolve().parent
    # if len(sys.argv) > 1:
    #     paths = [Path(p) for p in sys.argv[1:]]
    # else:
    #     paths = sorted(qr_dir.glob("*.heic")) + sorted(qr_dir.glob("*.HEIC"))
    #     if not paths:
    #         paths = sorted(qr_dir.glob("*.png")) + sorted(qr_dir.glob("*.jpg")) + sorted(qr_dir.glob("*.jpeg"))

    # if not paths:
    #     print("No images found. Pass image path(s) or put images in the script directory.")
    #     sys.exit(1)

    # for path in paths:
    #     path = Path(path)
    #     if not path.is_file():
    #         continue
    #     try:
    #         url = find_qr_url(path)
    #         if url:
    #             print(f"{path.name}: {url}")
    #         else:
    #             print(f"{path.name}: (no QR code or URL found)")
    #     except Exception as e:
    #         print(f"{path.name}: error - {e}")


if __name__ == "__main__":
    main()
