# Security

**Report a vulnerability** privately: use GitHub's "Report a vulnerability" on this repository, or email businessdevelopmentofficer@tryonedigitallabsind.com. Please do not open a public issue.

## Protections
- scrypt password hashes, HttpOnly SameSite=Strict session cookie, CSRF header, rate limits, host-name check, Content Security Policy
- Each user sees only their own data; memory is separated per agent
- Tools are granted per agent; agents cannot change their own permissions
- No shell or code execution tool
- External requests and destructive file actions need approval from a signed-in person
- SSRF and path-traversal protection; secrets are redacted from logs

## Limitations
- Data at rest is not encrypted
- Plugins run with full application rights
- Rate limits are kept in memory and reset on restart
- A language model can be misled by text inside documents or web pages. Tool grants and approvals limit the effect but do not remove the risk
- No independent audit
