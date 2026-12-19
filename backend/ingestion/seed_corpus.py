"""Verified AU Small Finance Bank seed corpus for offline demo, conflict testing, and eval."""

from typing import Dict, List

SEED_DOCUMENTS: List[Dict[str, str]] = [
    {
        "doc_id": "cc_soc_2026",
        "url": "https://www.au.bank.in/pdf/credit-card/Schedule-of-Charges-CC.pdf",
        "title": "AU Bank Credit Card Schedule of Charges (Updated Nov 2026)",
        "doc_type": "pdf",
        "effective_date": "02 November 2026",
        "markdown": """## Credit Card Fees & Cash Advance Charges
Last updated: 02 November 2026

| Card Variant | Joining & Annual Fee | Annual Fee Waiver Condition | Cash Advance / Withdrawal Fee | Revolving Interest Rate (Monthly) | Forex Markup |
| --- | --- | --- | --- | --- | --- |
| AU Zenith+ | Rs. 4,999 + GST | Waived on Rs. 8 Lakh+ net retail spend in prior anniversary year | Nil (Zero / Waived) | 1.99% per month (23.88% p.a.) | 0.99% |
| AU LIT | Rs. 0 (Lifetime Free base; optional paid feature packs) | Base card has no annual fee | 2.5% of cash amount or Rs. 500 whichever is higher | Up to 3.75% per month (45% p.a.) | 3.5% |
| AU Vetta | Rs. 2,999 + GST | Waived on Rs. 1.5 Lakh spend in prior year | 2.5% of cash amount or Rs. 500 whichever is higher | 3.59% per month | 3.5% |
| AU Altura | Rs. 199 + GST | Waived on Rs. 40,000 spend in prior year | 2.5% of cash amount or Rs. 500 whichever is higher | 3.59% per month | 3.5% |
| AU Traverse NRI | Rs. 4,999 + GST | Waived per NRI tier terms | Nil (Zero / Waived) | 1.99% per month | 0.99% |

Note: Goods & Services Tax (18% GST) applies on all applicable credit card fees and charges. Fuel surcharge waiver of 1% applies on transactions between Rs. 400 and Rs. 5,000 (capped per statement cycle). Utility spends above Rs. 50,000/month may attract a 1% fair-usage fee (w.e.f. 1st July 2026).
""",
    },
    {
        "doc_id": "savings_slabs_2026",
        "url": "https://www.au.bank.in/interest-rates/savings-account-interest-rates",
        "title": "AU Small Finance Bank Savings Account Variants & Interest Slabs",
        "doc_type": "html",
        "effective_date": "01 October 2026",
        "markdown": """## AU Savings Account Interest Rate Slabs (Incremental Daily Balance)
Last updated: 01 October 2026

| Daily Balance Slab | Interest Rate (p.a.) | Payout Frequency |
| --- | --- | --- |
| Less than Rs. 1 Lakh | 2.50% p.a. | Monthly interest payout |
| Rs. 1 Lakh to less than Rs. 3 Lakhs | 2.50% p.a. | Monthly interest payout |
| Rs. 3 Lakhs to less than Rs. 5 Lakhs | 2.75% p.a. | Monthly interest payout |
| Rs. 5 Lakhs to less than Rs. 10 Lakhs | 3.50% p.a. | Monthly interest payout |
| Rs. 10 Lakhs to less than Rs. 25 Crores | 6.50% p.a. | Monthly interest payout |
| Rs. 25 Crores to less than Rs. 100 Crores | 6.75% p.a. | Monthly interest payout |
| Rs. 100 Crores to less than Rs. 750 Crores | 7.00% p.a. | Monthly interest payout |

## Savings Account Variants Comparison
| Account Variant | Minimum Balance (AMB) | Key Debit Card & Best Fit |
| --- | --- | --- |
| AU BSBDA (Basic Savings) | Zero balance (Rs. 0) | RuPay Classic debit card; basic zero-balance financial inclusion account |
| AU Digital Savings Account | Zero / Paperless Video KYC onboarding | RuPay Platinum debit card; 100% digital onboarding via Video Banking |
| AU Value Savings Account | Low monthly average balance | Visa Gold debit card; everyday retail banking |
| AU Platinum Savings Account | Mid-to-high AMB tier | Platinum Debit Card; lifestyle & travel benefits |
| AU Royale Savings Account | Priority AMB tier | Royale Debit Card; dedicated relationship manager and lounge perks |

Note: Interest is calculated on daily closing balance and credited monthly. Actual eligibility and AMB waivers depend on customer profile and city tier.
""",
    },
    {
        "doc_id": "account_opening_kyc_2026",
        "url": "https://www.au.bank.in/personal-banking/savings-account/digital-savings-account",
        "title": "Documents Required & Video KYC Account Opening",
        "doc_type": "html",
        "effective_date": "15 September 2026",
        "markdown": """## Documents Required to Open an AU Bank Savings Account
Last updated: 15 September 2026
To open an AU Digital Savings Account online via Video KYC:
- Valid PAN Card (mandatory original PAN during Video KYC call)
- Aadhaar Number linked with an active mobile number for OTP-based e-KYC
- Blank white paper and black/blue pen for live signature verification on Video Banking
- For offline/branch opening: Officially Valid Document (OVD) such as Passport, Voter ID, Driving Licence, or Aadhaar, plus recent photograph and PAN/Form 60.
- Video Banking hours: 8:00 AM to 8:00 PM daily via AU 0101 App or au.bank.in.
""",
    },
    {
        "doc_id": "support_channels_2026",
        "url": "https://www.au.bank.in/support/contact-us",
        "title": "AU Small Finance Bank Official Customer Support & AU 0101 Channels",
        "doc_type": "html",
        "effective_date": "01 November 2026",
        "markdown": """## Official Support Helplines & Self-Service Channels
Last updated: 01 November 2026

| Service Need | Official Channel | Contact / Availability |
| --- | --- | --- |
| General Banking & Account Support | 24/7 Toll-Free Helpline | 1800 1200 1200, 1800 26 66677, 1800 313 313 |
| Credit Card Blocking, PIN & Billing | Credit Card Toll-Free Helpline | 1800 1200 1500 or creditcard.support@aubank.in |
| Account Balance, Card Block, Transfers | AU 0101 App & NetBanking | 24/7 authenticated digital banking |
| Video KYC & Face-to-Face Service | AU Video Banking | 8:00 AM to 8:00 PM via AU 0101 or au.bank.in |
| Quick Balance / Mini Statement | Missed Call & WhatsApp Banking | Missed call 1800 120 2586; WhatsApp official verified channel |
| General Email Support | Customer Care Email | customercare@aubank.in |

Note: Never share OTPs, PINs, CVVs, or passwords on public web chat. For personal account actions such as card blocking or balance checks, always log in to AU 0101 or call the verified toll-free number.
""",
    },
    # Intentionally seeded legacy /old/ archive PDF to test temporal quarantine & conflict detection!
    {
        "doc_id": "fd_rates_2026",
        "url": "https://www.au.bank.in/interest-rates/fixed-deposit-interest-rates",
        "title": "AU Bank Retail Fixed Deposit Interest Rates (< Rs. 3 Crore)",
        "doc_type": "html",
        "effective_date": "01 September 2026",
        "markdown": """## Retail Fixed Deposit Interest Rates (Less than INR 3 Crore)
Applicable w.e.f. 1st September 2026

| Tenure | Regular Interest Rate (p.a.) | Annualized Yield | Senior Citizen Advantage |
| --- | --- | --- | --- |
| 7 Days to 1 Month 15 Days | 3.50% | - | Up to +0.50% p.a. extra |
| 1 Month 16 Days to 3 Months | 4.75% | - | Up to +0.50% p.a. extra |
| 3 Months 1 Day to 6 Months | 5.25% | 5.35% | Up to +0.50% p.a. extra |
| 6 Months 1 Day to 12 Months | 6.35% | 6.50% | Up to +0.50% p.a. extra |
| 12 Months 1 Day to 15 Months | 7.10% | 7.29% | Up to +0.50% p.a. extra |
| 15 Months 1 Day to 24 Months | 7.00% | 7.19% | Up to +0.50% p.a. extra |
| 24 Months 1 Day to 30 Months | 7.10% | 7.29% | Up to +0.50% p.a. extra |
| 30 Months 1 Day to 36 Months | 7.40% | 7.61% | Senior Citizens up to 7.90% p.a. |
| 36 Months 1 Day to 45 Months | 7.00% | 7.19% | Up to +0.50% p.a. extra |

Note: Senior Citizens can earn up to 0.50% p.a. extra interest (up to 7.90% p.a.) with flexible tenures from 7 days to 10 years and DICGC insurance protection.
""",
    },
    {
        "doc_id": "rd_rates_2026",
        "url": "https://www.au.bank.in/interest-rates/recurring-deposits-interest-rates",
        "title": "AU Bank Recurring Deposit (RD) Interest Rates",
        "doc_type": "html",
        "effective_date": "16 December 2026",
        "markdown": """## Recurring Deposit (RD) Interest Rates
Applicable w.e.f. 16th December 2026

| RD Tenure | Regular ROI (p.a.) | Senior Citizen ROI (p.a.) |
| --- | --- | --- |
| 3 Months | 4.75% | 5.25% |
| 4 Months to 6 Months | 5.25% | 5.75% |
| 7 Months to 12 Months | 6.35% | 6.85% |
| 13 Months to 15 Months | 7.25% | 7.75% |
| Above 15 Months up to 120 Months | Up to 7.40% | Up to 7.90% |

Note: Available for Resident Individuals, NRO, NRE, and Corporate customers with flexible monthly instalments.
""",
    },
    {
        "doc_id": "about_au_bank_2026",
        "url": "https://www.au.bank.in/about-us",
        "title": "About AU Small Finance Bank",
        "doc_type": "html",
        "effective_date": "01 November 2026",
        "markdown": """## About AU Small Finance Bank (AU SFB)
- Founded in 1996 by Mr. Sanjay Agarwal (Founder, MD & CEO) as AU Financiers, AU Small Finance Bank is India's largest Small Finance Bank with headquarters in Jaipur, Rajasthan.
- Offers comprehensive retail, MSME, and digital banking products across 2,500+ touchpoints in 500+ cities, including Savings Accounts, Current Accounts, Fixed & Recurring Deposits, Credit & Debit Cards, Home/Personal/Car/Gold Loans, and AU 0101 digital banking.
""",
    },
    {
        "doc_id": "regular_current_account_2026",
        "url": "https://www.au.bank.in/personal-banking/current-account/regular-current-account",
        "title": "AU Regular Current Account — Packages, Minimum Balance & Cash Limits",
        "doc_type": "html",
        "effective_date": "01 November 2026",
        "markdown": """## AU Regular Current Account Variants & Minimum Balance
| Current Account Package | Target Business Segment | Key Benefits & Access |
| --- | --- | --- |
| AU Regular Current Account (Basic & Value) | Proprietors, MSMEs, Small Businesses | Low monthly average balance (AMB) commitment, free cash deposit limits, and 24x7 digital banking access |
| AU Regular Current Account (Maximum, Premium & Exclusive) | Growing & High-Turnover Businesses | Higher monthly cash deposit limits, doorstep banking, RTGS/NEFT/IMPS, and trade services |

- Minimum balance requirements vary across Basic, Value, Maximum, Premium, and Exclusive packages with flexible monthly average balance (AMB) options and QR/UPI business collections via AU 0101 Business.
""",
    },
    {
        "doc_id": "loans_portfolio_2026",
        "url": "https://www.au.bank.in/personal-banking/home-loan",
        "title": "AU Bank Loans: Home Loan, Personal Loan, Car Loan & Gold Loan",
        "doc_type": "html",
        "effective_date": "01 November 2026",
        "markdown": """## AU Small Finance Bank Retail Loan Offerings & Interest Rates
| Loan Product | Loan Amount / Coverage | Interest Rate & Tenure | Eligibility & Key Highlights |
| --- | --- | --- | --- |
| AU Home Loan | Home Purchase, Construction (up to 100% construction cost), Extension & Plot+Construction | ROI range 7.55% to 22.00% p.a. (linked to MCLR/EBLR) | Multiple property types eligible; salaried and self-employed applicants |
| AU Personal Loan | Instant online Personal Loan up to Rs. 15 Lakhs | Flexible 12 to 60 months EMI tenure | Instant digital approvals via AU 0101 App, minimal documentation, salaried & self-employed |
| AU Car / Vehicle Loan | New & Used Personal Car and Commercial Vehicle financing | Flexible monthly EMIs across 2,500+ touchpoints | Quick doorstep/digital sanction and customized repayment options |
| AU Gold Loan | Instant loan against gold ornaments | Short-term flexible repayment plans | High per-gram value, quick disbursal, 100% ornament security |

Note: Final sanctioned ROI and loan eligibility depend on credit score, income profile, property valuation, and prevailing MCLR schedules.
""",
    },
    {
        "doc_id": "digital_payments_cards_2026",
        "url": "https://www.au.bank.in/support/contact-us/retail/payments/fund-transfers/what-is-the-difference-between-upi-imps-neft-and-rtgs",
        "title": "AU 0101 App, NetBanking, UPI, NEFT/RTGS/IMPS, Debit Cards, Lockers & FASTag",
        "doc_type": "html",
        "effective_date": "01 November 2026",
        "markdown": """## Digital Payments, Transfers, Debit Cards, Lockers & FASTag
| Banking Service | Key Rules, Limits & Charges | Access Channel |
| --- | --- | --- |
| UPI Payments | Real-time NPCI bank-to-bank transfers (standard UPI limit up to Rs. 1,00,000 per day; Rs. 5,000 in first 24 hours for new users) | AU 0101 App & UPI Apps |
| IMPS / NEFT / RTGS Fund Transfers | 24x7 instant IMPS and online NEFT/RTGS available; online savings account NEFT transfers are free on digital channels | AU 0101 App & AU 0101 NetBanking |
| AU Debit Cards (RuPay Classic / Platinum, Visa Gold, Royale) | ATM cash withdrawal & POS/e-commerce limits vary by card variant; PIN generation and domestic/international card controls managed in-app | AU 0101 App -> Debit Card Management |
| AU Safe Deposit Bank Lockers | Small, medium, and large lockers with 24x7 surveillance and extended banking hours till 5:00 PM | AU Bank Locker Branches & AU 0101 |
| AU FASTag | Tag Issuance Fee Rs. 100 (inclusive of taxes) across Car/Jeep/Van and Commercial Vehicle classes | AU 0101 App & au.bank.in |

- NetBanking & AU 0101 Activation: Activate anytime online using your AU Bank Savings/Current Account details, Debit Card PIN, or Credit Card PIN.
- KYC & Re-KYC Update: Complete KYC/Re-KYC digitally via AU 0101 Video Banking (8:00 AM to 8:00 PM) with original PAN and Aadhaar OTP, or at your nearest AU Bank branch.
""",
    },
    {
        "doc_id": "old_current_account_2019",
        "url": "https://www.au.bank.in/content-fragmnets/pdf/service-fees/current-account/old/Current%20Account_Vyapar%20Premium.pdf",
        "title": "Schedule of Charges for VYAPAR PREMIUM CURRENT ACCOUNT (Archive 2019)",
        "doc_type": "pdf",
        "effective_date": "01 November 2019",
        "markdown": """## Vyapar Premium Current Account Legacy Fee Schedule
w.e.f. 01 November 2019

| Fee Item | Legacy 2019 Charge | Status |
| --- | --- | --- |
| Non-maintenance charge | Rs. 1,000 per month (legacy 2019 schedule) | Superseded archive document |
| Cash deposit limit | Legacy 2019 tier limit | Check current 2026 schedule |
""",
    },
    # Sample branch locator URL (separated into SQL branch table)
    {
        "doc_id": "branch_jaipur_01",
        "url": "https://locate.au.bank.in/?lat=26.914808&long=75.796483&page=3",
        "title": "AU Bank Jaipur Tonk Road & Malviya Nagar Branch Locator",
        "doc_type": "branch_locator",
        "effective_date": "01 November 2026",
        "markdown": """## Jaipur Branch & ATM Directory
- AU Small Finance Bank, Malviya Nagar Branch, Jaipur, Rajasthan (Mon-Sat except 2nd/4th Sat, 9:30 AM - 4:30 PM)
- AU Small Finance Bank, Tonk Road Corporate Office & Branch, Jaipur, Rajasthan
- AU Small Finance Bank, Kota Gumanpura Branch, Kota, Rajasthan
""",
    },
]
