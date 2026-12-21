# CyberShield AI 11.2 release checklist

The hosted site is a public research demo. Use synthetic or appropriately redacted inputs only. The investigator login protects the review screen. It does not restrict the public scanner, email input, media processing, Lab, ordinary reports or downloads. Do not process real complaints on this deployment.

## Before every release

1. Use a clean Python 3.12 environment. Install system packages from packages.txt and Python dependencies from requirements.txt. Run pip check. Record resolved versions in private build records. Check direct and transitive dependencies against current advisories.
2. Review changes to model.joblib and other model assets before deployment. Only load assets built or approved by a trusted maintainer. Do not replace them with user uploads.
3. Run the checks below from the project root in an isolated environment with no production secrets. The network test processes 100,000 synthetic rows. It checks case counts and pagination, not model accuracy.
4. Test two independent sessions with different fictional inputs. Verify that case edits and exports stay in their own session. Test the clear actions separately. Check the login and logout flows in staging with dedicated accounts, including a denied user and an expired identity.
5. Deploy the reviewed revision. Check the overview, fictional scan, locked investigator view, and demo Lab. Confirm the host applied the server configuration. Revert the release commit and redeploy if checks fail.

```bash
set -eu
python -m pip check
for check in test_guard test_mailbox test_india test_voice test_triage test_lab test_bulk test_advanced test_campaigns test_location_clues allpages test_network3d
do
  python "$check.py"
done
```

## Data handling

- Inputs reach the server. The app uses temporary per-session case data and derived search features. A masked identifier, reported city or amount may still be identifying. Treat exports as sensitive.
- Clear session history removes scan summaries and their associated result. Clear session data also closes Lab databases and resets upload controls. Neither signs out of a provider or deletes downloaded files.
- After 30 minutes without activity, the next app rerun clears the session data. This is not a timer that erases an open browser screen, signs a user out, or guarantees erasure from host logs or backups.
- The importer allows one batch per process. OCR and transcription each have two slots per process. These limits do not cover multiple servers, uploads already received, or concurrent sessions retaining completed batches.
- If an incident is suspected, restrict access at the host, suspend the affected integration, rotate exposed credentials, and involve the designated operator. Record build ID, time, and error category without pasting complaints, files, tokens or identifiers into tickets.

## Before handling real data

Require a private deployment with access control on every route and file download, enforced session expiration, an approved retention and deletion policy, encrypted storage and transport, audited access and role separation. Establish monitoring, backups where required, restore drills, request quotas and concurrent-user performance targets. Require independent security and privacy review and evaluate false alarms and missed fraud by language and input channel on authorised recent data. Keep decisions under human review.
