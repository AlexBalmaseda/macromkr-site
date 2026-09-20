"""Threshold — decide your red lines before you need them.

A private, local-first early-warning tool for households whose safety depends on
political conditions. It watches the public record for the administrative steps
that historically precede persecution, matches them against a household profile
that never leaves the device, and holds the household to decisions it made while
it was calm.

Three design commitments, each of which is a direct response to how people died
in the 1930s and 1940s:

1. **No user-specific queries.** Searching for "enforcement activity in my county"
   tells the network, the data provider and every log in between exactly who and
   where you are. Threshold downloads bulk national records and does all matching
   locally. See `sources/README` in the docs for the full rationale.

2. **Tripwires, not scores.** A risk percentage invites a family to argue about
   whether it is high enough yet. Normalcy bias wins that argument every time. A
   tripwire is a decision written down in advance: *if this happens, we do that.*

3. **Lead time is the real variable.** Exit options close through paperwork long
   before they close through walls. Threshold computes the gap between how long
   your departure actually takes and how long you assume you have.

Threshold contains no political judgements of its own. It reads public records
you choose to ingest and applies rules you can read and edit.
"""

__version__ = "0.1.0"
FRAMEWORK_VERSION = "escalation-ladder-0.1"
