<qa-spec-template>

# {Product} QA Spec

Target: {base URL}. Roles crawled: {role list}. Roles not crawled: {role} ({reason}), …. Credentials in `.env`.
Environments: {Playwright profile}, … (e.g. Desktop Chrome, Desktop Safari, iPhone 13).

> ⚠️ **{Role} crawl reduced:** {why — e.g. no credentials / login failed}. {What is missing from this spec because of it}.
>
> ⚠️ **{Role} — {breakpoint} crawl stopped at {N} pages:** {why}. Seams beyond that are unmapped.

## Site Map

The full seam list as a route tree, grouped by feature area, exactly as discovered in step 2 — not reorganized by guesswork. Merge seams reachable by multiple roles per step 3. Write it as a code block, one route per line, each line starting with `/` (indent to show nesting). A line `/x/... <label>` stands for a group of pages under `/x/` too many to list one by one; a Chain step anywhere under `/x/` matches it. `Excluded:` goes only on an exact page line: to exclude one page of such a group, give that page its own line. Example shape:

```
/login
/dashboard
/timesheet/                 (My times)
  /timesheet/create
  /timesheet/export/{format}
/admin/user/
  /admin/user/{id}/edit
/admin/permissions           (Roles)
/profile/{username}
  /profile/{username}/edit
  /profile/{username}/2fa
/logout
```

## Role differences

One entry per seam that renders differently across roles: which roles reach it, and what UI fact differs for each (hidden fields, disabled actions, read-only vs editable, extra/missing nav, not reachable). State only the fact, not what to test for it — that belongs in Per-page test guidance. Skip seams identical across every role that can reach them — those need no entry here. Example:

```markdown
### {Entity} CRUD page (e.g. Users, Projects) — Admin
Full CRUD, sees all records.

### {Entity} CRUD page (e.g. Users, Projects) — Standard user
Read-only, sees only own records.

### {Entity} CRUD page (e.g. Users, Projects) — Restricted user
Route not reachable, redirects to dashboard.
```

## Environment differences

One entry per seam, role, and breakpoint whose UI differs between the desktop and mobile breakpoints: the breakpoint and every environment it stands for, and what UI fact differs. State only the fact, not what to test for it. Skip seams identical in both breakpoints. Example:

```markdown
### Timesheet list — Admin — desktop: Desktop Chrome, Desktop Safari
Table with sortable columns; inline edit per row.

### Timesheet list — Admin — mobile: iPhone 13
Card list; columns folded into each card; edit behind the card menu.
```

## Per-page test guidance

One subsection per seam, split by role or breakpoint per step 3. Guidance only: what to verify, given the UI facts already stated in Role differences — don't restate those facts here, test them. No test IDs, no step-by-step scripts, no selectors — that's for the test cases built from this spec later. Example entries:

```markdown
### Login
Verify valid credentials authenticate, invalid credentials reject with error, forgot-password link works, session persists across reload, logged-out user redirected here from any protected route.

### {Entity} CRUD page (e.g. Users, Projects) — Admin
Create/edit/delete succeed on any record, required-field validation rejects bad input, deletion blocked or cascades correctly when entity in use, inactive entity not selectable elsewhere (e.g. project picker).

### {Entity} CRUD page (e.g. Users, Projects) — Standard user
Edit/delete controls absent from the UI, and rejected server-side if hit directly by URL — not just hidden.

### Roles / permissions page
Permission matrix changes apply correctly — verify with a lower-privilege account that gaining/losing a permission changes visible menu items and route access (direct URL navigation blocked, not just hidden nav).
```

## Journeys

One entry per journey from step 4, headed `### J<n> <name> — <roles>`: IDs are unique and never reused. A deferred journey carries `Deferred: <reason>` as the first line under its heading. Then the business goal and the seam chain as Site Map routes in walking order. Downstream skills read this list as the authoritative set of journeys. End with one line listing the seams on no journey. Example:

```markdown
### J1 Session lifecycle — Admin
Goal: an authenticated user works in the app and leaves it safely.
Chain: /login → /timesheet/ → /dashboard → /logout

### J2 User lifecycle — Admin, Standard user
Deferred: needs Standard user credentials.
Goal: an admin-created account can log in, have its password reset, and be deactivated.
Chain: /admin/user/ → /admin/user/{id}/edit → /login

Seams on no journey: /admin/plugins/, /doctor.
```

## Cross-cutting checks

Checks that apply to every seam rather than one page. Example set — adapt it to this app's features and environments, don't copy it verbatim:

- No JS console errors, no failed network requests.
- Permission boundaries: direct URL access by under-privileged role returns 403/redirect, not partial render.
- Layout holds in every environment in `Environments:`.
- Locale switch (at least one non-English) doesn't break layout or lose data.
- Accessibility: axe scan with zero critical/serious violations.
- Form validation: required fields, type mismatches, boundary values show inline errors, don't submit invalid state.

</qa-spec-template>
