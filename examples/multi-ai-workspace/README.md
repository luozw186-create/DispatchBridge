# Multi-AI workspace template

A skeleton for running several AI assistants as a small team with defined
roles, instead of one undifferentiated chat. Copy the folder, rename the
roles to match the assistants you actually use, and delete what you do not
need. All example content is fictional.

```
multi-ai-workspace/
  dispatchbridge.json   # agent allowlist (manual adapters by default)
  roles/                # one file per role: responsibilities and boundaries
  inbox/                # task files land here (plus the state directories
                        # created by `dispatchbridge init`)
  journal/TEMPLATE.md   # daily journal template, one per assistant
  quota-ledger.md       # blank ledger for tracking each assistant's usage
```

## How it fits together

1. A human (or the coordinator role) writes task files into `inbox/`,
   each with an assignee role and acceptance criteria.
2. `dispatchbridge run` guards and dispatches them; dangerous actions
   wait in `needs-approval/` for the human.
3. Each assistant writes a short journal entry at day's end: what it did,
   what changed, what is waiting on whom.
4. The quota ledger tracks usage/reset dates per assistant so dispatch
   decisions can account for remaining budget. It is a plain table you
   update by hand — DispatchBridge never reads your accounts.

Roles are jobs, not products: if you swap one assistant for another, the
role file, inbox, and journal stay the same.
