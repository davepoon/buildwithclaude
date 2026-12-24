# GetAScraper China Jobs and Company Data

China jobs and company records through Apify Actors by getascraper, called over the hosted Apify MCP server: a combined feed over nine Chinese job boards, Zhaopin, 51job and Liepin salary data, and Tianyancha company lookups.

## Tools

Each Actor is one tool, named after the Actor:

- `china-jobs-feed`: one job format across nine Chinese job boards, with monthly CNY salary
- `zhaopin-jobs-scraper`: Zhaopin 智联招聘 jobs and salary data
- `51job-scraper`: 51job 前程无忧 jobs with CNY and USD pay and salary percentiles
- `liepin-scraper`: Liepin 猎聘 white-collar and headhunter postings with salary data
- `tianyancha-company-scraper`: Tianyancha 天眼查 company record with owners, shareholders, legal representative, capital and status

Apify's own helper tools for run status and dataset results come with the hosted server.

## Source and install

- MCP endpoint: `https://mcp.apify.com?tools=getascraper/china-jobs-feed,getascraper/zhaopin-jobs-scraper,getascraper/51job-scraper,getascraper/liepin-scraper,getascraper/tianyancha-company-scraper`
- Publisher: https://apify.com/getascraper
- Store pages: https://apify.com/getascraper/china-jobs-feed, https://apify.com/getascraper/zhaopin-jobs-scraper, https://apify.com/getascraper/51job-scraper, https://apify.com/getascraper/liepin-scraper, https://apify.com/getascraper/tianyancha-company-scraper

Sign in with your Apify account through OAuth when Claude Code asks. Actor runs are billed to your own Apify account.

Disclosure: the Actors and this plugin are published by the same person.
