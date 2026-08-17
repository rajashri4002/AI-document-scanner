# AI Document Scanner

Project to upload photographed documents, process them in Python (FastAPI + OpenCV), extract text (OCR), and present structured JSON in a React frontend.

Quick start

1. Backend (Python)

```bash
cd backend
python -m venv .venv
.\.venv\Scripts\activate      # Windows
pip install -r requirements.txt
uvicorn main:app --reload
```

If you see `ModuleNotFoundError: No module named 'cv2'`, start the backend with the exact Python interpreter that has OpenCV installed:

```bash
"C:\Users\psraj\AppData\Local\Python\pythoncore-3.14-64\python.exe" -m uvicorn main:app --reload
```

Or simply run:

```bash
cd backend
run_backend.bat
```

Backend runs on `http://127.0.0.1:8000` by default. Endpoints:
- `POST /upload` — upload an image file (form field `file`)
- `GET /files` — list metadata of uploaded files

2. Frontend (React + Vite)

```bash
cd frontend
npm install
npm run dev
```

Frontend dev server runs on `http://localhost:5173` (Vite may pick another port if 5173 is busy).

Project structure

- `backend/` — FastAPI app and uploaded files
- `frontend/` — React app (Vite)

Notes
- Uploaded files are saved to `backend/uploads/` and metadata to `backend/metadata.json`.
- To run full image-processing features (OpenCV, Tesseract), install additional backend dependencies (step-by-step available in tasks).
