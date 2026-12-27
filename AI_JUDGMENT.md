# AI Use and Judgment

## Where AI helped
- Used AI assistance to understand the business problem and structure the analysis.
- Helped review Python code for data cleaning, timestamp conversion, duplicate removal, and filtering delivered orders.
- Assisted with calculating day and night contribution margins using GMV, discounts, delivery fees, and rider costs.
- Helped organize the findings into business insights and actionable recommendations.

## How the work was checked
- Re-ran the core cleaning and margin calculations in Google Colab using Python and Pandas.
- Verified the output counts after every cleaning step.
- Checked UTC-to-IST timestamp conversion (+5:30).
- Compared the notebook outputs with the expected results:

  | Metric | Verified Result |
  |---|---:|
  | Initial orders | 340,249 |
  | After duplicate removal | 336,547 |
  | After removing test orders | 335,647 |
  | Delivered orders | 316,981 |
  | Night orders | 16.89% |
  | Day contribution margin | ₹97.17 |
  | Night contribution margin | -₹21.52 |

- Reviewed the calculations and assumptions before using the results in the final analysis.

## Where AI was wrong
- AI-generated code and explanations were treated as suggestions rather than automatically correct answers.
- Assumptions around timestamp formats, timezone handling, and business metrics required verification.
- Generated outputs were checked against the actual dataset to ensure that filtering and calculations were consistent.
- AI assistance alone was not considered sufficient evidence for accepting a result.

## Decisions in the final version
- Retained the data-cleaning and margin calculations after validating their outputs against the dataset.
- Used IST for the analysis to classify orders into the correct delivery time periods.
- Used contribution margin instead of revenue alone to evaluate night delivery profitability.
- Highlighted that night deliveries currently generate a negative contribution margin compared with positive daytime margins.
- Recommended testing a targeted night-time offer against a holdout group, measuring incremental contribution per user rather than relying only on order growth.

**Final Judgment:** AI was used as an assistance tool for coding, validation, and interpretation. The final calculations, assumptions, business conclusions, and recommendations were reviewed and verified before submission.
