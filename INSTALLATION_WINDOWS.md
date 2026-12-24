# Windows Installation and Setup

## Requirements

- Windows 10 or later and Python 3.11.
- 8 GB RAM and CPU are sufficient for BM25, API, dashboard, and tests.
- Tesseract OCR is required for scanned PDFs. The parser uses `tesseract` from `PATH` or `C:\Program Files\Tesseract-OCR\tesseract.exe`.
- Dense and cross-encoder models are optional. They require `requirements-ml.txt`, model weights, and more memory/storage; use Colab for the GPU-backed experiments.

## Environment

From the repository root, create the environment only if it does not already exist, then activate it:

```powershell
if (!(Test-Path .venv\Scripts\python.exe)) { py -3.11 -m venv .venv }
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

The core requirements intentionally exclude pandas, scikit-learn, and the transformer runtime; Colab notebook dependencies are in `requirements-colab.txt`, while optional model dependencies are isolated in `requirements-ml.txt`. The application does not download pretrained weights at startup.

Install Tesseract separately using the official Windows installer. Confirm it is available with `tesseract --version`, or install it in the parser's default Windows location above.

## Configure and start

Set a private signing secret of at least 32 characters in the backend shell. This command generates a random development key for the current PowerShell session; do not commit or share it:

```powershell
$env:ATS_SECRET_KEY = & .venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

Provision a recruiter/admin account interactively (password input is hidden):

```powershell
.venv\Scripts\python.exe -m backend.app.auth_cli
```

Start the API in that shell:

```powershell
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload
```

In a second PowerShell window, start the recruiter interface:

```powershell
.venv\Scripts\Activate.ps1
$env:ATS_API_URL = "http://127.0.0.1:8000"
.venv\Scripts\python.exe -m streamlit run frontend\app.py
```

Visit `http://localhost:8501` for the dashboard or `http://127.0.0.1:8000/docs` for the API schema. Sign in with the provisioned account. Use BM25 mode when model files are not installed.

## Optional local transformer models

Only install this extra if you intentionally want local dense retrieval or reranking and have adequate disk/RAM:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-ml.txt
```

The exact model identifiers are `sentence-transformers/all-MiniLM-L6-v2` and `cross-encoder/ms-marco-MiniLM-L-6-v2`. They are lazy-loaded. Local execution defaults to CPU and local-only mode; missing package/weights produce HTTP 503. Any model download must be explicitly performed and cached by the operator. Model inference has not been verified in the current environment.

## Verification

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe scripts\validate_notebooks.py
git diff --check
```

For Colab notebooks, see `README.md` and `notebooks/fixtures/README.md`. The supplied evaluation data is synthetic and must not be presented as real candidate-ranking evidence.
