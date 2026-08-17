
import json
import os
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import List

import cv2
import numpy as np
import easyocr
from pdf2image import convert_from_path
from shutil import which


reader = easyocr.Reader(['en'],
    gpu=False ,
    detector=True,
    recognizer=True)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi import FastAPI, UploadFile, File, HTTPException

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).resolve().parent
POPPLER_PATH = r"C:\poppler-26.02.0\Library\bin"
UPLOAD_FOLDER = BASE_DIR / "uploads"
ORIGINAL_FOLDER = UPLOAD_FOLDER / "original"
PROCESSED_FOLDER = UPLOAD_FOLDER / "processed"
METADATA_FILE = BASE_DIR / "metadata.json"

# Keep this list deliberately small. More formats can be added after testing them.
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".pdf"}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB

ORIGINAL_FOLDER.mkdir(parents=True, exist_ok=True)
PROCESSED_FOLDER.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(UPLOAD_FOLDER)), name="uploads")

# Ensure metadata file exists and is a JSON list
if not METADATA_FILE.exists():
    with open(METADATA_FILE, "w", encoding="utf-8") as f:
        json.dump([], f)


@app.get("/")
def home():
    return {"message": "Backend is running successfully!"}


def deskew_image(image: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    edged = cv2.Canny(blur, 50, 150)
    contours, _ = cv2.findContours(edged, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)

    if not contours:
        return image

    largest = max(contours, key=cv2.contourArea)
    rect = cv2.minAreaRect(largest)
    angle = rect[-1]

    if angle < -45:
        angle = 90 + angle

    (h, w) = image.shape[:2]
    center = (w // 2, h // 2)
    M = cv2.getRotationMatrix2D(center, angle, 1.0)
    rotated = cv2.warpAffine(image, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    return rotated


def adaptive_threshold(image: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    thresh = cv2.adaptiveThreshold(
        blur,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        11,
        2,
    )
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    cleaned = cv2.morphologyEx(thresh, cv2.MORPH_OPEN, kernel)
    return cleaned


def extract_text_from_image(image: np.ndarray) -> str | None:
    try:
        image = cv2.resize(
            image,
            None,
            fx=1.2,
            fy=1.2,
            interpolation=cv2.INTER_CUBIC
        )
        results = reader.readtext(
            image,
            detail=1,
            paragraph=False
        )

        print("\n========== RAW EASYOCR RESULTS ==========")

        for result in results:
            print("TEXT:", result[1])
            print("CONFIDENCE:", result[2])
            print("BOX:", result[0])
            print("--------------------------------")

        print("=========================================\n")

        text = "\n".join([result[1] for result in results])

        return text.strip() if text else None

    except Exception as e:
        print("EasyOCR Error:", e)
        return None

def extract_text_from_pdf(pdf_path: Path) -> str | None:
    try:
        pdfinfo_path = which("pdfinfo")
        
        print("PDFINFO PATH:", pdfinfo_path)

        if not pdfinfo_path:
            raise RuntimeError(
            "pdfinfo not found. Please restart VS Code after adding Poppler to PATH."
            )

        pages = convert_from_path(
        str(pdf_path),
        dpi=300,
        poppler_path=POPPLER_PATH
     )

        all_text = []

        for page_number, page in enumerate(pages, start=1):

            print(f"\nProcessing PDF page {page_number}...")

            # PIL image -> OpenCV image
            image = np.array(page)

            image = cv2.cvtColor(
                image,
                cv2.COLOR_RGB2BGR
            )

            text = extract_text_from_image(image)

            if text:
                all_text.append(
                    f"--- Page {page_number} ---\n{text}"
                )

        final_text = "\n\n".join(all_text)

        print("\n========== PDF OCR END ==========")
        print(final_text)

        return final_text.strip() if final_text else None

    except Exception as e:
        print("PDF OCR Error:", e)
        return None

def convert_pdf_to_images(pdf_path: Path):
    try:
        images = convert_from_path(
            str(pdf_path),
            dpi=200,
            fmt="png"
        )

        cv_images = []

        for image in images:
            # PIL image -> OpenCV image
            cv_image = cv2.cvtColor(
                np.array(image),
                cv2.COLOR_RGB2BGR
            )

            cv_images.append(cv_image)

        return cv_images

    except Exception as e:
        print("PDF conversion error:", e)
        raise RuntimeError(
            "Could not convert PDF to image. Make sure Poppler is installed."
        )
    
def normalize_text(text: str) -> str:
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def find_first_match(text: str, pattern: str) -> str | None:
    match = re.search(pattern, text, re.IGNORECASE)
    return match.group(0).strip() if match else None

def extract_field(
    lines: list[str],
    keys: list[str],
    fallback_next_line: bool = True
) -> str | None:

    for i, line in enumerate(lines):
        normalized = line.strip().lower()

        for key in keys:
            key_lower = key.lower()

            # Exact label / label followed by colon
            if (
                normalized.startswith(key_lower + ":")
                or normalized == key_lower
            ):
                # Example: Name: Rajashri
                parts = line.split(":", 1)

                if len(parts) > 1 and parts[1].strip():
                    return parts[1].strip()

                # Example:
                # Name
                # Rajashri
                if fallback_next_line and i + 1 < len(lines):
                    return lines[i + 1].strip()

    return None



def parse_adhar(text: str) -> dict[str, str]:

    lines = normalize_text(text).splitlines()

    fields: dict[str, str] = {
        "Document Type": "Aadhaar",
        "Aadhaar Number": "",
        "Name": "",
        "DOB": "",
        "Gender": "",
        "Address": "",
    }

    # ==========================================
    # 1. AADHAAR NUMBER
    # ==========================================

    # First try normal 12 digit Aadhaar format
    aadhaar_match = re.search(
        r"\b\d{4}\s+\d{4}\s+\d{4}\b",
        text
    )

    if aadhaar_match:
        fields["Aadhaar Number"] = aadhaar_match.group(0)

    else:
        # Fallback:
        # OCR sometimes breaks Aadhaar number across lines
        digits = re.findall(r"\d", text)

        # Look for 12 consecutive digits
        for i in range(len(digits) - 11):
            candidate = "".join(digits[i:i + 12])

            if len(candidate) == 12:
                fields["Aadhaar Number"] = (
                    f"{candidate[:4]} "
                    f"{candidate[4:8]} "
                    f"{candidate[8:]}"
                )
                break

    # ==========================================
    # 2. DOB
    # ==========================================

    dob_match = re.search(
        r"\b\d{2}[-/]\d{2}[-/]\d{4}\b",
        text
    )

    if dob_match:
        fields["DOB"] = dob_match.group(0)

    # ==========================================
    # 3. GENDER
    # ==========================================

    gender_match = re.search(
        r"\b(MALE|FEMALE|TRANSGENDER)\b",
        text,
        re.IGNORECASE
    )

    if gender_match:
        fields["Gender"] = gender_match.group(1).upper()

    # ==========================================
    # 4. NAME
    # ==========================================

    def is_valid_aadhaar_name(line: str) -> bool:

        line = line.strip()

        if not line:
            return False

        # Name mein number nahi hona chahiye
        if re.search(r"\d", line):
            return False

        lower = line.lower()

        unwanted_words = [
            "government",
            "india",
            "authority",
            "unique",
            "identification",
            "enrolment",
            "aadhaar",
            "address",
            "male",
            "female",
            "dob",
            "date",
            "birth",
            "signature",
            "valid",
            "your",
            "vid",
            "school",
            "road",
            "street",
            "po-",
            "ps",
            "near",
            "district",
            "cuttack",
            "odisha",
        ]

        if any(word in lower for word in unwanted_words):
            return False

        # Sirf alphabets + spaces
        if not re.fullmatch(r"[A-Za-z .'-]+", line):
            return False

        words = line.split()

        # Normal person name: 1-5 words
        if not (1 <= len(words) <= 5):
            return False

        # Bahut chhota OCR garbage avoid karo
        if len(line) < 4:
            return False

        return True

    # DOB ke just pehle/aas-paas Name search karo
    if fields["DOB"]:

        dob_index = None

        for i, line in enumerate(lines):

            if fields["DOB"] in line:
                dob_index = i
                break

        if dob_index is not None:

            # DOB se pehle ke 5 lines check karo
            for i in range(
                max(0, dob_index - 5),
                dob_index
            ):

                candidate = lines[i].strip()

                if is_valid_aadhaar_name(candidate):

                    fields["Name"] = candidate

                    print(
                        "FOUND AADHAAR NAME:",
                        candidate
                    )

                    break

    # ==========================================
    # 5. NAME FALLBACK
    # ==========================================

    # Agar DOB ke paas Name nahi mila,
    # poori OCR list mein search karo.
    if not fields["Name"]:

        for line in lines:

            if is_valid_aadhaar_name(line):

                # Address-looking lines ko avoid karo
                lower = line.lower()

                if any(
                    word in lower
                    for word in [
                        "jayapur",
                        "belagachhia",
                        "barang",
                        "cuttack",
                        "odisha"
                    ]
                ):
                    continue

                fields["Name"] = line

                print(
                    "FOUND AADHAAR NAME FALLBACK:",
                    line
                )

                break

    # ==========================================
    # 6. ADDRESS
    # ==========================================

    address_lines = []

    # Aadhaar address ke common keywords
    address_keywords = [
        "po-",
        "po ",
        "ps",
        "near",
        "road",
        "street",
        "village",
        "district",
        "city",
        "odisha",
        "cuttack",
        "jayapur",
        "belagachhia",
        "barang",
    ]

    # Postal PIN ke aas-paas address identify karo
    pin_index = None

    for i, line in enumerate(lines):

        if re.search(r"\b\d{6}\b", line):

            # Aadhaar number ko PIN na samjhein
            if not re.search(
                r"\b\d{4}\s*\d{4}\s*\d{4}\b",
                line
            ):
                pin_index = i
                break

    if pin_index is not None:

        # PIN se pehle maximum 10 lines
        start_index = max(
            0,
            pin_index - 10
        )

        for line in lines[start_index:pin_index + 1]:

            clean_line = line.strip()

            if not clean_line:
                continue

            lower = clean_line.lower()

            # Unwanted OCR lines remove karo
            if any(
                word in lower
                for word in [
                    "government",
                    "authority",
                    "enrolment",
                    "signature",
                    "aadhaar",
                    "your aadhaar",
                    "vid",
                ]
            ):
                continue

            # Sirf random single characters ignore karo
            if len(clean_line) <= 2:
                continue

            address_lines.append(clean_line)

    if address_lines:

        fields["Address"] = ", ".join(
            address_lines
        )

        print(
            "FOUND AADHAAR ADDRESS:",
            fields["Address"]
        )

    # ==========================================
    # 7. DEBUG
    # ==========================================

    print("\n========== FINAL AADHAAR DETAILS ==========")
    print("AADHAAR:", fields["Aadhaar Number"])
    print("NAME:", fields["Name"])
    print("DOB:", fields["DOB"])
    print("GENDER:", fields["Gender"])
    print("ADDRESS:", fields["Address"])
    print("===========================================\n")

    return fields
    
def is_valid_person_name(line: str) -> bool:
    line = line.strip()

    if not line:
        return False

    # Numbers nahi hone chahiye
    if re.search(r"\d", line):
        return False

    # Common unwanted/address words
    unwanted = [
        "plot",
        "sector",
        "road",
        "street",
        "building",
        "flat",
        "house",
        "district",
        "city",
        "navi",
        "mumbai",
        "belapur",
        "thane",
        "maharashtra",
        "address",
        "income",
        "government",
        "govt",
        "department",
        "signature",
        "card",
        "father",
        "name",
        "date",
        "birth",
        "pan",
        "valid",
        "lost",
        "found",
    ]

    lower = line.lower()

    if any(word in lower for word in unwanted):
        return False

    # Person name normally 1-5 words
    words = line.split()

    if len(words) > 5:
        return False

    # Very short OCR garbage avoid karo
    if len(line) < 4:
        return False

    # Mostly alphabetic hona chahiye
    letters = re.sub(r"[^A-Za-z]", "", line)

    if len(letters) < 4:
        return False

    # OCR garbage jaise "fanT", "Cut" ko avoid karne ke liye
    # uppercase full-name ko preference denge
    if not line.isupper():
        return False

    return True


def parse_pan(text: str) -> dict[str, str]:

    lines = normalize_text(text).splitlines()

    fields: dict[str, str] = {
        "Document Type": "PAN",
        "PAN Number": "",
        "Name": "",
        "Father's Name": "",
        "DOB": "",
    }

    # ==========================================
    # PAN NUMBER
    # ==========================================

    pan_match = re.search(
        r"\b[A-Z]{5}[0-9]{4}[A-Z]\b",
        text.upper()
    )

    if pan_match:
        fields["PAN Number"] = pan_match.group(0)

    # ==========================================
    # DOB
    # ==========================================

    dob_match = re.search(
        r"\b\d{2}[-/]\d{2}[-/]\d{4}\b",
        text
    )

    if dob_match:
        fields["DOB"] = dob_match.group(0)

    # ==========================================
    # NAME
    # ==========================================

    for i, line in enumerate(lines):

        lower = line.lower().strip()

        if lower == "name" or (
            "name" in lower and "father" not in lower
        ):

            # Search next few OCR lines
            for j in range(i + 1, min(i + 6, len(lines))):

                candidate = lines[j].strip()

                if is_valid_person_name(candidate):

                    fields["Name"] = candidate

                    print("FOUND PAN NAME:", candidate)

                    break

            if fields["Name"]:
                break

    # ==========================================
    # FATHER'S NAME
    # ==========================================

    for i, line in enumerate(lines):

        lower = line.lower().strip()

        if "father" in lower and "name" in lower:

            # Search next few OCR lines
            for j in range(i + 1, min(i + 6, len(lines))):

                candidate = lines[j].strip()

                if is_valid_person_name(candidate):

                    fields["Father's Name"] = candidate

                    print("FOUND FATHER NAME:", candidate)

                    break

            if fields["Father's Name"]:
                break

    # ==========================================
    # DEBUG
    # ==========================================

    print("\n========== FINAL PAN DETAILS ==========")
    print("PAN:", fields["PAN Number"])
    print("NAME:", fields["Name"])
    print("FATHER:", fields["Father's Name"])
    print("DOB:", fields["DOB"])
    print("=======================================\n")

    return fields
   
def is_valid_dl_name(line: str) -> bool:
    line = line.strip()

    if not line:
        return False

    if re.search(r"\d", line):
        return False

    if not re.fullmatch(r"[A-Za-z .'-]+", line):
        return False

    lower = line.lower()
    unwanted = [
        "government",
        "india",
        "licence",
        "license",
        "driving",
        "address",
        "present",
        "date",
        "birth",
        "signature",
        "valid",
        "authority",
        "state",
        "district",
        "city",
        "road",
        "street",
        "house",
        "plot",
        "ward",
        "office",
    ]

    if any(word in lower for word in unwanted):
        return False

    words = line.split()
    if not (1 <= len(words) <= 5):
        return False

    if len(line) < 3:
        return False

    letters = re.sub(r"[^A-Za-z]", "", line)
    if len(letters) < 3:
        return False

    return True


def parse_dl(text: str) -> dict[str, str]:

    lines = normalize_text(text).splitlines()

    fields = {
        "Document Type": "Driving Licence",
        "License Number": "",
        "Name": "",
        "DOB": "",
        "Address": "",
        "Issued By": "",
    }

    # ==================================================
    # 1. LICENSE NUMBER
    # ==================================================

    upper_text = text.upper()

# OCR kabhi-kabhi O ko 0 aur 0 ko O read karta hai
    dl_match = re.search(
    r"\b(?:DL\s*NO\.?\s*)?([A-Z0-9]{4}\s*\d{10,})\b",
    upper_text
    )

    if dl_match:

        license_number = dl_match.group(1)

        # OCR correction
        license_number = license_number.replace(" ", "")

        # First 4 characters should normally be state/RTO code
        # Example: OD02
        if license_number[:4] == "ODO2":
            license_number = "OD02" + license_number[4:]

        fields["License Number"] = license_number

    # ==================================================
    # 2. NAME
    # ==================================================

    for i, line in enumerate(lines):

        if line.strip().lower() == "name":

            if i + 1 < len(lines):
                candidate = lines[i + 1].strip()

                if re.fullmatch(
                    r"[A-Za-z .'-]+",
                    candidate
                ):
                    fields["Name"] = candidate

            break

    # ==================================================
    # 3. DOB
    # ==================================================

    # IMPORTANT:
    # Sirf "Date Of Birth" ke immediately baad wali
    # date ko DOB maana jayega.

    for i, line in enumerate(lines):

        if "date of birth" in line.lower():

            # Same line mein DOB ho sakta hai
            same_line = re.search(
                r"\b\d{2}[-/]\d{2}[-/]\d{4}\b",
                line
            )

            if same_line:
                fields["DOB"] = same_line.group(0)
                break

            # Next 2 lines mein DOB search karo
            for j in range(
                i + 1,
                min(i + 3, len(lines))
            ):

                dob_match = re.search(
                    r"\b\d{2}[-/]\d{2}[-/]\d{4}\b",
                    lines[j]
                )

                if dob_match:

                    fields["DOB"] = dob_match.group(0)

                    break

            if fields["DOB"]:
                break

    # ==================================================
    # 4. ADDRESS
    # ==================================================

    address_lines = []

    address_started = False

    for i, line in enumerate(lines):

        clean_line = line.strip()

        lower = clean_line.lower()

        # ----------------------------------------------
        # ADDRESS START
        # ----------------------------------------------

        if "present address" in lower:

            address_started = True
            continue

        if not address_started:
            continue

        # ----------------------------------------------
        # ADDRESS END
        # ----------------------------------------------

        # Emergency contact ke baad address khatam

        # Licensing authority bhi address ka part nahi
        if (
            "licencing authority" in lower
             or "licensing authority" in lower
             or "lcencing aulhorily" in lower
             or "licencing aulhorily" in lower
            ):
            break

        if lower.startswith("rto "):
            break

        # ----------------------------------------------
        # PHONE NUMBER REMOVE
        # ----------------------------------------------

        if re.fullmatch(r"\d{10}", clean_line):
            continue

        # ----------------------------------------------
        # RANDOM OCR NUMBERS REMOVE
        # ----------------------------------------------

        if re.fullmatch(r"\d+", clean_line):
            continue

        # ----------------------------------------------
        # EMPTY / VERY SHORT OCR
        # ----------------------------------------------

        if len(clean_line) <= 2:
            continue

        # ----------------------------------------------
        # UNWANTED LABELS
        # ----------------------------------------------

        unwanted = [
            "emergency contact number",
            "emergency contacl number",
            "holder's signature",
            "holder s signature",
            "licencing authority",
            "licensing authority",
        ]

        if any(
            word in lower
            for word in unwanted
        ):
            continue

        # ----------------------------------------------
        # ADD ADDRESS LINE
        # ----------------------------------------------

        address_lines.append(clean_line)

    if address_lines:

        fields["Address"] = ", ".join(address_lines)

    # ==================================================
    # 5. ISSUED BY
    # ==================================================

    for i, line in enumerate(lines):

        lower = line.lower()

        if "issued by" in lower:

            # Ignore header-like "ISSUED BY ODISHA"
            if "issued by odisha" in lower:
                fields["Issued By"] = "ODISHA"
                break

            if i + 1 < len(lines):

                candidate = lines[i + 1].strip()

                if candidate:
                    fields["Issued By"] = candidate

                    break

    # ==================================================
    # DEBUG
    # ==================================================

    print("\n========== FINAL DL DETAILS ==========")

    print(
        "DL:",
        fields["License Number"]
    )

    print(
        "NAME:",
        fields["Name"]
    )

    print(
        "DOB:",
        fields["DOB"]
    )

    print(
        "ADDRESS:",
        fields["Address"]
    )

    print(
        "ISSUED BY:",
        fields["Issued By"]
    )

    print(
        "======================================\n"
    )

    return fields
       
def parse_generic(text: str) -> dict[str, str]:
    lines = normalize_text(text).splitlines()
    fields: dict[str, str] = {"Document Type": "Unknown"}
    patterns = {
        "Name": ["name", "नाम"],
        "DOB": ["dob", "date of birth", "birth date", "जन्म तिथि"],
        "Gender": ["gender", "लिंग"],
        "Email": ["email", "e-mail"],
        "Phone": ["phone", "mobile", "contact"],
        "Address": ["address", "पता"],
    }

    for field_name, keys in patterns.items():
        value = extract_field(lines, keys)
        if value:
            fields[field_name] = value

    if not any(k in fields for k in ["Name", "DOB", "Gender", "Address"]):
        for i, line in enumerate(lines[:8]):
            if "name" not in fields and len(line.split()) <= 5 and line.isupper():
                fields["Name"] = line.strip()
            if "DOB" not in fields and re.search(r"\b\d{2}[\-/]\d{2}[\-/]\d{4}\b", line):
                fields["DOB"] = line.strip()
    return fields


def format_document_details(details: dict[str, str]) -> str:
    return "\n".join(f"{key}: {value}" for key, value in details.items() if value)


def parse_document_details(text: str) -> dict[str, str] | None:

    if not text:
        return None

    normalized = normalize_text(text)

    # PAN
    if re.search(
        r"\b[A-Z]{5}[0-9]{4}[A-Z]\b",
        normalized
    ):
        return parse_pan(normalized)

    # Aadhaar
    if (
        re.search(r"\d{4}\s*\d{4}\s*\d{4}", normalized)
        or
        "aadhaar" in normalized.lower()
        or
        "unique identification authority" in normalized.lower()
    ):
        return parse_adhar(normalized)

    # Driving Licence
    if (
        "driving licence" in normalized.lower()
        or
        "driving license" in normalized.lower()
        or
        "dl no" in normalized.lower()
        or
        "present address" in normalized.lower()
    ):
        return parse_dl(normalized)

    # Generic
    return parse_generic(normalized)

@app.post("/upload")
async def upload_image(file: UploadFile = File(...)):
    print("Uploaded file:", file.filename)

    original_path = None
    processed_path = None

    try:
        # ==========================================
        # 1. CHECK FILE NAME
        # ==========================================
        if not file.filename:
            raise HTTPException(
                status_code=400,
                detail="A file name is required."
            )

        # ==========================================
        # 2. CHECK FILE EXTENSION
        # ==========================================
        extension = Path(file.filename).suffix.lower()

        if extension not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail="Only JPG, JPEG, PNG and PDF files are allowed."
            )

        # ==========================================
        # 3. CREATE UNIQUE FILE NAME
        # ==========================================
        document_id = str(uuid.uuid4())

        stored_filename = f"{document_id}{extension}"

        original_path = ORIGINAL_FOLDER / stored_filename

        # ==========================================
        # 4. SAVE ORIGINAL FILE
        # ==========================================
        total_size = 0

        with open(original_path, "wb") as buffer:

            while True:

                chunk = await file.read(1024 * 1024)

                if not chunk:
                    break

                total_size += len(chunk)

                if total_size > MAX_FILE_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="File must be 10 MB or smaller."
                    )

                buffer.write(chunk)

        print("Saved Path:", original_path)
        print("Exists:", original_path.exists())
        print("Size:", os.path.getsize(original_path))

        # ==========================================
        # VARIABLES
        # ==========================================

        processed_url = None
        extracted_text = None
        parsed_details = None

        # ==========================================
        # 5. IMAGE PROCESSING + OCR
        # ==========================================

        if extension in {".jpg", ".jpeg", ".png"}:

            print("Processing image...")

            image = cv2.imdecode(
                np.fromfile(
                    str(original_path),
                    dtype=np.uint8
                ),
                cv2.IMREAD_COLOR
            )

            if image is None:
                raise HTTPException(
                    status_code=400,
                    detail="The uploaded image could not be read."
                )

            print("Image successfully read!")
            print("Image shape:", image.shape)

            # Deskew
            normalized = deskew_image(image)

            # Threshold
            processed = adaptive_threshold(normalized)

            # Save processed image
            processed_filename = f"{document_id}.png"
            processed_path = PROCESSED_FOLDER / processed_filename

            if not cv2.imwrite(
                str(processed_path),
                processed
            ):
                raise RuntimeError(
                    "Could not save the processed image."
                )

            processed_url = f"/uploads/processed/{processed_filename}"

            # OCR
            extracted_text = extract_text_from_image(image)

            print("\n========== FINAL IMAGE OCR TEXT ==========")
            print(extracted_text)
            print("==========================================")

            # Parse document
            if extracted_text:
                parsed_details = parse_document_details(
                    extracted_text
                )

            print("\n========== PARSED DETAILS ==========")
            print(parsed_details)
            print("====================================")


        elif extension == ".pdf":

            print("\n========== PDF PROCESSING START ==========")
            print("PDF uploaded successfully.")
            print("Starting PDF OCR...")
            print("Using Poppler:", POPPLER_PATH)

            try:

                # Convert every PDF page into an image
                pages = convert_from_path(
                    str(original_path),
                    dpi=150,
                    poppler_path=POPPLER_PATH
                )

                all_text = []

                for page_number, page in enumerate(
                    pages,
                    start=1
                ):

                    print(
                        f"\nProcessing PDF page {page_number}..."
                    )

                    # PIL image -> NumPy
                    image = np.array(page)

                    # RGB -> BGR
                    image = cv2.cvtColor(
                        image,
                        cv2.COLOR_RGB2BGR
                    )

                    print(
                        "PDF page image shape:",
                        image.shape
                    )

                    # OCR
                    page_text = extract_text_from_image(
                        image
                    )

                    if page_text:

                        all_text.append(
                            f"--- Page {page_number} ---\n"
                            f"{page_text}"
                        )

                # Combine all PDF pages
                extracted_text = "\n\n".join(
                    all_text
                )

                if not extracted_text:
                    extracted_text = None

                print(
                    "\n========== FINAL PDF OCR TEXT =========="
                )

                print(extracted_text)

                print(
                    "========================================"
                )

                # Parse document details
                if extracted_text:

                    parsed_details = (
                        parse_document_details(
                            extracted_text
                        )
                    )

                    print(
                        "\n========== PDF PARSED DETAILS =========="
                    )

                    print(parsed_details)

                    print(
                        "========================================"
                    )

            except Exception as e:

                print(
                    "PDF OCR ERROR:",
                    str(e)
                )

                raise RuntimeError(
                    f"PDF OCR failed: {str(e)}"
                )

        # ==========================================
        # 7. DETAILS TEXT
        # ==========================================

        details_text = (
            format_document_details(parsed_details)
            if parsed_details
            else extracted_text
        )

        # ==========================================
        # 8. CREATE METADATA RECORD
        # ==========================================

        new_record = {

            "id": document_id,

            "filename": file.filename,

            "stored_filename": stored_filename,

            "file_type": extension.removeprefix("."),

            "size": total_size,

            "original_url":
                f"/uploads/original/{stored_filename}",

            "processed_url": processed_url,

            "upload_time":
                datetime.now().isoformat(
                    timespec="seconds"
                ),

            "extracted_text": extracted_text,

            "parsed_details": parsed_details,

            "details_text": details_text,
        }

        # ==========================================
        # 9. READ OLD METADATA
        # ==========================================

        with open(
            METADATA_FILE,
            "r",
            encoding="utf-8"
        ) as f:

            data = json.load(f)

        # ==========================================
        # 10. ADD NEW RECORD
        # ==========================================

        data.append(new_record)

        # ==========================================
        # 11. SAVE METADATA
        # ==========================================

        tmp = str(METADATA_FILE) + ".tmp"

        with open(
            tmp,
            "w",
            encoding="utf-8"
        ) as f:

            json.dump(
                data,
                f,
                indent=4,
                ensure_ascii=False
            )

        os.replace(
            tmp,
            METADATA_FILE
        )

        # ==========================================
        # 12. RESPONSE
        # ==========================================

        return {

            "message":
                "Document uploaded successfully!",

            "extracted_text":
                extracted_text,

            **new_record
        }

    # ==============================================
    # HTTP ERROR
    # ==============================================

    except HTTPException as e:

        print(
            "HTTP ERROR:",
            e.detail
        )

        if original_path and original_path.exists():

            original_path.unlink()

        if processed_path and processed_path.exists():

            processed_path.unlink()

        raise

    # ==============================================
    # OTHER ERROR
    # ==============================================

    except Exception as e:

        print(
            "UPLOAD ERROR:",
            str(e)
        )

        if original_path and original_path.exists():

            original_path.unlink()

        if processed_path and processed_path.exists():

            processed_path.unlink()

        raise HTTPException(
            status_code=500,
            detail=str(e)
        )

    # ==============================================
    # CLOSE FILE
    # ==============================================

    finally:

        await file.close()

@app.get("/files")
def list_files() -> List[dict]:
    """Return the list of uploaded file metadata."""
    try:
        with open(METADATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data
    except Exception:
        raise HTTPException(status_code=500, detail="Failed to read metadata")
