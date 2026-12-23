# Release notes

## 1.0.0

The first numbered release of the [Alex Wiki starter kit](starter-kit/README.md).

- Try a six-month meeting handoff with two different agents. Score the first reply against six dated facts and count the facts you repeated or corrected.
- Use `person` with a full name or unique alias to find linked commitments, decisions and open questions. A shared alias stops the lookup for clarification.
- Follow a question in the index to its answer. Keep exact task IDs mandatory even in partial matches.
- Separate inbox suggestions from working pages and project handoffs. Review them with `health` or `search --scope inbox`.
- Date the daily ranking with `for_date`. Keep owners, deadlines and status on the monthly task page.
- Record decision reasons, alternatives and decision makers. Preview a readable view with `recall --markdown`.
- Reject empty or backwards validity periods. Keep page metadata out of body text and apply the result limit once across decisions and pages.
- Use the short startup prompt for routine work. Group weekly review items by task or decision and bring up to five forward.

### Updating an existing wiki

Keep your own folder. Use the new `tools/` from the kit and compare the template rules with your existing permissions. Preserve your own rules and records. Add `for_date: YYYY-MM-DD` to the metadata of `wiki/now.md` using the date its ranking applies. For meeting briefs, compare your person pages to the [person template](starter-kit/my-wiki/wiki/people/_template.md) and [link the relevant IDs](starter-kit/tools/README.md#prepare-for-a-meeting). A decision ledger remains optional. Run `check` and `health` before relying on the results.
