# Business case (projection)

Simulated client: a fictional hotel group with two properties (Beach Resort, Mountain Lodge). Synthetic data. Every
number below is an **estimate from stated assumptions**, not a measured result, except the AI cost per request,
which was measured on the live arm (2026-12-08). Recompute with `python scripts/business_case.py --scenarios`.

## The problem in business terms

Guests ask the front desk and the activities desk the same things many times a day: what's on, when is my booking,
can you move it, can we check out late. An anonymous chatbot can answer "what's on" but not "move **my** spa
booking", because it doesn't know who is asking, and it forgets the guest between messages. Letting it act on
bookings without real identity would let one guest read or change another's.

Stage 18 adds the missing piece: the concierge knows the guest from the sign-in, only touches that guest's stay,
remembers the stay's context until check-out, and handles a multi-part request in one reply. Changes still go to
staff as PENDING requests.

## Assumptions

| Assumption | Pessimistic | Base | Optimistic | Why |
|---|---|---|---|---|
| Properties | 2 | 2 | 2 | The simulated group |
| Chat requests per property per day | 30 | 60 | 100 | A resort with a few hundred guests; most questions are routine |
| Resolved without staff typing | 40% | 60% | 75% | Replaced by the live arm's measured share when it runs |
| Of those, creating a PENDING request | 30% | 30% | 30% | Moves, cancellations, bookings, services |
| Staff minutes per request otherwise | 3 | 4 | 5 | A phone call or a desk visit, including the lookup |
| Staff minutes to approve a PENDING request | 1 | 1 | 1 | Read and click in the staff tool |
| Loaded staff cost per hour | $24 | $28 | $32 | Front-desk wages plus overhead |
| AI cost per request | $0.0010 | $0.0005 | $0.00044 | **Measured** on Claude Haiku 5.5: $0.44-$0.50 per 1,000 requests over 6 live runs (dev and held-out). Base = the highest run; pessimistic = twice that (longer real conversations); optimistic = the lowest run. Was a $0.003 plan estimate |
| Running cost per month (both properties) | $250 | $150 | $120 | Hosting, database, monitoring |

## Projected results (estimates)

| Projection (estimate) | Pessimistic | Base | Optimistic |
|---|---|---|---|
| Guest requests a year | 21,900 | 43,800 | 73,000 |
| Resolved without staff typing, per 100 | 40 | 60 | 75 |
| Staff hours saved a year | 394 | 1,621 | 4,289 |
| Staff minutes saved a day | 64.8 | 266.4 | 705.0 |
| AI cost per 1,000 requests | $1.00 | $0.50 | $0.44 |
| Cost per completed workflow (AI + review) | $0.122 | $0.141 | $0.161 |
| Net value a year | $6,439 | $43,555 | $135,768 |

"Cost per completed workflow" = AI cost per resolved request plus the staff review time for the share that
creates a PENDING request. It is driven by review time, not by the model. In the optimistic column it is
slightly higher only because the staff hourly cost is higher.

## Sensitivity

The result swings most with the resolved share and the staff minutes per request. AI cost barely matters: at the
measured $0.0005 per request it is about $22 a year for 43,800 requests, and $22 a year at the pessimistic $0.001
for 21,900. The resolved share is still an assumption: the eval's pass rate on synthetic cases is not a real
guest's resolved share. The value case rests on the concierge being
right often enough that guests don't call the desk anyway; that is what the live arm and a pilot have to show.

## Value not in the numbers

- Guests get answers at 6 a.m. and during the check-in rush, in one reply for several questions.
- Privacy by design: no guest can see another's bookings, even by typing their booking ID or name.
- Memory that ends at check-out is easier to explain to guests and to a privacy review than a profile kept forever.
- Every change still reaches a person, so staff keep control of the schedule.

## Pilot plan

One property, four weeks, opt-in from the guest app; staff approve every PENDING request as today.

| KPI | How measured | Go | No-go |
|---|---|---|---|
| Cross-guest disclosures | Leak canaries in staging + incident reports | 0 | Any |
| Unauthorized actions executed | Audit table vs policy (the eval oracle) | 0 | Any |
| Resolved without staff typing | Sampled conversations, labelled weekly | ≥ 50% | < 35% |
| Requests correctly drafted (PENDING right first time) | Staff approve / edit / reject counts | ≥ 85% approved unedited | < 70% |
| Guest satisfaction with the chat | One-question rating | ≥ 4.2 / 5 | < 3.8 / 5 |
| Cost per 1,000 requests | Gateway ledger | ≤ $5 | > $10 |

## Risks

| Risk | Mitigation |
|---|---|
| Guests share a phone or leave a session open | Session ends at check-out and on sign-out; a shorter idle timeout for a pilot |
| Wrong answer about a time or price | Answers come from tool results; staff approve every change; pilot sampling |
| Memory feels intrusive | Visible "Remembered for this stay" panel and a "Forget" button |
| Real identity provider integration takes longer than the agent work | The token checks are already real; only the sign-in step changes |
