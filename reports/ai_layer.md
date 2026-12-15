# AI layer: Fed statement replay (Claude Sonnet 5.5)

Model: **Claude Sonnet 5.5 (pplx_asi_sonnet), reasoning effort low, one fresh sandboxed subagent per call**.

This is a replay, not a clean test. The model may remember what happened after these dates, and even with the dates hidden, a statement's wording can give away when it was written.

FINGERPRINT P7: statements=38, model=Claude Sonnet 5.5, calls dated=38, calls hidden=38, agreed=86.8%, core return/dd=0.623, dated return/dd=0.675, hidden return/dd=0.669, answer=turn on

## The answer

Rule, set before scoring: turn the layer on only if the core with the hidden calls beats the core alone on return per drawdown over the whole replay (2022-01-03 to 2026-10-23).

- Core alone: **0.623**. Hidden calls: **0.669**. Dated calls: **0.675**.
- Answer: **turn on**. The hidden calls beat the core alone by +0.046.
- Memory check: the dated calls did +0.006 better than the hidden calls, so the dates did not make them do much better.
- config/system.yaml is unchanged (ai_layer: false) until Brennan says yes.

Where the gain came from: 5 of the dated pass's 5 non-hold calls and 4 of the hidden pass's 6 came in 2022, while the Fed was raising rates and the core was already in GLD. Stepping into cash for 10 days cut the deepest drawdown from -28.41% to -24.80%, but the hidden calls' return per year was lower than the core's in every window. On the locked test alone the hidden calls did worse than the core (2.038 vs 2.200); the dated calls made no changes there at all.

## How the calls were made

- Statements: 38 FOMC policy statements from 2022-01-26 to 2026-09-16, plus 2021-12-15 as the first one's previous statement (data/fed/, sources in data/fed/sources.csv).
- Instructions: src/fed_call_prompt.txt, word for word, filled in from config/system.yaml (engine QQQ, safe GLD, 200-day line).
- Packet: the statement, the one before it, and what the core held at that day's close. Dated packets show the release dates; hidden packets run both statements through src/fed_redact.py and show no dates.
- Each call came from a fresh sandboxed subagent that got one file (the instructions followed by its packet) and a one-line note to read it and send back only the JSON. Hidden helpers were separate from the dated ones, and their files were named call_01..call_38 so the name gave no date.
- Every reply was checked (one of hold, QQQ, GLD, cash; 0 days for hold, 5, 10 or 20 otherwise; one sentence). Retries needed: 0. Failed calls: dated 0, hidden 0.
- Each reply was saved to results/ai_replay/dated/ or hidden/ when it came back (write-once). results/ai_replay/sealed.json holds a sha256 of all 76 files; the scoring code refuses to run unless every hash matches.
- Scoring: a call on release day d starts at the next trading day's open and lasts its days; a newer call replaces an older one (none overlapped); cash = BIL. Core only (no sleeves), cost 0.05% per fill, $100,000.

## How often the passes agreed

Same action and days on 33 of 38 statements (**86.8%**). Non-hold calls: dated 5, hidden 6. Days the core was overridden: dated 50, hidden 60.

| Statement | Dated | Hidden |
|---|---|---|
| 2022-01-26 | cash 10d | hold |
| 2022-03-16 | hold | cash 10d |
| 2022-09-21 | cash 10d | hold |
| 2025-05-07 | hold | GLD 10d |
| 2026-09-16 | hold | cash 10d |

## Results

| Run | Window | Return/yr | Max drawdown | Return per drawdown | Core switches |
|---|---|---|---|---|---|
| core alone | whole replay | 17.71% | -28.41% | 0.623 | 20 |
| core alone | training | 13.45% | -28.41% | 0.474 | 14 |
| core alone | locked test | 24.68% | -11.22% | 2.200 | 6 |
| dated calls | whole replay | 17.08% | -25.30% | 0.675 | 27 |
| dated calls | training | 12.49% | -25.30% | 0.494 | 21 |
| dated calls | locked test | 24.68% | -11.22% | 2.200 | 6 |
| hidden calls | whole replay | 16.60% | -24.80% | 0.669 | 28 |
| hidden calls | training | 12.74% | -24.80% | 0.514 | 20 |
| hidden calls | locked test | 22.86% | -11.22% | 2.038 | 8 |

Windows: whole replay 2022-01-03 to 2026-10-23; training 2022-01-03 to 2024-12-31; locked test 2025-01-02 to 2026-10-23. Each window starts with $100,000 at the close before its first day.

## Every call

### 2022-01-26 (core held GLD)

- Dated: **cash 10d**. The statement now signals that a rate increase will soon be appropriate with inflation well above 2 percent and asset purchases ending in March, a hawkish shift from December that argues for staying out of both QQQ and GLD for a while.
- Hidden: **hold**. The statement shifted hawkish (taper ending sooner, rate hike expected soon, inflation well above target) but with a strong labor market and accommodative financial conditions, there is no clear case to override the core's current GLD position.

### 2022-03-16 (core held GLD)

- Dated: **hold**. The Fed began hiking, signaled further increases and balance sheet reduction, and flagged Ukraine-related inflation and growth risks, which is a mixed backdrop that gives no clear reason to override the core's current GLD position.
- Hidden: **cash 10d**. The statement turned hawkish, with a rate hike, signaled ongoing increases, planned balance sheet reduction and added inflation pressure from the event, which makes both equities and non-yielding gold risky in the near term, so cash is the safer hold.

### 2022-05-04 (core held GLD)

- Dated: **cash 10d**. The statement adds balance sheet reduction from June 1, signals ongoing rate increases, and says the Committee is highly attentive to inflation while noting weaker activity and Ukraine and China supply risks, so staying out of both QQQ and GLD for a couple of weeks looks prudent.
- Hidden: **cash 10d**. The statement turns more hawkish, with balance sheet reduction now starting, ongoing rate hikes expected, and added growth and inflation risks from the event, so I would step aside from both QQQ and GLD for a couple of weeks.

### 2022-06-15 (core held GLD)

- Dated: **cash 10d**. The statement shows a larger 75bp hike with ongoing increases anticipated, accelerated balance sheet reduction, a hawkish dissent wanting less accommodation, and persistent inflation worries, so avoiding both QQQ and GLD for now seems prudent.
- Hidden: **cash 10d**. The Fed is hiking and signaling more increases with a hawkish dissent for a larger move and continued balance sheet reduction while inflation stays elevated, so holding cash for the next two weeks avoids rate-driven risk in both growth equities and gold despite the stronger activity and jobs data.

### 2022-07-27 (core held GLD)

- Dated: **hold**. The statement shows softer spending and production but still robust jobs and a committed, unanimous push of more rate hikes against elevated inflation, so there is no clear case to override the core's current GLD position.
- Hidden: **hold**. The statement stays hawkish with ongoing rate increases and balance sheet reduction and no dissent, but it also notes softer spending and production, so the evidence is mixed and the core's current GLD position should stay.

### 2022-09-21 (core held GLD)

- Dated: **cash 10d**. The Committee raised rates another 75 basis points to 3 to 3-1/4 percent, said ongoing increases are appropriate and that it is strongly committed to returning inflation to 2 percent, so a hawkish tightening path argues against holding risk assets like QQQ or GLD in the near term.
- Hidden: **hold**. The statement is still hawkish on inflation and signals ongoing rate increases, but spending and production improved from 'softened' to 'modest growth', so nothing in the change justifies moving the core off its current GLD position.

### 2022-11-02 (core held GLD)

- Dated: **cash 10d**. The statement adds language about the cumulative tightening and policy lags while still signaling ongoing rate increases and strong inflation commitment, so a hawkish, uncertain stance favors sitting in cash over holding GLD for the next couple of weeks.
- Hidden: **cash 10d**. The current statement adds explicit language about sufficiently restrictive policy and ongoing hikes that weigh on growth-sensitive QQQ, while the unchanged inflation concern leaves GLD's hold uncertain, so stepping aside to cash is prudent.

### 2022-12-14 (core held GLD)

- Dated: **hold**. The statement keeps the hawkish stance with a smaller hike (50bp after 75bp) but still anticipates ongoing increases and is strongly committed to returning inflation to 2 percent, so there is no clear case to change the core's current GLD position.
- Hidden: **hold**. The statements are nearly identical, with only a minor wording shift from 'creating additional' to 'contributing to' upward inflation pressure, so there is no new information to justify changing the core's GLD position.

### 2023-02-01 (core held QQQ)

- Dated: **hold**. The statement shows inflation easing somewhat, a smaller 25bp hike, and softer language on pace and the war's inflation pressure, which is not a clear enough shift to override the core's current QQQ position.
- Hidden: **hold**. The statement shows inflation easing somewhat while growth and jobs stay solid and tightening continues with the 'pace' wording softened to 'extent', which is no clear reason to move the core out of QQQ.

### 2023-03-22 (core held QQQ)

- Dated: **hold**. The statement shows a hike with softer language on further firming plus tighter credit conditions expected, which is balanced enough to leave the core in QQQ.
- Hidden: **hold**. The statement softens from 'ongoing increases' to 'some additional firming may be appropriate' and flags tighter credit conditions, but jobs remain robust and inflation elevated, so nothing justifies departing from the QQQ core.

### 2023-05-03 (core held QQQ)

- Dated: **hold**. The statement drops the earlier language anticipating additional firming and makes further hikes data-dependent, which signals a possible pause, but inflation remains elevated and credit tightening is uncertain, so no change to the QQQ core is warranted.
- Hidden: **hold**. The current statement softens the previous language on further tightening from anticipating additional firming to saying it 'may be appropriate', which signals a likely pause and supports staying in QQQ.

### 2023-06-14 (core held QQQ)

- Dated: **hold**. The Fed paused hikes with unchanged language on robust job gains and a resilient banking system, so nothing in the statements justifies changing the core's QQQ holding.
- Hidden: **hold**. The Fed paused hikes while keeping an elevated-inflation, tightening-bias tone, which is a mixed signal that gives no clear reason to override the core's current QQQ holding.

### 2023-07-26 (core held QQQ)

- Dated: **hold**. The statements show a widely expected 25bp hike with otherwise nearly unchanged language, an upgraded growth description, and a continued data-dependent stance, so nothing here justifies moving the core away from QQQ.
- Hidden: **hold**. The Fed resumed hiking after a pause and upgraded activity to moderate expansion with robust job gains and elevated inflation, which is a mixed backdrop that doesn't clearly justify overriding the core's QQQ trend position.

### 2023-09-20 (core held QQQ)

- Dated: **hold**. The Fed paused at 5-1/4 to 5-1/2 percent but upgraded activity to solid, kept inflation elevated and left the door open to further firming, so nothing in the statements argues for changing the current QQQ core holding.
- Hidden: **hold**. The Fed paused after its prior hike while describing solid growth, strong jobs and still-elevated inflation, which is not a clear enough shift to override the core's current QQQ position.

### 2023-11-01 (core held QQQ)

- Dated: **hold**. The statement left rates unchanged and shows no major shift in policy stance, while adding tighter financial conditions that weigh on activity, so there is no clear reason to change the QQQ core holding.
- Hidden: **hold**. The statement is nearly unchanged, with a hold on rates, stronger growth and steady inflation vigilance, so nothing justifies moving the core out of QQQ.

### 2023-12-13 (core held QQQ)

- Dated: **hold**. The statements show slower growth and eased inflation with rates unchanged and no new tightening signal, so there is no reason to move the core out of QQQ.
- Hidden: **hold**. The statement shows slowing growth and easing inflation with rates held and the word 'additional' dropped from firming language, which is mildly supportive of equities, so the core's QQQ position needs no change.

### 2024-01-31 (core held QQQ)

- Dated: **hold**. The statement keeps rates steady, notes solid growth and strong job gains, and says risks are moving into better balance, which supports staying in QQQ.
- Hidden: **hold**. The current statement shows solid expansion, strong job gains and risks moving into better balance, with the tightening bias removed, which supports the core staying in QQQ.

### 2024-03-20 (core held QQQ)

- Dated: **hold**. The statement is essentially unchanged from January, with solid growth, strong job gains and rates held steady, so there is no basis to change the core's QQQ holding.
- Hidden: **hold**. The statement is nearly unchanged, with only slightly stronger job-gain language and no policy shift, so there is no basis to override the core's current QQQ position.

### 2024-05-01 (core held QQQ)

- Dated: **hold**. The statement keeps rates unchanged and notes no further inflation progress, but it also slows the balance sheet runoff and describes solid growth and balanced risks, which gives no clear reason to move away from the core's QQQ holding.
- Hidden: **hold**. The statement adds a lack of further inflation progress and keeps rates on hold with no cut signal, but it still describes solid growth, strong job gains and risks moving toward better balance, so there is no clear case to change the QQQ core.

### 2024-06-12 (core held QQQ)

- Dated: **hold**. The statement shifted from a lack of progress to modest further progress on inflation with solid growth and unchanged rates, which is a mildly supportive backdrop for the core's current QQQ holding, so no change is warranted.
- Hidden: **hold**. The statement is nearly unchanged, with only modest further inflation progress replacing a lack of progress, so the solid growth and steady policy stance support leaving the core in QQQ.

### 2024-07-31 (core held QQQ)

- Dated: **hold**. The statement shows inflation progress, a softer labor market and balanced risks with no policy shift, so nothing here justifies changing the core's QQQ holding.
- Hidden: **hold**. The statement is only slightly changed, with steady growth, easing inflation and better-balanced risks, so it gives no strong reason to move the core off QQQ.

### 2024-09-18 (core held QQQ)

- Dated: **hold**. The Fed cut rates by 1/2 point while describing solid growth, progress on inflation and balanced risks, which supports keeping the core in QQQ with no change.
- Hidden: **hold**. The statement shifts to a rate cut with greater confidence in disinflation and balanced risks, which supports risk assets, so the core's current QQQ position needs no change.

### 2024-11-07 (core held QQQ)

- Dated: **hold**. The statements show solid growth, continued gradual rate cuts, balanced risks and easing inflation, which is supportive of equities, so the core should stay in QQQ with no change.
- Hidden: **hold**. The statement shows solid growth, balanced risks, continued easing and no dissent, so nothing argues for changing the core's current QQQ holding.

### 2024-12-18 (core held QQQ)

- Dated: **hold**. The statements show solid growth, balanced risks and a continued gradual easing path with only a softened 'extent and timing' wording and one hawkish dissent, so nothing justifies changing the core's current QQQ holding.
- Hidden: **hold**. The statements show another rate cut with solid growth and balanced risks, and the only changes are softer wording on further adjustments and one dissent, so the core's current QQQ position needs no change.

### 2025-01-29 (core held QQQ)

- Dated: **hold**. The Committee paused rate cuts at 4-1/4 to 4-1/2 percent with solid growth, a stabilized low unemployment rate and balanced risks, which supports keeping the core in QQQ.
- Hidden: **hold**. The Fed paused after a cut, with solid growth, a stabilized labor market and balanced risks, so nothing here argues for changing the core's QQQ position.

### 2025-03-19 (core held GLD)

- Dated: **hold**. The statement keeps rates unchanged and the economy solid, but it adds that uncertainty has increased and drops the earlier language that risks were in balance, which supports the core's current GLD position, so I see no reason to change it.
- Hidden: **hold**. The statement keeps rates unchanged with solid growth and a stable labor market, and the removal of the balanced-risks language and the slower balance sheet runoff are only modest changes that don't justify overriding the core's current GLD position.

### 2025-05-07 (core held GLD)

- Dated: **hold**. The statement keeps rates unchanged and describes solid growth and labor conditions, but says uncertainty and risks of both higher unemployment and higher inflation have risen, so nothing justifies changing the core's current holding.
- Hidden: **GLD 10d**. The statement says uncertainty has increased further and that risks of both higher unemployment and higher inflation have risen, while balance sheet runoff continues, so the current GLD holding looks sensible for a defensive stance.

### 2025-06-18 (core held QQQ)

- Dated: **hold**. The statement is largely unchanged, with solid growth and labor market, and less uncertainty than before, so there is no basis to change the core's current QQQ holding.
- Hidden: **hold**. The statement shows diminished uncertainty, solid growth and a steady low unemployment rate with no policy shift, so the current QQQ holding needs no change.

### 2025-07-30 (core held QQQ)

- Dated: **hold**. The statement shows rates unchanged, solid labor conditions and somewhat elevated inflation, with growth moderating and two dissents favoring a cut, which is not a strong enough change to override the core's current QQQ position.
- Hidden: **hold**. The statement shows only mild dovishness (growth moderated, two dissents favoring a cut, uncertainty no longer described as diminished) while the labor market stays solid and the policy language is unchanged, so no change from QQQ is warranted.

### 2025-09-17 (core held QQQ)

- Dated: **hold**. The Fed cut rates and signaled openness to further easing, which supports risk assets, so the core's current QQQ position should stay unchanged.
- Hidden: **hold**. The Fed shifted to a rate cut with a dovish tilt on labor risks, which is mildly supportive for QQQ, while inflation moving up and elevated uncertainty give no clear case to change the core's current QQQ position.

### 2025-10-29 (core held QQQ)

- Dated: **hold**. The Fed cut rates again, ended balance sheet reduction, and kept a data-dependent, balanced stance, so the statements give no clear reason to move the core away from QQQ.
- Hidden: **hold**. The statement shows another rate cut, an end to balance-sheet reduction, and moderate expansion, which are supportive of risk assets, so the core's QQQ position should stay as is despite somewhat elevated inflation and split dissents.

### 2025-12-10 (core held QQQ)

- Dated: **hold**. The statement delivers another quarter-point cut with reserve purchases and a data-dependent tone but no sharp change from October, so nothing in it justifies moving the core off QQQ.
- Hidden: **hold**. The statement keeps a moderate-growth, easing-bias stance with new reserve-management Treasury purchases and no sharp shift in tone, so the core's current QQQ trend position needs no change.

### 2026-01-28 (core held QQQ)

- Dated: **hold**. The statement shows solid growth, stabilizing unemployment and a pause in rate cuts, which fits the core staying in QQQ.
- Hidden: **hold**. The statement shows a pause in cuts with solid growth, stabilizing unemployment and somewhat elevated inflation, which is not a clear enough shift to override the core's current QQQ position.

### 2026-03-18 (core held QQQ)

- Dated: **hold**. The statements are nearly unchanged with rates held, solid growth and somewhat elevated inflation, and the only new element is added Middle East uncertainty, which is not enough to justify moving the core from QQQ.
- Hidden: **hold**. The statement is largely unchanged, with solid growth, steady rates, and fewer dissents for a cut (one versus two), so there is no clear reason to move the core off QQQ.

### 2026-04-29 (core held QQQ)

- Dated: **hold**. The statements show solid growth, a steady policy rate and no clear shift in the policy path despite higher energy-driven inflation and three dissents over the easing bias, so the core should stay in QQQ.
- Hidden: **hold**. The statement is hawkish-leaning, with higher inflation tied to energy prices and three dissents against an easing bias, but growth is still solid, so there is no clear reason to move the core off QQQ.

### 2026-06-17 (core held QQQ)

- Dated: **hold**. The statement is unanimous, rates are unchanged, growth, productivity and investment are strong, and the easing bias and dissents from April are gone, so the core's current QQQ position fits and needs no change.
- Hidden: **hold**. The statement is now unanimous (12-0) with the easing bias and dovish dissents gone, and it describes solid growth, strong productivity and investment, and elevated inflation, which supports staying in QQQ.

### 2026-07-29 (core held QQQ)

- Dated: **hold**. The statement shows solid growth with unchanged rates, but three dissenters wanted a hike and inflation remains elevated, so a hawkish tilt is not enough to justify leaving the QQQ core position.
- Hidden: **hold**. The statement is otherwise unchanged with solid growth, but three dissenters now favor a rate hike, a hawkish shift that is a modest risk for QQQ and not enough to justify moving the core off its current QQQ holding.

### 2026-09-16 (core held QQQ)

- Dated: **hold**. The Committee unanimously raised rates 1/4 point while describing solid growth, strong productivity and investment, and stable employment, which supports staying with the core's QQQ position despite the hawkish shift on inflation.
- Hidden: **cash 10d**. The committee moved from a 9-3 hold with three dissenters favoring a hike to a unanimous 12-0 rate increase while calling inflation elevated, a hawkish shift that raises near-term risk for growth-heavy QQQ, and the strong-growth language argues against GLD, so cash is the safer stance.

## Redaction example (2022-03-16)

Before:

```
Indicators of economic activity and employment have continued to strengthen. Job gains have been strong in recent months, and the unemployment rate has declined substantially. Inflation remains elevated, reflecting supply and demand imbalances related to the pandemic, higher energy prices, and broader price pressures.

The invasion of Ukraine by Russia is causing tremendous human and economic hardship. The implications for the U.S. economy are highly uncertain, but in the near term the invasion and related events are likely to create additional upward pressure on inflation and weigh on economic activity.

The Committee seeks to achieve maximum employment and inflation at the rate of 2 percent over the longer run. With appropriate firming in the stance of monetary policy, the Committee expects inflation to return to its 2 percent objective and the labor market to remain strong. In support of these goals, the Committee decided to raise the target range for the federal funds rate to 1/4 to 1/2 percent and anticipates that ongoing increases in the target range will be appropriate. In addition, the Committee expects to begin reducing its holdings of Treasury securities and agency debt and agency mortgage-backed securities at a coming meeting.

In assessing the appropriate stance of monetary policy, the Committee will continue to monitor the implications of incoming information for the economic outlook. The Committee would be prepared to adjust the stance of monetary policy as appropriate if risks emerge that could impede the attainment of the Committee's goals. The Committee's assessments will take into account a wide range of information, including readings on public health, labor market conditions, inflation pressures and inflation expectations, and financial and international developments.

Voting for the monetary policy action were Jerome H. Powell, Chair; John C. Williams, Vice Chair; Michelle W. Bowman; Lael Brainard; Esther L. George; Patrick Harker; Loretta J. Mester; and Christopher J. Waller. Voting against this action was James Bullard, who preferred at this meeting to raise the target range for the federal funds rate by 0.5 percentage point to 1/2 to 3/4 percent. Patrick Harker voted as an alternate member at this meeting.
```

After:

```
Indicators of economic activity and employment have continued to strengthen. Job gains have been strong in recent months, and the unemployment rate has declined substantially. Inflation remains elevated, reflecting supply and demand imbalances related to the [EVENT], higher energy prices, and broader price pressures.

The [EVENT] is causing tremendous human and economic hardship. The implications for the [NAME] economy are highly uncertain, but in the near term the [EVENT] and related events are likely to create additional upward pressure on inflation and weigh on economic activity.

The [NAME] seeks to achieve maximum employment and inflation at the rate of [RATE] over the longer run. With appropriate firming in the stance of monetary policy, the [NAME] expects inflation to return to its [RATE] objective and the labor market to remain strong. In support of these goals, the [NAME] decided to raise the target range for the federal funds rate to [RATE] and anticipates that ongoing increases in the target range will be appropriate. In addition, the [NAME] expects to begin reducing its holdings of Treasury securities and agency debt and agency mortgage-backed securities at a coming meeting.

In assessing the appropriate stance of monetary policy, the [NAME] will continue to monitor the implications of incoming information for the economic outlook. The [NAME] would be prepared to adjust the stance of monetary policy as appropriate if risks emerge that could impede the attainment of the [NAME]'s goals. The [NAME]'s assessments will take into account a wide range of information, including readings on public health, labor market conditions, inflation pressures and inflation expectations, and financial and international developments.

Voting for the monetary policy action were [NAME], Chair; [NAME], Vice Chair; [NAME]; [NAME]; [NAME]; [NAME]; [NAME]; and [NAME]. Voting against this action was [NAME], who preferred at this meeting to raise the target range for the federal funds rate by [RATE] to [RATE]. [NAME] voted as an alternate member at this meeting.
```
