# Fictional sample data

All records in this folder are generated demonstration data. Names, member IDs, and plan IDs are fictional; the NPI-format string is a test value and is not a claim of a provider relationship.

- Seven `.pdf` files: text-based forms for local demonstrations and small smoke tests.
- Matching `.txt` files: the same source labels in UTF-8.
- `claim_scan.png`: raster image for the real Azure OCR path; demo mode rejects images.
- `manifest.json`: expected class and populated field values for evaluation.
- `legacy_baseline.json`: simulated legacy outputs with one intentionally wrong amount in `claim_02`.

The missing-amount claim deliberately omits a required field. The original label set does not invent a value for it. Human entry during a demo is separate from original extraction evaluation.

Regenerate with `python -m scripts.generate_samples` after installing development requirements.

This is not a training corpus or a healthcare benchmark. Use separate, more varied training, validation, and test sets for custom-model work.
