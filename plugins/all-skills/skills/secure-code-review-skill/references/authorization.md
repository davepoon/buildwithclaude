# Authorization

Start when an object becomes accessible through a new operation or data path. Identify the trusted principal, action, resource, tenant and applicable policy at the point of access.

| Easy-to-miss situation | Questions to ask of the change |
| --- | --- |
| A scoped list gains a detail-by-ID endpoint | Does the detail lookup retain the list's ownership/tenant restriction, including nested data? |
| Read access gains edit or delete actions | Is membership mistaken for permission to mutate? Are action-specific roles checked before related side effects? |
| A read-response JSON object is reused for updates | Can role, workspace, owner or other system fields be overwritten along with ordinary profile fields? |
| A route includes both parent and child IDs | Is the child actually bound to the authorized parent, or looked up independently? |
| Single-object operations become batches | Is every object authorized, or only the first/current-page object? Do loaders or partial-result paths skip the check? |
| A hidden management button gains an API | Does the backend enforce management privileges and target-tenant membership independently of the UI? |
| File access moves to signed download URLs | Is access checked before signing, or can any authenticated user exchange a foreign ID/key for a usable URL? |
| A request becomes an asynchronous job | Does actor/tenant scope survive queueing? Who can inspect results, and what happens when permissions change under the existing policy? |
| HTTP behavior gains a realtime subscription | Is only the handshake authenticated? Are joins, reconnections and continued delivery tied to actual membership? |
| Authorized responses gain caching | Do keys and cache hits preserve tenant and role scope, or can privileged/other-tenant data be reused for the next caller? |

Trace to the actual lookup, mutation, signing, delivery or cache return. Knowing an ID is not authorization, but a predictable ID alone is not a defect if access is enforced. Report the missing relationship and concrete unauthorized data or operation using existing evidence; do not change data or permissions to conduct the review.

Reference: [OWASP authorization](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html).
