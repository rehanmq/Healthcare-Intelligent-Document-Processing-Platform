# Build and understand the project in five steps

## 1. Run the local application

Unzip the project. Open Terminal and change into the `healthcare-idp` folder. Confirm that `README.md`, `requirements.txt`, and `app/` are in that folder.

On your Mac:

```bash
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
cp .env.example .env
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Use Python 3.11 or 3.12. If a different interpreter is the default, use your installed `python3.12` or `python3.11` to create the environment. The running server occupies that terminal. Stop it with Control-C.

Open http://127.0.0.1:8000 in your browser. The API key is filled with `local-demo-key`, matching `.env.example`. No Azure key is needed for this step.

## 2. Demonstrate the complete workflow

1. Upload `samples/claim_01.pdf`.
2. Read the extracted member ID, provider NPI, service date, and amount.
3. Compare them with the source text and the included PDF.
4. Enter a reviewer ID, check the verification box, and accept.
5. Open the JSON export and audit view.
6. Upload `samples/claim_missing_amount.pdf`. Try acceptance, observe the missing-field failure, then supply a fictional amount such as `90.00` and accept.
7. Upload an enrollment form and provider correspondence example.

In demo mode, every document goes to review. This is intentional: the local label parser has no model confidence, and the application does not invent confidence percentages.

This first milestone proves API integration, document schemas, validation, correction, persistence, and downstream JSON output. It does not prove scanned-document OCR.

## 3. Connect Azure / AWS / GCP 

Follow [docs/azure-setup.md](docs/azure-setup.md). Start with `PROVIDER=azure_layout` and a Document Intelligence endpoint/key. Restart the server after changing `.env`.

Upload `samples/claim_scan.png`. This file is an image, so Azure must read its pixels. Inspect the returned fields and compare them to the image. Rule-based extraction still routes to review.

Then prepare enough varied labeled documents, train a classifier plus extraction models, set their IDs, and switch to `PROVIDER=azure_custom`. This enables the custom-model confidence path. The supplied seven evaluation PDFs are insufficient for a meaningful training/validation/test split.

Azure analysis can incur charges. Configure your resource and budget deliberately, no resources are created by this code.

## 4. Test and collect evidence

Open a second Terminal in the same folder, then activate the environment:

```bash
source .venv/bin/activate
python -m pytest
python -m scripts.evaluate --provider demo --output reports/demo-evaluation.json
python -m scripts.reconcile --baseline samples/legacy_baseline.json --target reports/demo-evaluation-predictions.json --output reports/reconciliation.json
```

The reconciliation sample contains one deliberately different amount. It demonstrates a migration-checking method without claiming a real Appian migration.

Once Azure is configured, run:

```bash
python -m scripts.evaluate --provider azure_layout --output reports/azure-layout-evaluation.json
```

For a meaningful OCR evaluation, create a separate manifest containing image-only or scanned PDFs, varied layouts, and manual ground-truth labels. Keep training, threshold tuning, and final testing separate. Do not present results on these seven clean templates as production accuracy.

Capture your own screenshots of upload, the review screen, a corrected exception, and accepted JSON. Add only fictional data to public screenshots. Learn to explain `extraction.py`, `validation.py`, and the review endpoint before using this project in an interview.

## 5. Publish the source on GitHub

Create an empty GitHub repository named `healthcare-idp`. Then run these commands from the project folder:

```bash
git init -b main
git add .
git status
git commit -m "Add healthcare document processing application"
git remote add origin https://github.com/YOUR_USERNAME/healthcare-idp.git
git push -u origin main
```

Replace `YOUR_USERNAME` with your GitHub username. Use GitHub's supported authentication flow. Before committing, confirm that `.env`, `data/`, and `reports/` are absent from the staged files. The `.gitignore` already excludes them. Upload the source tree, not the ZIP archive, so reviewers can browse the Python code.

If you use GitHub's browser upload, preserve `app/`, `scripts/`, `tests/`, `docs/`, and `samples/` at the repository root. Git is the easier way to include `.github/workflows/tests.yml` and `.gitignore`.

Suggested repository description:

> Healthcare document-processing portfolio with Azure Document Intelligence adapters, Python/FastAPI APIs, field validation, human review, and migration reconciliation.

Resume wording after you have run and understood the local version:

> Developed a Python/FastAPI document-processing application with required-field validation, a human-review interface, versioned corrections, and structured JSON export; implemented Azure Document Intelligence integration adapters.

After successfully running Azure OCR, you can describe the OCR work you tested. Add measured accuracy/latency only with the dataset size and conditions you actually evaluated. Custom-model training, Azure deployment, LLM summaries, and Appian migration require their own completed evidence.
