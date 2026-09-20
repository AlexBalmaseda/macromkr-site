# Where the indicators come from

You asked what could have been monitored in the 1930s, and how to translate it to
now. This is the derivation behind `threshold/indicators.py`. Every rung on the
ladder is here because it appeared in a documented case, early enough that
people who read it correctly got out.

## The thing that actually kills people

It is not that the warning signs are subtle. It is that the violence comes last,
and everything before it is bureaucratic and boring — and therefore easy to
survive intellectually, one step at a time. Each individual measure is absorbable.
The sequence is not.

Victor Klemperer, a Jewish professor in Dresden who kept a diary through the
entire period, recorded this happening to himself in real time: each new decree
was an outrage he adapted to, and the adaptation was what made the next one
possible. He stayed. He survived by accident — the Dresden firebombing destroyed
the records that would have deported him.

## The German sequence

| Date | Step | Rung |
|---|---|---|
| 28 Feb 1933 | **Reichstag Fire Decree** suspends habeas corpus, press and assembly. The "emergency" is never lifted; it remains the legal basis for detention without trial until 1945. | due process |
| 22 Mar 1933 | **Dachau opens** for political prisoners — held without charge. | enforcement capacity |
| 23 Mar 1933 | **Enabling Act**: the cabinet legislates without the Reichstag. Renewed repeatedly. The Weimar constitution is never repealed, just made irrelevant. | guardrail erosion |
| 1 Apr 1933 | National boycott of Jewish businesses. SA posted at doors. | non-state violence |
| 7 Apr 1933 | **Civil Service Law** purges Jews and opponents — and requires the state to *legally define who is Jewish* in order to do it. | **categorization** |
| 14 Jul 1933 | Naturalisations granted after 1918 retroactively revoked. | status revocation |
| 15 Sep 1935 | **Nuremberg Laws**: German Jews reclassified from citizens to "state subjects". | status revocation |
| 26 Apr 1938 | Compulsory registration of Jewish property above 5,000 RM. | categorization |
| 17 Aug 1938 | Compulsory middle names "Israel" and "Sara". | categorization |
| 5 Oct 1938 | **Passports invalidated and reissued stamped "J"** — at Swiss and Swedish request, so *other countries* could identify and refuse them. | **exit restriction** |
| 9–10 Nov 1938 | **Kristallnacht**, staged as spontaneous anger. Police ordered not to intervene. ~30,000 men arrested to camps. The victims are then collectively fined one billion RM. | non-state violence |
| 23 Oct 1941 | **Emigration banned outright.** | exit restriction |

Eight and a half years from the first decree to the closed door. Six years from
the first legal definition to Kristallnacht. This was not fast.

## The door was closing from both sides

This is the part usually left out, and for a family with a second passport it is
the most important part.

- The **Reich Flight Tax** was not a Nazi invention — it was a 1931 capital-control
  measure. It was repurposed: threshold lowered, rate at 25%, applied to people
  fleeing rather than capital fleeing. Leaving became a transaction you could be
  priced out of.
- At the **Évian Conference** (July 1938), 32 countries met to discuss Jewish
  refugees. Almost none raised their quotas. The Dominican Republic was the
  notable exception.
- The **MS St. Louis** sailed in May 1939 with 937 passengers and was turned away
  by Cuba, the United States and Canada. Many of those returned to Europe died.
- The US **Immigration Act of 1924** quotas were never raised. The 1939
  Wagner-Rogers Bill, which would have admitted 20,000 refugee children outside
  the quota, failed in committee.

**A destination is not a plan until you have the right to enter it.** The
`destination_tightening` rule exists because of Évian: the rung that closed the
exit was in *other countries'* policy, and someone watching only their own
government would not have seen it coming.

## The same mechanism, three other times

**Japanese American incarceration (1942).** The FBI's Custodial Detention Index
was compiled from 1939. When Executive Order 9066 was signed on 19 February 1942,
the lists already existed, and 1940 Census data was used to locate communities.
Two-thirds of those incarcerated were US citizens. *Citizenship was not
protection, and the apparatus preceded the decision by years.*

**Rwanda (1994).** Ethnicity was printed on national identity cards — introduced
under Belgian colonial administration, retained after independence, unremarkable
for decades. In April 1994 it was what made selection at roadblocks possible.
*A registry built for one era gets used by the next one.*

**Armenia (1915).** Armenian conscripts were disarmed and moved to labour
battalions first. Community leaders were arrested on 24 April. The Tehcir Law
authorised deportation in May. *Disarmament and decapitation of leadership
preceded the deportations, in that order.*

## The four transferable lessons

1. **The list comes before the violence.** Categorization is the earliest
   reliable rung and has the longest lead time — years. It arrives looking like
   administration, which is why it works.
2. **Exit closes before it obviously needs to.** Through fees, paperwork,
   invalidated documents and foreign refusals — not walls. You can recover from
   almost anything except being unable to leave.
3. **Legal status is not a floor.** It was reopened in 1933, reclassified in
   1935, and simply ignored for US citizens in 1942. Plan as though your status
   is a current condition rather than a permanent fact.
4. **Watch impunity, not incidence.** Organised violence exists in most
   societies. Kristallnacht's signal was not that a mob formed; it was that the
   police were ordered to stand down and the victims were fined.

## Translating to now

The mechanism is administrative and, today, digital. Structurally, the modern
equivalents are:

| 1930s | Modern form |
|---|---|
| A legal definition written for a civil-service purge | Status categories in databases; agency data-sharing agreements; eligibility rules that define a class |
| Property registration | Mandatory reporting and registration requirements attached to a status |
| The "J" stamp | Machine-readable status flags in travel and identity systems; watchlists that block boarding |
| Reich Flight Tax | Exit levies, expatriation taxes, limits on moving assets |
| Évian | Destination-country caps, pauses and processing backlogs |
| Police ordered to stand down | Charges not brought; pardons; prosecutions declined |
| Enabling Act | Emergency powers renewed as routine; court orders treated as optional |
| Custodial Detention Index | Detention capacity contracts; arrest quotas; deputized local and private actors |

This is the mapping encoded in `threshold/data/rules.json`. The rules describe
*kinds of government action*. They name no party, no person and no ideology, and
they would fire the same way regardless of who took the action — which is the
only way a tool like this stays useful when you most need it.

## What this framework cannot see

Be clear-eyed about the limits, because a tool trusted past its evidence is
worse than none.

- **Private decisions.** The Wannsee Conference was a coordination meeting for a
  decision already taken elsewhere. Nothing public announced it.
- **Speed.** Rwanda went from ID cards being unremarkable to 800,000 dead in
  about a hundred days. The lead times in `indicators.py` are typical, not
  guaranteed, and a fast case will outrun this ladder.
- **Reversals.** Plenty of countries show several of these indicators and do not
  escalate. The ladder measures direction, not destiny. Most of the time, most
  places, it does not end in the 1930s.
- **The cost of being wrong the other way.** Leaving unnecessarily is a real
  harm, not a free insurance policy: careers, schooling, elderly parents,
  community, and often the immigration status you already hold. This tool is
  deliberately built around *staged* readiness rather than a stay-or-go verdict,
  because almost everything on the ladder is answered by preparation rather than
  departure. Getting the paperwork done costs you months and some money. It does
  not cost you your life in either direction.

The asymmetry is the whole argument: **being early is recoverable, being late is
not.** That is why the exit rungs are weighted highest and why the exit tripwire
is set to fire at *proposal* stage, not enactment.

## Reading

- Victor Klemperer, *I Will Bear Witness* — the diaries. The single best account
  of how the adaptation happens from the inside.
- Raul Hilberg, *The Destruction of the European Jews* — the administrative
  machinery, in detail.
- Gregory Stanton / Genocide Watch — the stages framework.
- Barbara Harff, "No Lessons Learned from the Holocaust?" (2003) — the
  quantitative risk factors.
- USHMM + Dartmouth **Early Warning Project** — current country risk assessment,
  and a good check on your own reading.
- Hannah Arendt, *The Origins of Totalitarianism* — particularly on
  statelessness as the condition that removes every other protection.
