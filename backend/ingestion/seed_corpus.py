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
