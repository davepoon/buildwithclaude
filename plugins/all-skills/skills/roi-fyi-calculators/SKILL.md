---
name: roi-fyi-calculators
category: finance
description: "Run ROI.fyi's 114 free financial calculators through its remote MCP server: loan and mortgage payments, compound interest, savings, retirement, taxes, real estate, insurance and business ROI. Use when the user asks for a number that a calculator should produce rather than an estimate. Each answer comes back as a sentence plus a link to the calculator prefilled with the inputs. Remote server at https://roi.fyi/mcp; no API key."
license: MIT
---

# ROI.fyi Calculators

Source: https://github.com/Electric-Goat-Media/roi-fyi-agents (MIT). Calculators: https://roi.fyi/

ROI.fyi has 114 free financial calculators. Its MCP server runs the same code as the web pages, so an answer from the tool matches what the page shows. Each answer includes a link to the calculator with the user's numbers filled in, where they can see charts, amortization schedules and exports.

## Setup

The server is remote (Streamable HTTP), read-only, and needs no key or sign-up.

```bash
claude mcp add --transport http roi-fyi https://roi.fyi/mcp
```

Or in `.mcp.json`:

```json
{
  "mcpServers": {
    "roi-fyi": { "type": "http", "url": "https://roi.fyi/mcp" }
  }
}
```

Or install the plugin, which adds the server and this skill:

```
/plugin marketplace add Electric-Goat-Media/roi-fyi-agents
/plugin install roi-fyi@roi-fyi
```

## When to Use This Skill

- Loan, car loan, mortgage, refinance or student loan payments and total interest
- Compound interest, savings, APY, CAGR, IRR, break-even and payback periods
- Retirement savings, 401(k), Roth IRA, RMDs, Social Security, annuities and "how long will my money last"
- Taxes: capital gains, self-employment, Roth conversions, retirement withdrawals, IRS payment plans
- Real estate: rent vs. buy, cap rate, rental property, house flips, Airbnb
- Small business ROI: startup costs, marketing and SEO ROI, automation payback, franchises

## What This Skill Does

1. Finds the right calculator with `list_calculators` (keyword or section filter).
2. Reads its inputs with `get_calculator`: names, labels, defaults and choices.
3. Runs it with `calculate`, passing only the inputs the user gave. The rest keep the page's defaults.
4. Returns the answer sentence and the prefilled link.

## How to Use

### Basic Usage

```
What's the monthly payment on a $400,000 house with 20% down at 6.5% for 30 years?
```

```
If I put $500 a month into a Roth IRA for 25 years at 7%, what do I end up with?
```

## Example

**User**: "What's the payment on a $25,000 car loan at 5% for 5 years?"

**Tool call**: `calculate` with `{"calculator": "/loan/car-auto-calculator/", "inputs": {"loanAmount": "25000", "interestRate": "5", "loanYears": "5"}}`

**Output**:
```
An auto loan for $25,000 over 5 years at 5% interest costs $28,306.85 with payments of $471.78 per month.

Auto Loan Calculator on ROI.fyi with these numbers (charts, schedule, exports):
https://roi.fyi/loan/car-auto-calculator/?loanAmount=$25,000&interestRate=5%25&loanYears=5
```

## Tips

- Pass bare numbers. Each input applies its own format, so 25000 becomes $25,000 and 5 becomes 5%.
- Give the user the link along with the number. The page shows the full schedule and charts that the text leaves out.
- Results are hypothetical and are not financial, tax or legal advice.
- Without MCP, the same calculators answer a plain GET: `https://roi.fyi/api/calculate?calculator=/loan/car-auto-calculator/&loanAmount=25000&interestRate=5&loanYears=5`
- Stock and coin backtests and the Monte Carlo retirement simulator run on the website only.
