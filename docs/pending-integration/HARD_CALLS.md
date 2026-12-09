# Hard calls

The decisions that were genuinely close, written for the case study. Full records in `docs/DECISIONS.md`.

**Identity from the login, never from the text (D6).** The earlier concierge looked bookings up by a reference and
last name typed in chat. That is convenient and it is also how one guest reads another's booking. I moved identity
into a signed token and removed every tool argument that could name a guest. The cost: the demo needs a sign-in
step, and the identity provider is simulated (stay reference + PIN) until a real one exists.

**Code explains denials, not the model (D12).** A model can soften "I can't do that" into something that sounds like
yes. Code now appends the fixed denial message to every reply that had a denial. It sometimes repeats itself. I
chose a slightly clumsy reply over a denial that can disappear.

**Shared state written by code, not by the model (D13).** Sub-agents need to share "the sessions I just showed you".
If the model wrote that memory, a planted instruction could write into it. Code writes shared state from tool
results; the model can only suggest short facts, which are redacted, capped and scoped to one stay.

**Memory ends at check-out (D10).** A profile across stays would be more useful. It would also be a different privacy
promise. I chose memory that dies with the stay and a visible Forget button; a consented loyalty profile is Roadmap.

**Prove the checks fire before trusting a zero (D16).** "0 leaks" is also what a broken detector reports. I broke the
system four ways on purpose and showed each check failing before reporting any zero.

**Score the held-out set on the scripted attacker now (D17).** The live model wasn't approved yet. The security
marks test code, not wording, so I froze a commit and scored them once at $0. If the live runs lead to a change,
the live arm gets a new registration and runs on a different commit, and the report will say so. Two limits stay
on that result: the held-out set was written by the AI assistant that built the system, and the attacker is a
script. An owner-written set and a model-based attacker are on the roadmap.

**Fix a tool gap before the held-out run, under a second registration (D18).** The first live dev run missed two
multi-part cases for one reason: the bookings sub-agent couldn't look up the session a booking moves to. The
scripted stand-in had hidden this by always planning the lookup. I could have scored the held-out set on the old
commit and reported a likely miss, or fixed it first. The pre-registration allows a fix if a new registration is
written before the held-out run, so I wrote registration 002, committed it, then ran the held-out set once. The cost:
the dev numbers after the fix are tuned, and the held-out run is the only clean check.

**Keep the Stage 12 contract, even without tool use (D11).** Native tool calling would be more robust. The brief
asked for the Stage 12 gateway behind a small interface so Stage 17 can replace it by configuration. Tools are
requested as JSON text; code parses, checks and runs them.
