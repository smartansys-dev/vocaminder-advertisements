VocaMinder Phase 2 — 4E2 Nationwide Public Repository Validation
================================================================
Repository: smartansys-dev/vocaminder-advertisements (public).
Base: uploaded main(5) snapshot.
Prerequisite: Admin 4E1 prepared/applied.

Apply ONLY to the public advertisements repository:
1. Create a feature branch from public main, e.g.
   feature/nationwide-public-validation.
2. Extract scripts/ from this patch into the repository root, replacing
   included files only. README_4E2.txt and public-tests.txt are documentation.
3. Run: python -B -m unittest discover -s scripts -v
4. Open a maintenance-only PR to public main; review and merge using the
   existing authorized review process. Do NOT include advertisement data,
   changes to config/category feeds, or QA files in this maintenance PR.
5. Leave public development/ads-testing managed by the existing Admin
   publisher; do not merge or manually edit the public QA branch. The next
   successful QA publication regenerates it from updated public main.

Scope and compatibility:
- scripts/reference/districts.json retains the existing Tamil Nadu district
  array and adds a nationwide country/districtsByState snapshot. Its exact
  36 state/UT and 790 district IDs match 4E1 Admin's india-scopes.json.
- This existing reference path is already allowlisted by the old trusted
  base PR router; no bootstrap exception, new workflow or new permission.
- validate_public.py validates all canonical state/district scopes, plus
  General and Online. Unknown state/district pairs fail. Existing indexes,
  category files, combined feed, unique advertisement IDs, campaign dates,
  verification, private-data filtering, active-removal and scope-move
  safeguards remain enforced across all scopes.
- route_public_pr.py recognizes the same canonical scope paths and retains
  maintenance/publication separation. Neither proposed catalog nor
  proposed validator code is executed by the existing trusted-base gate.
- Existing advertisement content language contract (en and ta), JSON
  envelopes and compatibility feeds are unchanged. No Android code change.
- No production or QA advertisement records modified. No GitHub writes.

Local verification:
- 51 tests passed (37 existing + 14 new).
- Existing trusted-base router accepted the maintenance-only patch.
- Existing Admin QA generator with the new public main snapshot passed:
  18 fixtures validated and QA-marked.
- A temporary 19th fictional Mysuru fixture was constructed only in a
  temporary local copy, with valid scoped synthetic staff/master entries.
  Admin validated and generated the feeds; public gate validated all 19.
  The new district index referenced categories/restaurants.json and the
  combined feed had the one record. The QA-prefixed output was rejected
  by the production gate. Actual development fixture data not changed.
- Same state/district IDs as earlier Admin catalog; catalog maintenance must
  update both repositories via reviewed maintenance PRs when the source
  vocaminder-locations catalog changes.
- Live GitHub Actions and device testing remain pending.

Next: 4E3 permanent new fixture in the PRIVATE Admin development/ads-testing
branch only, after 4E1 and 4E2 are merged. Update expected QA inventory from
18 to 19 and run existing publication workflow. Verify public QA output in
india/karnataka/mysuru/{advertisements.json,index.json,categories/restaurants.json}.
Never upload this generated feed manually.
