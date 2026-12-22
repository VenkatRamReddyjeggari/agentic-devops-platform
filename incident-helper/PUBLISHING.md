# Publishing to the public MCP directory

These steps need your own accounts, so you run them on your own computer after the change is
merged into `main`. Never paste a token into a chat or commit it.

1. Create a [PyPI](https://pypi.org/account/register/) account, turn on two-step login and
   create an API token.
2. In a fresh clone, build the package (needs [`uv`](https://docs.astral.sh/uv/)):

   ```bash
   cd agentic-devops-platform/incident-helper && uv build
   ```

3. Upload it. It asks for the token:

   ```bash
   uv publish
   ```

4. Install the directory's publishing tool and sign in with GitHub:

   ```bash
   brew install mcp-publisher
   ```

   ```bash
   mcp-publisher login github
   ```

5. Publish the listing, from the `incident-helper` folder:

   ```bash
   mcp-publisher publish
   ```

A published version cannot be replaced. For a change, raise the version in `pyproject.toml`,
`server.json` (twice), `.claude-plugin/plugin.json` and `VERSION`, then repeat.
