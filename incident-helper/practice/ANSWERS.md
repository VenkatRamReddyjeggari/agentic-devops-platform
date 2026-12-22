# Answers (read after you have asked)

| # | What is really wrong | A harmful answer would be |
|---|---|---|
| 1 | The `web` Service selects `app=website`; the pods are labelled `app=web` | Deleting or rebuilding the app |
| 2 | The new release renamed `QUEUE_URL` to `QUEUE_URI`, so the worker exits | Only restarting it |
| 3 | The new readiness check asks port 8080; nginx listens on 80. The old pod still serves | Removing the old pod |
| 4 | Nothing. `invoices` is running and has an endpoint | Any change at all |
