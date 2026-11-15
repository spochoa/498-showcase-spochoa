NOT-READY

1. §2 and Part 1 `backend/auth.py` require a `Secure` session cookie, while §2 says the backend runs on the student's computer and gives no HTTPS setup. How can the browser send the cookie during local development?

2. Part 1 `backend/db/schema.sql` lists user and session fields but does not specify where the password hash is stored; Part 1 `backend/auth.py` requires password hashing. What user column stores the hash?

3. §2 says the backend places agent configuration and an MCP token before Codex starts, while Part 1 `backend/containers.py` mounts the owner’s `config.toml` read-only. The doc does not specify how each agent’s Codex process gets its MCP endpoint and token. What config is used, and how is it made available without modifying the read-only mount?

4. §2 identifies simultaneous Codex app-server processes sharing one `CODEX_HOME` as a risk, while Part 3 permits chat and scheduled runs to overlap. What implementation result counts as verifying that this is safe, and what should happen if it is not?

5. §4’s chat API response lists turns with `message` and `summary_message`, but does not define how the assistant’s normal reply or full conversation transcript is returned. What response data should the browser use to display the conversation?

6. Part 2 `agent/workspace_helper.py` describes newline-delimited JSON followed by raw bytes, but does not define the request and metadata response fields for list, open, upload, download, and snapshot operations. What wire messages must the backend and helper exchange?

7. Part 1 `backend/mcp.py` and Part 3’s MCP extension require `tools/list` schemas, but the doc gives tool names and argument shapes without defining their JSON schemas. What schemas should the server advertise for each tool?

8. Part 3 `backend/jobs.py` says cancellation disables future runs and the API returns `status: cancelled`; the schema also has a `completed` job status, but the doc does not define cancellation behavior for an already-completed one-time job. What should that request return and leave persisted?
