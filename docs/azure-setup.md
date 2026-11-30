# Connect Azure AI Document Intelligence

## Start with layout OCR

1. Create an Azure Document Intelligence resource using the Azure portal. Record its endpoint and one access key from the resource's key/endpoint view.
2. Edit your local `.env`:

```dotenv
PROVIDER=azure_layout
API_KEY=replace-with-a-long-random-local-key
AZURE_DOCUMENT_ENDPOINT=https://YOUR_RESOURCE.cognitiveservices.azure.com/
AZURE_DOCUMENT_KEY=YOUR_RESOURCE_KEY
```

3. Restart Uvicorn. Enter the new application API key in the review interface. The application API key and Azure resource key are different credentials. Never enter the Azure resource key in the browser UI or commit it to Git.
4. Upload `samples/claim_scan.png` to exercise real OCR.

The adapter uses `DocumentIntelligenceClient.begin_analyze_document("prebuilt-layout", body=...)` and the `2024-11-30` API. It then runs the transparent header/label parser over returned text. This is a starter for controlled templates; unconstrained layouts need custom extraction models or another evaluated extraction strategy.

If `AZURE_DOCUMENT_KEY` is blank, the code uses `DefaultAzureCredential` instead. Configure the credential chain (for example an Azure CLI login or deployed managed identity) and grant the appropriate Document Intelligence data-plane role. No role assignment is performed by this repository.

## Train and connect custom models

The runtime expects one document per upload and these classifier class names:

| Class name | Required extraction field names | Optional field |
|---|---|---|
| `claim` | `member_id`, `provider_npi`, `service_date`, `billed_amount` | `patient_name` |
| `enrollment` | `member_id`, `plan_id`, `effective_date` | `patient_name` |
| `correspondence` | `member_id`, `subject` | `patient_name` |

Use string extraction fields in your first implementation. Preserve leading zeros in identifiers. Use ISO `YYYY-MM-DD` dates and positive decimal amounts in the fictional dataset. If you choose typed Azure fields or different formats, extend the adapter's normalization and add tests before claiming support.

1. Collect fictional training documents with variations in layout, font, scan quality, values, and missing fields. A classifier requires at least two classes with at least five training documents per class. Those are service minimums, not a sufficient evaluation dataset. This repository ships only two complete examples per class and one incomplete claim.
2. Reserve separate validation and test documents before training. Keep different copies of the same template from leaking across your evaluation splits where possible.
3. Upload the training set to your configured Azure Storage container.
4. In the Document Intelligence labeling/training interface, train a classifier with the class names above.
5. Label fields and train a class-specific extraction model for each document type. Publish/build models and record their model IDs.
6. Test each model independently on held-out documents.
7. Configure the application:

```dotenv
PROVIDER=azure_custom
AZURE_CLASSIFIER_ID=YOUR_CLASSIFIER_ID
AZURE_EXTRACTION_MODELS={"claim":"YOUR_CLAIM_MODEL_ID","enrollment":"YOUR_ENROLLMENT_MODEL_ID","correspondence":"YOUR_CORRESPONDENCE_MODEL_ID"}
CLASSIFICATION_THRESHOLD=0.85
FIELD_THRESHOLD=0.90
```

The adapter invokes the classifier with `split="none"`, checks the predicted class/confidence, and invokes the corresponding extraction model. Low classification confidence skips extraction and requires review. Missing/low-confidence critical fields and validation failures also require review. Human acceptance can resolve uncertainty only after source verification and successful business validation.

The threshold numbers above are demonstration defaults. Tune them on validation data using field errors and review workload. A confidence score is not a guarantee that an extraction is correct. Evaluate critical-field mistakes in the accepted subset as well as overall field accuracy.

## Evaluate the Azure path

```bash
python -m scripts.evaluate --provider azure_custom --manifest samples/manifest.json --output reports/azure-custom-evaluation.json
```

The shipped manifest is a smoke-test dataset, not an accuracy benchmark. Replace it with a separately labeled held-out set to report credible metrics. Each manifest row contains `case_id`, a relative `file`, `document_type`, and expected `fields`.

If a scan fails, inspect the resource/model configuration and input format locally. The application intentionally returns fixed error messages rather than raw cloud errors, since raw errors can include sensitive request details. Do not switch SDK HTTP body logging on for patient data.

## Next Azure components

Blob Storage for document objects, Service Bus for durable queued jobs, Functions for workers, Key Vault for secrets, Monitor/Application Insights for operational telemetry, and IaC are planned extensions. The supplied application calls Document Intelligence directly and stores local records in SQLite. It does not deploy those additional components.

## Official references

- [Python SDK overview](https://learn.microsoft.com/en-us/python/api/overview/azure/ai-documentintelligence-readme?view=azure-python)
- [Custom classification](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/train/custom-classifier?view=doc-intel-4.0.0)
- [Custom models](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/train/custom-model?view=doc-intel-4.0.0)
- [Accuracy and confidence](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/concept/accuracy-confidence?view=doc-intel-4.0)
