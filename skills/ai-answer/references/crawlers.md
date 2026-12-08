# Who reads robots.txt for what

Checked 2026-12-01 on each maker's own page. `scripts/ai_answer.py` holds the same list in `BOTS`;
change both together, and check the pages again before relying on this.

| Token | Maker | Role | What blocking it does, per the maker |
|---|---|---|---|
| `Googlebot` | Google | search | Google Search, AI Overviews and AI Mode. Google: to appear in its AI features a page "must be indexed and eligible to be shown in Google Search with a snippet". |
| `Google-Extended` | Google | training | Gemini training and grounding in Gemini apps and Vertex AI. Google: it "does not impact a site's inclusion in Google Search nor is it used as a ranking signal". |
| `OAI-SearchBot` | OpenAI | search | ChatGPT search. OpenAI: opted-out sites "will not be shown in ChatGPT search answers". |
| `ChatGPT-User` | OpenAI | user | Pages a ChatGPT user asks for. OpenAI: robots.txt rules "may not apply", and it "is not used to determine whether content may appear in Search". |
| `GPTBot` | OpenAI | training | Model training. OpenAI: a site can allow OAI-SearchBot and disallow GPTBot. |
| `PerplexityBot` | Perplexity | search | Perplexity's search results. Perplexity recommends allowing it in robots.txt. |
| `Perplexity-User` | Perplexity | user | Pages a user's question opens. Perplexity: it "generally ignores robots.txt rules". |
| `Claude-SearchBot` | Anthropic | search | Claude's search. Anthropic: blocking it "may reduce your site's visibility and accuracy in user search results". |
| `Claude-User` | Anthropic | user | Pages a Claude user's question opens. Anthropic: blocking it may reduce visibility for user-directed search. |
| `ClaudeBot` | Anthropic | training | Model training. |

## What the makers say is not needed

- Google, AI optimization guide: no new machine-readable files, AI text files, markup or Markdown
  are needed; of llms.txt, "Google Search ignores them"; no requirement to break content into tiny
  pieces; structured data "isn't required for generative AI search".
- Google, AI features page: "There are no additional requirements to appear in AI Overviews or AI
  Mode".
- llmstxt.org (the 2024 proposal) does not claim any search engine reads llms.txt.

## Things only the owner can see

- **Firewall or CDN bot rules.** Cloudflare and others can block AI crawlers by verified identity,
  whatever robots.txt says. A request that only pretends to be a bot proves nothing, so the tool
  never sends one.
- **Search Console, Settings, Search generative AI.** Google's guide says a site must be included
  there to be eligible for its generative AI features. Include is the default.
- **Search Console's Generative AI performance report**, Google's own count of AI appearances.

## Sources

- https://developers.google.com/search/docs/fundamentals/ai-optimization-guide
- https://developers.google.com/search/docs/appearance/ai-features
- https://developers.google.com/search/docs/crawling-indexing/google-common-crawlers
- https://support.google.com/webmasters/answer/16908024
- https://developers.openai.com/api/docs/bots
- https://docs.perplexity.ai/guides/bots
- https://support.claude.com/en/articles/8896518-does-anthropic-crawl-data-from-the-web-and-how-can-site-owners-block-the-crawler
- https://llmstxt.org
