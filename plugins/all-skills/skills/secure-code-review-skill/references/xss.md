# XSS

Start when previously inert data becomes markup, a link, a document or a browser message. Identify who supplies it, who later views it and which browser context interprets it.

| Easy-to-miss situation | Questions to ask of the change |
| --- | --- |
| Image upload expands from raster formats to SVG | Is the new format treated like the old one although it can carry active content? How is it embedded, and what happens when the original file is opened directly? |
| Download-only files gain inline preview | Does HTML/SVG execute with the application's origin or frame permissions? Does direct access bypass the preview boundary? |
| Plain chat text gains rich formatting | Does the server trust the editor's output? Can direct API submissions or historical messages reach an unsafe HTML renderer? |
| Markdown gains plugins or raw HTML | What happens to plugin output, link protocols and raw tags? Do preview and published pages process them differently? |
| Search results gain highlighting | Are user text and trusted highlight tags mixed into one HTML string? What about the no-results message? |
| A page uses query/hash values for UI state | Are these values assigned as text or interpreted as DOM/attributes? Does client-only routing bypass the assumed server checks? |
| Server data is embedded for hydration | Is it safe for its script/data-container context, or only escaped for ordinary HTML text? Can input terminate that container? |
| Text is turned into clickable links | Are both the label and the target's meaning constrained? Can a click invoke an executable protocol? |
| Imported data is displayed in an admin table | Has “loaded from the database” been confused with trusted content? Can uploaded fields execute in a more privileged viewer's page? |
| A preview starts receiving window messages | Are origin, source and schema checked? Even from an allowed sender, is user-authored content rendered as executable HTML? |

Inspect actual renderer behavior, sanitization order, origin and response configuration. Do not infer execution from a string alone or trust framework branding alone. Report the input-to-browser-execution path supported by the code and available evidence.

Reference: [OWASP XSS](https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html).
