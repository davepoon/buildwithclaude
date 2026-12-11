# Server-side template injection

Start when content editing becomes template editing, or when ordinary data is processed as template source. Inspect what the author can express and what the executing environment exposes.

| Easy-to-miss situation | Questions to ask of the change |
| --- | --- |
| A developer-owned email template becomes customer-editable | Is the same privileged engine/context reused despite the change in who controls the source? |
| Report layouts gain loops and expressions | Are full services, entities or methods exposed where the template only needs data? |
| Uploaded documents contain placeholders | Does file-format validation overlook the template language executed inside the document? What can the rendering worker expose? |
| Page themes become tenant-editable | Does the theme engine execute general server code rather than just the limited layout behavior the feature needs? |
| A rendered result is rendered again | Can a value inserted in the first pass become executable template syntax in the second, including stored values? |
| Titles or translations gain a few variables | Is a full interpreter used for a small placeholder feature, expanding author permissions unintentionally? |
| Users can select or include template fragments | Are fragment names interpreted as paths? Can includes/inheritance reach internal or other-tenant templates? |
| A sandboxed template gains convenient helpers | Do the helpers expose network, customer data or privileged service calls beyond the nominal sandbox boundary? |
| A fast preview is added beside an existing exporter | Does preview use a different, more permissive engine or context than the final render? |
| Saved templates run later in a scheduled job | Does persistence make them appear trusted, and does the worker have more authority than the author? |

Distinguish template source from variables passed to a trusted template. Inspect loader permissions, object/callable access and resource limits on the actual execution path. HTML escaping does not establish a server execution boundary. Report the reachable capability or data, not just the presence of a template expression.

References: [OWASP SSTI](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Template_Injection_Prevention_Cheat_Sheet.html), [Jinja sandbox](https://jinja.palletsprojects.com/en/stable/sandbox/).
