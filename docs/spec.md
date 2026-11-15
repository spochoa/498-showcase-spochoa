# Cloud Based Personal AI Assistant Platform Spec

This checklist turns the platform requirements in `slides.pdf` into items that can be checked against the design and implementation. The Codex SDK requirement comes from `AGENTS.md`.

## Requirements checklist

- [ ] **Accounts:** A user can register and log in, and can see only their own agents.
- [ ] **Onboarding:** A user can name an agent and choose either GPT-6.1 Sol or GPT-6 Luna.
- [ ] **Chat and control:** A user can chat with an agent, see its live activity, and stop it while it is working.
- [ ] **Workspace:** A user can browse, open, upload, and download files in their agent's workspace.
- [ ] **Scheduled jobs:** Both users and agents can create jobs. Users can see and cancel the agent's jobs.
- [ ] **Container isolation:** Each agent runs in its own container.
- [ ] **Continued work:** An agent keeps working if the user closes the browser.
- [ ] **Restart persistence:** An agent comes back the same after a restart.
- [ ] **User isolation:** A user cannot access another user's agents, including through routes or file paths.
- [ ] **Codex harness:** The platform uses Codex app server through the Python SDK.

## Review tracking

For each item, the design review should point to the design decision or component that satisfies it. The implementation review should point to the code path and, where available, runtime evidence. Leave an item unchecked until the corresponding artifact has been reviewed.

