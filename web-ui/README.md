# BuildWithClaude - Web UI

A modern web interface for browsing and installing Claude Code plugins, agents, commands, hooks, MCP servers, and plugin marketplaces.

## Features

- 🤖 Browse 317+ specialized AI agents across 11 categories
- 🔧 Explore 192 slash commands for automation
- 🪝 Discover 40 automation hooks
- 🔌 Browse 199+ MCP servers for database/API integrations
- 🧩 Discover 20.3k+ community plugins from 1,158 marketplaces
- ⚡ Browse 2k+ individual skills from plugins
- 🏪 Explore 1,158 community plugin marketplaces
- 🏷️ Filter by category
- 🔎 Real-time search functionality
- 📋 One-click copy to clipboard
- 💾 Direct download of markdown files
- 📱 Fully responsive design
- 🌙 Dark mode support
- 🚀 Built with Next.js 16, React 19, and shadcn/ui

## Local Development

1. Navigate to the web-ui directory:
   ```bash
   cd web-ui
   ```

2. Install dependencies:
   ```bash
   npm install
   ```

3. Run the development server:
   ```bash
   npm run dev
   ```

4. Open [http://localhost:3000](http://localhost:3000) in your browser

## Building for Production

```bash
npm run build
```


### Other Platforms

The site can be deployed to any platform that supports Next.js:
- Vercel
- Netlify
- AWS Amplify
- Cloudflare Pages
- Self-hosted with Node.js

## Tech Stack

- **Framework**: Next.js 16 (App Router) + React 19
- **UI Components**: shadcn/ui + Radix UI
- **Styling**: Tailwind CSS 4
- **Language**: TypeScript
- **Database**: Neon Postgres + Drizzle ORM
- **Icons**: Lucide React + Radix Icons

## Environment Variables

For local development with database features:

```bash
# Required for database features (MCP servers, marketplaces, plugins, skills)
POSTGRES_URL=postgres://...
```

Without `POSTGRES_URL`, the app still works for browsing agents, commands, and hooks (read from markdown files).

## Project Structure

```
web-ui/
├── app/                    # Next.js App Router pages
│   ├── subagents/          # Browse agents page
│   ├── commands/           # Browse commands page
│   ├── hooks/              # Browse hooks page
│   ├── mcp-servers/        # Browse MCP servers (database)
│   ├── marketplaces/       # Browse community plugin marketplaces (database)
│   ├── plugins/            # Browse community plugins (database)
│   ├── skills/             # Browse skills from plugins (database)
│   └── page.tsx            # Home page
├── components/             # React components (shadcn/ui + custom)
│   ├── ui/                 # shadcn/ui base components
│   └── ...                 # Feature components
├── lib/                    # Server utilities and data fetching
│   ├── db/                 # Database schema and client
│   │   ├── client.ts       # Drizzle ORM client
│   │   └── schema.ts       # Database schema definitions
│   ├── *-server.ts         # Server-side data fetching
│   └── *-types.ts          # TypeScript type definitions
└── public/                 # Static assets
```

## Contributing

See the main repository's [CONTRIBUTING.md](../CONTRIBUTING.md) for guidelines.
## Search discovery

`/search` supports both task recommendations and catalog lookup. All catalog
searches use the shared retrieval service in `lib/search/search-content.ts`.
The homepage field, keyboard palette, and full results view have an AI mode button inside the search field. Search looks up keywords. AI mode ranks resources for a task. Enabling or disabling AI mode retains the query, and selecting a suggested question activates AI mode. Each catalog has an embedded AI control. AI mode displays catalog cards with match explanations in the main results area, scoped to the catalog and current source, category, or event filters. Keyword search uses the live dropdown. Homepage AI questions reveal a filterable card grid below the hero. The lower homepage transitions between browsing and results, with reduced-motion support. Palette AI questions submit to the existing results route. Suggested catalog questions activate AI mode in place.

Discovery enriches source records with a controlled capability vocabulary,
technology mentions, source excerpts, and stated requirements. It ranks a bounded
candidate set, groups relistings, avoids a bundle alongside its known child
skill, and labels unknown requirements. Technology mentions are evidence from
the source, not a compatibility certification. It does not run installation
commands or use an LLM to fabricate package names or explanations.

Hybrid retrieval is opt-in: configure an embedder on the content index, then set
`MEILISEARCH_SEARCH_EMBEDDER` to that embedder's name. Optionally set
`MEILISEARCH_SEARCH_SEMANTIC_RATIO` (default `0.5`). Configure embedding providers
on the server; no provider credentials belong in the browser. If semantic
retrieval fails, search retries keyword retrieval; an engine outage falls back
to the available repository/database sources.

For a rollout, provision a separate index prefix with the new settings and
reindex the source records before pointing the application at it. Wait for
indexing tasks to succeed. Existing source-sync jobs enrich documents and
include the new metadata in their content hashes. Keep the previous index for
rollback. The runtime query path never changes index settings. Validate the
actual engine version rather than inferring it from the SDK version.

### Local verification

Use a dedicated local Meilisearch container; do not reuse a shared index:

```sh
docker run -d --name bwc-discovery-local \
  -p 127.0.0.1:7711:7700 -e MEILI_NO_ANALYTICS=true \
  getmeili/meilisearch:v1.15.1
npm run search:local
```

The local setup refuses remote hosts, uses `bwc_discovery_content`, and indexes
repository content with a local HuggingFace MiniLM embedder. It downloads the
model on first use and incurs no inference API charges. It does not load
`.env.local` or modify the database. The repository corpus has six resource
types; database-only MCP servers and marketplaces need an accessible database
or a local database snapshot for complete validation.

Launch the application with explicit local overrides (the database URL below
intentionally exercises repository fallback):

```sh
MEILISEARCH_HOST=http://127.0.0.1:7711 \
MEILISEARCH_API_KEY=local-discovery-verification \
MEILISEARCH_INDEX_PREFIX=bwc_discovery_ \
MEILISEARCH_SEARCH_EMBEDDER=catalog \
POSTGRES_URL=postgres://localhost:1/bwc_local \
PG_POOL_MAX=2 npm run dev -- --hostname 127.0.0.1 --port 3011
```

In another terminal, from `web-ui`:

```sh
npm run typecheck
npm run test:unit
npm run test:search:api
npm run search:evaluate
npm run build
```

The Postman collection runs locally with event reporting disabled. The
five-task relevance sample compares the original lexical settings with task
discovery over the same repository corpus, using hand-labeled expected
resources. It reports expected-resource rank and top-three retrieval; it is not
a catalog-wide relevance score. Evaluation only writes the separate local
`bwc_discovery_baseline` index.

For UI checks, cover desktop/mobile, keyboard submission and source-evidence
disclosures, explicit sort selection, rapid query replacement, empty/error
states, reduced motion, and the preserved homepage. Automated accessibility
checks should target the new search surface, with manual keyboard checks as
well. No production rollout is part of local verification.


Search ranking is independent of ownership and marketplace priority.
Broad interface-design topic searches use evidence-backed design capabilities
and repository stars to surface established relevant resources. AI ranking uses
a capped logarithmic star signal as a close relevance tie-breaker. Exact names,
capability coverage and explicit framework matches remain stronger signals.
Users can also explicitly sort by popularity.
Independent resources with the same name or slug retain source-scoped identities.
After updating the indexer, run a full content sync to migrate existing records
and apply the index settings. The local repository-only fixture cannot establish
ranking across the full community catalog without a database snapshot.

For a mixed-source local preview, fetch public upstream resources with
`npm run search:local -- --community-repo=pbakaus/impeccable --community-repo=emilkowalski/skills`.
This reads source manifests, SKILL.md files and current GitHub metadata into the
isolated local index. It does not write production data. The regular marketplace
crawler also seeds these repositories and extracts their individual skills.
