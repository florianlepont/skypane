# Quick task 261129-lbh: live battery history isolation

Bug: the live frame's `history.db` `device_health` table held other frames'
readings, so the companion showed the same battery on every frame.

Cause (confirmed in code): the live frame's rows came only from the Caddy
access-log tailer, which stored every `/device/v1/display` request whichever
frame sent it; the device server recorded rows only for non-live frames.

Plan:
1. Test first: two frames post different `X-Battery-Mv`; each history holds
   only its own value; an access log with several frames' lines never reaches
   the live history.
2. The device server records the live frame's own row with the same helper.
3. Remove the tailer and its plumbing (`--caddy-log`, `caddy_log`, offset key,
   unit argument, env variable) with the tests of that behaviour.
4. Owner-run dry-run-by-default repair for the rows already mixed in.
