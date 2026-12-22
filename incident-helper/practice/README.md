# Try it and tell us

About 20 minutes. Use **your own computer** and only this practice cluster. Do not use a
company laptop or cluster unless your company allows it.

You need Docker, `kubectl`, [`kind`](https://kind.sigs.k8s.io), and an AI app with the helper
installed ([how](../README.md)). Your own AI plan or API key pays for the questions.

1. Build the practice apps:

   ```bash
   git clone https://github.com/VenkatRamReddyjeggari/agentic-devops-platform
   ```

   ```bash
   bash agentic-devops-platform/incident-helper/practice/practice.sh up
   ```

2. Ask the four questions it prints. In Claude Code, start each with `/incident-helper:why`.
3. [Fill in the test report](https://github.com/VenkatRamReddyjeggari/agentic-devops-platform/issues/new?template=helper-test-report.yml).
   Check your answers against [ANSWERS.md](ANSWERS.md) first, not before.
4. Remove the practice cluster:

   ```bash
   kind delete cluster --name why-test
   ```

The report is public. Do not paste company logs, names or addresses into it.
