# Where each fix goes

Menus move. Before walking an owner through a builder or a listing site, look up its current help
page with your web search and turn it into clicks. Give one step per message and wait for "done".

## Page text and new pages

- **Site in a folder here**: `TOOL apply` (only approved changes, with backups, new pages as drafts
  in `ai-answer-drafts/`, never committed or published).
- **WordPress**: in the page editor, add a Heading block for the question and a Paragraph block for
  the answer, then Update. New pages: Pages, Add New, then save as a draft for them to review.
- **Wix, Squarespace, Shopify, Webflow and other builders**: open the page in the builder's editor,
  add a text section, paste, publish. New pages: add a page from the builder's pages menu.
- Put an answer near the top of the page whose topic it is, as a question heading and a short,
  plain answer in the owner's own facts.

## Business details block (JSON-LD)

- Folder site: `TOOL apply` puts it before `</head>`.
- WordPress: the SEO plugin's settings for local business details, or a header code plugin.
- Builders: the site-wide header code setting (custom code, code injection), where the plan allows.

## robots.txt and crawler access

- Folder site: `TOOL apply` replaces the file, keeping a backup.
- Builders and WordPress: their SEO settings usually manage robots.txt; look up the current page.
- Firewall or CDN: in Cloudflare, the dashboard's AI crawler controls for the domain (look up the
  current name and place). Allow Googlebot, OAI-SearchBot, PerplexityBot and Claude-SearchBot.
  Training crawlers are the owner's choice.

## Google Search Console

- The setting: Settings, then Search generative AI, which should say Include.
- If they have no Search Console yet, adding the site takes a few minutes, and numbers take days.

## Google Business Profile

Signed in with the managing account, search the business name on Google and use Edit profile.
Google reviews edits before they show. The business name must be the real name used on the
storefront and website, with no extra search words. Review link: in the profile's reviews section,
the option to ask for or get more reviews gives a link to copy.

## Listings

Each listing site has its own claim and edit flow. Give the site, what it says now, what it should
say, and the clicks from its current help page. Nothing here can edit a listing.

## Review requests

Text files for the owner to send from their own email or phone, to every recent customer. Never
to only happy customers, never with a reward.
