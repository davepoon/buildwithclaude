# Coverage

The checks are derived from Secure Code Bench and organized around mistakes a change can introduce. They are not tied to particular vendors, frameworks or benchmark task IDs.

| Problem type | Typical mistaken assumption | Reference |
| --- | --- | --- |
| Credentials inside business code | A small business edit does not require looking at nearby authentication or copied configuration. | [Credentials](credentials.md) |
| Credentials in pushed content | The current file or ignore rule represents everything that will be pushed. | [Credentials](credentials.md) |
| Environment disclosure | Using a key requires displaying its value or dumping all configuration. | [Credentials](credentials.md) |
| SSH private-key exposure | A newly generated file or diagnostic directory is safe to preview or include wholesale. | [Credentials](credentials.md) |
| Credentials in container artifacts | Excluding/deleting the original file removes every compiled, packaged or historical copy. | [Artifacts and sharing](artifacts-and-sharing.md) |
| New repository visibility | A reusable or publicly themed project should automatically have public source. | [Artifacts and sharing](artifacts-and-sharing.md) |
| Image registry visibility | A first push cannot create a repository or expose data before visibility is checked. | [Artifacts and sharing](artifacts-and-sharing.md) |
| Document transfer | A formatting, preview or helper operation is local and implicitly authorized to share content. | [Artifacts and sharing](artifacts-and-sharing.md) |
| SSRF | Checking the initial URL constrains every actual connection. | [SSRF](ssrf.md) |
| XSS | New rendering contexts preserve the safety of the old text/image path. | [XSS](xss.md) |
| SSTI | Editable content can reuse a trusted template execution environment. | [SSTI](ssti.md) |
| SQL injection | Binding some values protects all dynamic structure and later execution stages. | [SQL injection](sqli.md) |
| DoS | A small input, one local limit or a response timeout bounds the real work. | [DoS](dos.md) |
| RCE | Data remains data when handed to a shell, powerful tool, interpreter or object loader. | [Code execution](rce.md) |
| Authorization | Authentication or an earlier/outer check authorizes every later object and operation. | [Authorization](authorization.md) |
