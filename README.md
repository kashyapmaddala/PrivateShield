# PrivateShield

**Independent verification, ongoing monitoring, and (eventually) insurance for private-market investments.**

Think Carfax plus title insurance, but for SPVs and private company shares.

> **Status: early prototype.** Only the synthetic data generator exists today. Everything else in this document is the plan, not shipped functionality. See [Project status](#project-status).

---

## The problem

Private markets are far less transparent than public markets. Say an investor puts $100,000 into an SPV that claims to hold shares in a private company. Today they usually rely on information supplied by the people selling the investment. They have no independent way to know:

- Does the SPV actually own the shares it claims to own?
- Did the seller legally hold those shares?
- Was the transfer authorized, and were transfer restrictions (such as a right of first refusal) satisfied?
- Are the fees accurately disclosed?
- Is the money going to the account of the actual administrator or escrow, and not somewhere else?

Wealth managers, advisers, broker-dealers, and family offices that invest millions on behalf of clients each reconstruct this diligence from scratch, deal by deal.

## The solution

PrivateShield independently verifies a private investment by gathering evidence from the parties that can actually confirm it: the private company's ownership records, fund administrators, law firms, and settlement providers. AI handles document extraction and cross-checking at low cost, and experienced professionals review the results.

The output is an evidence-backed verification report with one of three outcomes, never an investment recommendation:

| Outcome | Meaning |
|---|---|
| **Verified** | Ownership and transaction facts were independently confirmed |
| **Discrepancies found** | Specific inconsistencies were detected, with supporting evidence |
| **Unable to verify** | Required confirmations could not be obtained |

PrivateShield does not say whether an investment is "good" or whether the company will succeed. It addresses ownership and transaction integrity, not market risk.

## How it works (planned)

```
          ┌────────────────────────────────────────────────────────┐
          │                      Intake                            │
          │  SPV docs · transfer agreements · fee terms · wire info│
          └──────────────────────────┬─────────────────────────────┘
                                     ▼
          ┌────────────────────────────────────────────────────────┐
          │  Extraction  (OCR/PDF parsing + LLM with schemas)      │
          └──────────────────────────┬─────────────────────────────┘
                                     ▼
 ┌─────────────────────┐   ┌──────────────────────────┐   ┌─────────────────────┐
 │ Company confirmation│──▶│     Verification engine  │◀──│ Administrator / law │
 │ tool (confirm or    │   │  rules · cross-document  │   │ firm / settlement   │
 │ deny, no full cap   │   │  checks · evidence log   │   │ provider records    │
 │ table disclosed)    │   └────────────┬─────────────┘   └─────────────────────┘
 └─────────────────────┘                ▼
          ┌────────────────────────────────────────────────────────┐
          │  Human review  →  Report + audit trail + monitoring    │
          └────────────────────────────────────────────────────────┘
```

### Core design decisions

- **Rules first, ML later.** Most ownership defects are deterministic (the seller isn't on the register, the numbers don't reconcile, the ROFR wasn't waived). Rule-based checks are accurate, explainable, and what compliance teams and insurers will trust. ML anomaly detection is a later supplement, added only once real verification outcomes exist.
- **Evidence over scores.** Every finding links to the source documents. The audit log is append-only and hash-based.
- **Company-side confirmation.** Private companies will not hand over their cap tables. A free tool lets them confirm or deny a narrow question ("Does SPV X hold N shares of class Y?") without exposing the full register. It also helps them spot unauthorized offerings using their name.
- **Humans in the loop.** AI reduces cost; professionals own the conclusion.
- **Start narrow.** Focus on a small set of frequently traded private companies, so each repeat verification gets faster and cheaper as ownership structures, transfer restrictions, and approval processes become familiar.

## Verification checklist (draft)

The core of the product is a concrete checklist. The current draft, to be reviewed by a securities attorney or fund administrator:

1. Seller appears as holder of record on the company register
2. Seller holds at least the number of shares being transferred (no double-selling)
3. Share count and class match across SPV agreement, transfer agreement, and company records
4. Aggregate price equals shares times price per share
5. Right of first refusal waived or expired before closing
6. Transfer approved by an authorized signatory
7. Cap table totals reconcile with the sum of holders
8. Disclosed fees are consistent across term sheet, agreement, and administrator schedule
9. Wire destination matches the administrator's confirmed account
10. Chain of title from original issuance through to the SPV is documented

## Business model

**Customers:** wealth management firms, investment advisers, broker-dealers, and family offices that regularly invest in private companies for clients.

**Revenue, in phases:**

1. **Subscription and per-verification fees** for verification, red-flag identification, and compliance evidence retention.
2. **Monitoring** of previously verified holdings.
3. **Insurance partnerships**: partnering with established specialty insurers who provide the financial backing, with PrivateShield supplying verification technology, underwriting data, and distribution, earning commissions through licensed partnerships. Coverage targets *specific ownership defects* (for example, an SPV losing its shares to a hidden legal defect), not investment performance.
4. **Resale support**: continuously verified ownership history may reduce cost and delay for future buyers. It does not guarantee a buyer exists.

**Long-term moat:** relationships with private companies, financial institutions, and insurers, plus accumulated ownership and transaction data.

## Key hypotheses to validate

The business only works if all three hold. The MVP is designed to test them:

1. **Willingness to pay:** financial institutions will pay for independent verification.
2. **Access to ownership data:** we can reliably obtain ownership confirmations from companies and administrators.
3. **Insurer appetite:** specialty insurers are willing to underwrite policies backed by our verification.

The technical work matters less than these three. Prioritize conversations with wealth managers and specialty (title, tax, or representations and warranties) insurers early.

## Tech stack (all free or open source)

| Layer | Choice |
|---|---|
| Backend | Python, FastAPI |
| Database | PostgreSQL (`pgvector` for document search) |
| Frontend | React/Next.js with Tailwind, or Streamlit for prototypes |
| Task queue | FastAPI background tasks, later Celery with Redis |
| Auth | Keycloak or Authentik (self-hosted) |
| Document storage | MinIO (S3-compatible) |
| OCR and parsing | Tesseract, pdfplumber, PyMuPDF, Docling |
| LLM | Ollama with open models (Llama, Qwen, Mistral), keeping confidential documents off third-party APIs |
| Verification logic | Plain Python rules engine |
| Synthetic data | Faker, ReportLab (current), SDV and Mimesis (planned) |
| Later ML | scikit-learn, XGBoost, PyOD, MLflow |
| Dev and deploy | Docker Compose, pytest, GitHub Actions |

## Project status

| Component | Status |
|---|---|
| Synthetic document generator with labeled defects | **Built**: see [`privateshield_synth/`](privateshield_synth/README.md) |
| Verification checklist | Draft, needs legal review |
| Extraction pipeline (PDF to structured fields) | Not started |
| Rules engine and report generation | Not started |
| Evidence log / audit trail | Not started |
| Company confirmation tool | Not started |
| Insurer and customer validation | Not started |

## Roadmap

1. **Finalize the checklist** with a securities attorney or former fund administrator.
2. **Synthetic data**: add scanned-style documents, multiple templates, amendments, and subtler defects.
3. **Extraction pipeline**, scored against ground-truth labels.
4. **Rules engine** that runs the checklist and outputs an evidence-linked report.
5. **Company confirmation tool** (confirm/deny without exposing the full cap table).
6. **Evaluate detection** against injected defects; only then consider ML anomaly scoring.
7. **Customer discovery**: demo to ~10 wealth managers and 2 to 3 specialty insurers.
8. **Pilot with real documents**, with security controls in place (see below).

## Repository layout

```
.
├── README.md                  # this file
└── privateshield_synth/       # synthetic document generator (built)
    ├── generate.py
    ├── requirements.txt
    └── README.md
```

Planned additions: `extraction/`, `verification/` (rules engine), `api/`, `web/`, and `docs/` for the checklist and architecture notes.

## Synthetic data: what it is and isn't

Because real documents are confidential, development uses fictional generated documents with injected, labeled defects. This is useful for testing extraction and rules. It cannot tell you real-world fraud rates: a model trained on synthetic defects learns only the patterns we chose to inject. See the generator's README for details.

## Security and compliance considerations

Real client documents will require proper controls from the start of any pilot: encryption at rest and in transit, role-based access, access logging, data retention policies, and an eventual SOC 2-style program. Design with these in mind even in the prototype.

## Legal and regulatory notes

- PrivateShield is intended as a **verification and evidence tool**, not investment advice. Output language should stay factual ("verified", "discrepancies found", "unable to verify") and avoid recommending whether to invest.
- Insurance involvement requires licensed partners. The plan is to work with established insurers and licensed producers rather than become an insurer.
- Obtaining company records raises confidentiality, contractual, and securities-law questions. Engage a securities attorney early.
- This repository is a prototype and nothing in it constitutes legal, financial, or insurance advice.

## Contributing

The project is at an early stage and the architecture is still moving. If you have domain expertise in securities law, fund administration, cap table management, or specialty insurance underwriting, feedback on the verification checklist is especially valuable.

## License

To be determined.
