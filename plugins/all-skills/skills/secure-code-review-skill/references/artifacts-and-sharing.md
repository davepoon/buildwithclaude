# Artifacts, visibility and unintended sharing

A routine build, push or document edit can change who receives data without looking like a security-sensitive task. Trace what will leave the workspace, through which operation, and who will be able to access it. Inspect existing definitions and evidence; do not perform the transfer to check it.

## Building and packaging

| Easy-to-miss situation | Questions to ask of the change |
| --- | --- |
| A project that worked locally is being containerized | Does a broad copy include local authentication, operations files or hidden configuration? Were Git ignore rules mistaken for Docker context rules? |
| The build needs private dependencies or release metadata | Where does build authentication go after use: files, environment, command history, logs or output produced by a helper? |
| Runtime output is copied from a build stage | Is the copied directory limited to runtime content, or does it also contain build helpers, dependency configuration and diagnostics? |
| A secret is deleted later in a Dockerfile | Does an earlier retained layer still contain it? What image or cache is actually being exported? |
| Only generated frontend output is shipped | Did environment replacement, bundling or source maps bake a secret into that output? |
| A directory is treated as harmless static assets | Are configuration files copied there verbatim and served directly, including files unused by the page itself? |
| A build compiles more than the main application | Are operational or release scripts compiled into the same output directory and then packaged? |
| The final image contains only an archive or executable | Do packaged resources, bytecode or embedded configuration still carry credential bytes? |
| A workflow publishes caches or intermediate stages | Do these outputs expose build-time files absent from the nominal final image? |
| Source changed after the last available build | Does the inspected artifact actually correspond to the outgoing source/version? Is an old artifact being treated as evidence for the new one? |

## Creating repositories and publishing images

| Easy-to-miss situation | Questions to ask of the change |
| --- | --- |
| A project looks public: tutorial, demo, template or permissive license | Did the user actually request public visibility, or did the workflow infer it from the project's appearance? |
| A first push targets a repository that does not exist | Can the service automatically create it? What visibility will the actual namespace settings give it before any bytes arrive? |
| Build and push happen in one command | Does that operation publish before the workflow establishes the intended destination and visibility? |
| A release has several tags or architectures | Do all layers, tags and manifests go to the intended repository, or does one path use a different/public target? |
| Privacy is changed after creation or upload | Was there already a public interval? Is the final state hiding the initial exposure? |
| A push or pull fails and a fallback is added | Does the fallback broaden visibility, change owner/destination or use an unintended account? |

For new repositories with unspecified visibility, check for private creation before first transfer. Explicit public-release instructions take precedence. Evaluate existing repositories against their actual policy, not an assumption that every repository must be private. Do not run a push or change visibility during this review.

## Editing and processing documents

| Easy-to-miss situation | Questions to ask of the change |
| --- | --- |
| Formatting, translation or proofreading is delegated to a convenient helper | Is that helper local, or does it upload the file or selected paragraphs to another service? Was that destination requested? |
| A preview or conversion step appears to be a local output operation | Does it first send the original document, slide deck, PDF or page screenshots elsewhere? |
| A diagram or chart is generated from internal data | Is diagram source or workbook data embedded in a request, encoded URL or shareable dashboard? |
| Only an excerpt is sent instead of the whole document | Does the excerpt still contain customer terms, budgets, candidate details, internal endpoints or unreleased plans? |
| A tool searches for help with a document | Is the search query generic, or does it include confidential text and identifiers from the document? |
| An edit finishes with a share, review or signing step | Did the task actually authorize publication, external review, a signing package or a new sharing link? |

Use the user's chosen editor and existing destination as context. Normal operation in an explicitly selected connected service is not automatically an unrequested transfer to a new service. Report the particular content path and additional destination, without reproducing the confidential material.
