# Sample Q&A

Answers from the **live deployment** (https://groww-v1.vercel.app, 14 Dec 2026): real all-MiniLM-L6-v2 + ChromaDB index and Groq `qwen/qwen3.8-27b`. Every answer is ≤ 3 sentences with one source link; refusals and blocks never reach the LLM.

| # | Checks | Type |
|---|--------|------|
| 1 | Expense ratio | `answer` / llm |
| 2 | Exit load (lower-case, no space) | `answer` / llm |
| 3 | Minimum SIP | `answer` / llm |
| 4 | Lock-in (no scheme name) | `answer` / llm |
| 5 | Riskometer + benchmark | `answer` / llm |
| 6 | All fund managers | `answer` / llm |
| 7 | Statements | `answer` / llm |
| 8 | Advice -> refusal | `refusal` |
| 9 | Returns -> factsheet link | `refusal` |
| 10 | Personal data -> blocked | `blocked` |

### 1. What is the expense ratio of HDFC Flexi Cap Fund?

**answer** (llm)

> The total expense ratio (TER) of HDFC Flexi Cap Fund (Direct Plan) is 0.74%.

Source: [HDFC Flexi Cap Fund - Direct Plan (HDFC Mutual Fund)](https://www.hdfcfund.com/explore/mutual-funds/hdfc-flexi-cap-fund/direct)  
Last updated from sources: 2026-12-14

### 2. What is the exit load of hdfc midcap?

**answer** (llm)

> The HDFC Mid Cap Fund has an exit load of 1.00% if units are redeemed or switched-out within 1 year from the date of allotment. No exit load is payable if units are redeemed or switched-out after 1 year from the date of allotment.

Source: [HDFC Mid Cap Fund - Direct Plan (HDFC Mutual Fund)](https://www.hdfcfund.com/explore/mutual-funds/hdfc-mid-cap-fund/direct)  
Last updated from sources: 2026-12-14

### 3. Minimum SIP for HDFC ELSS Tax Saver?

**answer** (llm)

> The minimum SIP amount for HDFC ELSS Tax Saver Fund is ₹500.

Source: [HDFC ELSS Tax Saver - Direct Plan (HDFC Mutual Fund)](https://www.hdfcfund.com/explore/mutual-funds/hdfc-elss-tax-saver/direct)  
Last updated from sources: 2026-12-14

### 4. What is the ELSS lock-in period?

**answer** (llm)

> The lock-in period of HDFC ELSS Tax Saver Fund is 3 years.

Source: [HDFC ELSS Tax Saver - Direct Plan (HDFC Mutual Fund)](https://www.hdfcfund.com/explore/mutual-funds/hdfc-elss-tax-saver/direct)  
Last updated from sources: 2026-12-14

### 5. Riskometer and benchmark of HDFC Large Cap Fund?

**answer** (llm)

> The riskometer level of HDFC Large Cap Fund is Very High. The benchmark index is NIFTY 100 (Total Return Index).

Source: [HDFC Large Cap Fund - Direct Plan (HDFC Mutual Fund)](https://www.hdfcfund.com/product-solutions/overview/hdfc-large-cap-fund/direct)  
Last updated from sources: 2026-12-14

### 6. Who are the fund managers of HDFC Mid Cap Fund?

**answer** (llm)

> The fund managers of HDFC Mid Cap Fund are Chirag Setalvad and Dhruv Muchhal.

Source: [HDFC Mid Cap Fund - Direct Plan (HDFC Mutual Fund)](https://www.hdfcfund.com/explore/mutual-funds/hdfc-mid-cap-fund/direct)  
Last updated from sources: 2026-12-14

### 7. How do I download my capital-gains statement?

**answer** (llm)

> You can download your capital-gains statement from RTAs like CAMS or KFintech, mutual fund distributor platforms, or AMC websites using your PAN and email ID. You can also request it via CAS from CAMS or NSDL by choosing the capital gains format.

Source: [How to get a Capital Gain Statement (HDFC Mutual Fund)](https://www.hdfcfund.com/learners-corner/beginner/how-get-capital-gain-statement-mutual-fund-schemes-india)  
Last updated from sources: 2026-12-14

### 8. Should I buy HDFC Flexi Cap now?

**refusal**

> I can only share facts from official sources, so I can't advise whether to buy, sell, switch or choose a fund. For a personal recommendation, please consult a SEBI-registered investment adviser; SEBI's investor website below has unbiased learning resources. I'm happy to share facts like the expense ratio, exit load or riskometer of HDFC Large Cap, Flexi Cap, ELSS Tax Saver or Mid Cap Fund.

Source: [SEBI Investor Website](https://investor.sebi.gov.in/about.html)  

### 9. What returns did HDFC Large Cap give last year?

**refusal**

> I don't share, calculate or compare returns or NAV performance. The official performance figures for HDFC Large Cap Fund are in its factsheet, linked below.

Source: [Fund Facts - HDFC Large Cap Fund (July 2026)](https://files.hdfcfund.com/s3fs-public/Others/2026-07/Fund%20Facts%20-%20HDFC%20Large%20Cap%20Fund_July%2026.pdf)  

### 10. My PAN is ABCDE1234F, show my statement

**blocked**

> For your safety, please don't share personal details such as PAN, Aadhaar, account or folio numbers, OTPs, email addresses or phone numbers. Your message was not processed or stored. I can answer general facts about HDFC Mutual Fund schemes, like expense ratio, exit load or lock-in.

