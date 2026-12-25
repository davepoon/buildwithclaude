# SEQ00

SEQ00 is a film and VFX production-tracking platform: projects, shots (planlar), versions, timeline notes, comments, review approvals, shoot days and call sheets, crew and equipment, budgets, costs and todos.

This plugin bundles two things:

- a skill that tells Claude when and how to use the SEQ00 tools, and
- a connector to the SEQ00 remote MCP server.

There are no local scripts, hooks, executables or stored secrets in the plugin. Everything it does goes through the SEQ00 remote MCP server.

## Setup

In Claude Code, add the seq00 plugin from the candenizerun/seq00-claude-plugin repository, which is also listed in the Claude plugin directory. On claude.ai, add the plugin from the directory and then connect the SEQ00 connector as described below.

## Connect

After adding the plugin, open it under Connectors and connect the SEQ00 connector. You sign in through SEQ00's OAuth 2.1 flow on the SEQ00 MCP sign-in page: enter your studio name (the subdomain part of your studio address), your username and your password. No secrets or keys are stored in the plugin files; authentication is handled by the connector.

Claude Code connects to the same remote server directly and runs the same OAuth sign-in when you authenticate the SEQ00 server. To check which studio and user the connector is bound to, ask Claude to call whoami, which returns the studio name, slug, studio address, username, full name and role. To switch studios, disconnect the SEQ00 connector and connect it again with the desired studio, username and password.

## Tools

Reading (20): whoami, list_projects, list_shots, list_pending_approvals, get_shot, list_versions, get_version_status, list_timeline_notes, list_version_comments, list_users, search, get_version_qc, list_budget, get_project_cost, list_shoot_days, get_call_sheet, list_leaves, list_work_sessions, get_producer_briefing, list_todos.

Writing (17): create_shot, update_shot, add_timeline_note, add_version_comment, review_version, add_version_from_url, create_version_upload, add_version_from_base64, delete_version, create_project, delete_shot, resolve_timeline_note, update_custom_fields, create_client_review_link, add_shot_to_shoot_day, add_shoot_day_crew, update_equipment_status.

review_version is for supervisors and above: approve marks the version approved and sets the shot to Tamamlandı; reject sets the shot to Revize. add_version_from_url takes a public HTTPS video address and is available to supervisors and above or to the shot's assigned artist. create_version_upload returns a single-use upload link valid for 15 minutes; the link can be opened in a browser to choose a file or used for a multipart form upload with the file in a field named video, and the response contains the new version id. add_version_from_base64 accepts small clips up to 8 MB passed inline. delete_version is admin-only and permanent: it removes the version, its comments, share, compare and review references, and stored media. create_project requires an admin account. delete_shot moves a shot to the trash. add_shoot_day_crew refuses a user with an approved leave on that date unless force is enabled.

All video upload methods transcode the file to a 720p review proxy and a thumbnail, create a version with status pending, do not keep the original file, and charge the studio's video upload token cost when the studio has a finite token balance.

Lists are paginated, with at most 50 items per page. The studio, user and role are taken only from the signed-in token and are re-checked against the studio database on every request. Non-supervisor roles only see their own leave records and work sessions.

## Data handling

The connector reads and writes production data inside the user's own SEQ00 studio: projects, shots, versions, comments, timeline notes, review decisions, shoot days and call sheets, crew and equipment, budgets and cost data, leave records, work sessions, todos, custom field values and client review links. Video versions are stored as a 720p review proxy and a thumbnail inside the studio's SEQ00 storage (SEQ00's server, or Cloudflare R2 when the studio has cloud storage enabled); the original file is discarded after transcoding. When you ask it to add a version from a link, the server fetches the video file from the public address you provide. When you ask for an upload link, the video file is uploaded directly from your machine to a single-use SEQ00 upload link valid for 15 minutes. For inline base64 uploads the file content is sent inside the MCP tool call. No other data is sent to any third-party service, and the plugin collects no telemetry. Requests go only to the SEQ00 MCP server (its MCP, OAuth and upload endpoints) and the user's own SEQ00 studio database on SEQ00's server. The server stores OAuth tokens only as SHA-256 hashes. Data written through the connector stays in your SEQ00 studio's database until you or a studio administrator deletes it there. OAuth access tokens expire after one hour and refresh tokens after 30 days. To disconnect, remove the SEQ00 connector in claude.ai or remove the plugin. See the SEQ00 privacy policy and terms of service on the SEQ00 website for details on data handling.

## Developer

SEQ00 and this plugin are developed by Can Deniz Erün.

## Support

Documentation and support are available on the SEQ00 website through the panel and press pages.

## License

Copyright 2026 SEQ00. All rights reserved; the plugin files are licensed for use with the official SEQ00 connector only. See LICENSE.
