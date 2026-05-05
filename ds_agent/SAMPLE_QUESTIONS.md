# DS Agent Sample Questions

This document prioritizes demo-safe prompts for the synthetic DS world. The
best live flow starts with Bundle Discount, because the fixtures now support a
clean story around `exp-bundle-floor-17`, segment impact, checkout conversion,
dashboard signals, and Lark evidence.

## Recommended Demo Flow

Use these first in a live demo. They are ordered from explicit to slightly
under-specified so you can show both precise analysis and Hermes-style
assumption handling.

1. `/ds Why did Bundle Discount GMV drop last week?`
2. `/ds Compare returning vs new users on Bundle Discount GMV last week versus the prior week.`
3. `/ds Did checkout conversion also change for Bundle Discount after exp-bundle-floor-17 launched?`
4. `/ds What product or support signals changed after exp-bundle-floor-17 launched?`
5. `/ds Did exp-bundle-floor-17 hurt returning users more than new users on Bundle Discount GMV?`
6. `/ds Did the exp-bundle-floor-17 experiment affect both segments equally?`

Expected behavior for `6`:
- Hermes should not stall on missing metric/time-window.
- It should state the assumption it is using: Bundle Discount `gmv`, launch week vs prior week.
- It should still answer directionally: returning users were hit harder while new users stayed roughly flat.
- It can then invite a follow-up if you want a different KPI or window.

## Assumption-Mode Prompts

These are intentionally a bit incomplete. They are useful for showing that the
agent can surface what is missing without refusing immediately.

1. `/ds Did the bundle discount experiment hit both segments equally?`
2. `/ds What changed after the April 23 pricing experiment?`
3. `/ds Was the threshold change mostly a returning-user problem?`
4. `/ds Did the launch hurt GMV or just conversion more?`

## Bundle Discount (Pricing Experiment Analysis)

### Diagnostic Questions
1. `/ds Why did Bundle Discount GMV drop last week?`
2. `/ds Which user segment drove the Bundle Discount GMV decline?`
3. `/ds Did checkout conversion also change for Bundle Discount after the April 23 experiment?`
4. `/ds What product or support signals explain the Bundle Discount drop?`
5. `/ds Was the GMV decline concentrated in returning users after exp-bundle-floor-17?`
6. `/ds What changed first after exp-bundle-floor-17: GMV, conversion, or support complaints?`

### Measurement Questions
7. `/ds What was Bundle Discount GMV last week versus the prior week?`
8. `/ds What is the current checkout conversion rate for Bundle Discount?`
9. `/ds How many orders did Bundle Discount generate in April?`
10. `/ds What was launch-week GMV for Bundle Discount versus the prior week?`

### Comparative Questions
11. `/ds Did Flash Sale cause the Bundle Discount GMV drop last week?` (should find they're unrelated)
12. `/ds Compare Bundle Discount performance between new and returning users.`
13. `/ds Did exp-bundle-floor-17 hurt returning users more than new users on GMV?`
14. `/ds Did the exp-bundle-floor-17 experiment affect both segments equally?` (should answer with an explicit assumption rather than a hard clarification)

## Loyalty Program (Tier Restructuring)

### Retention Analysis
11. `/ds Why did Silver tier retention drop after April 20?`
12. `/ds Which loyalty tier had the best retention improvement this month?`
13. `/ds What is the D7 retention rate for Diamond tier users?`
14. `/ds Compare retention across all loyalty tiers after the restructuring.`

### Revenue Impact
15. `/ds Did the Diamond tier launch affect overall GMV?`
16. `/ds What is the average order value by loyalty tier?`
17. `/ds How did the tier restructuring affect returning user behavior?`

### Support Signals
18. `/ds What support issues did Silver tier users report after restructuring?`
19. `/ds Is there evidence that the loyalty program changes caused user friction?`

## Referral Campaign (Marketing Effectiveness)

### Campaign Performance
20. `/ds How did the Spring referral campaign perform?`
21. `/ds What was the conversion rate for the referral campaign?`
22. `/ds Which channel drove the most signups for the referral campaign?`
23. `/ds Did the referral campaign successfully reactivate dormant users?`

### ROI Analysis
24. `/ds What was the ROAS for the referral campaign by channel?`
25. `/ds Compare email vs push performance for the referral campaign.`
26. `/ds How many new users did the referral campaign generate?`

### Time-Based
27. `/ds When did the referral campaign peak?`
28. `/ds Did referral signups decline at the end of the campaign period?`

## Flash Sale (Event Analysis)

### Performance
29. `/ds How did the April 25 Flash Sale perform?`
30. `/ds What was GMV during the Flash Sale compared to a normal day?`
31. `/ds Did mobile users drive Flash Sale purchases?`
32. `/ds What was the average items per order during Flash Sale?`

### Context
33. `/ds Was the Flash Sale related to the Bundle Discount performance drop?` (should find they're separate)

## Regional Performance (Geographic Analysis)

### Revenue by Region
34. `/ds Which region had the highest revenue growth in April?`
35. `/ds What is the refund rate by region?`
36. `/ds Why is LATAM refund rate elevated?`
37. `/ds Compare net revenue across all regions.`

### Finance Focus
38. `/ds How much did we lose to chargebacks in April?`
39. `/ds Which region has the best net revenue margin?`

## Platform Engagement (User Behavior)

### Platform Comparison
40. `/ds Which platform has the highest session duration?`
41. `/ds Compare DAU across iOS, Android, and Web.`
42. `/ds Do Android users have more sessions per user than iOS?`
43. `/ds What is the average session duration by platform?`

### Trends
44. `/ds Is iOS engagement improving after the app update?`
45. `/ds Did weekend usage change in April?`

## Cross-Feature Analysis

### Comparisons
46. `/ds Which feature had the best GMV performance in April?`
47. `/ds Compare retention between loyalty program and referral campaign.`
48. `/ds Which experiment had the biggest impact on returning users?`

### Aggregate Metrics
49. `/ds What is our total DAU across all platforms?`
50. `/ds How did MAU trend in April?`

## Excel Report Questions

These test the agent's ability to reference Excel-like data sources:

51. `/ds According to the loyalty tier Excel report, which tier had declining retention?`
52. `/ds What does the regional Excel report show about LATAM refund rate?`
53. `/ds Compare the Excel tier metrics with warehouse data for Silver tier.`

## Ambiguous/Clarification Questions

These test the safety gate (should ask for clarification):

54. `/ds Why did it drop?` (missing feature, metric, time window)
55. `/ds What happened?` (too vague)
56. `/ds Did GMV change?` (missing feature and time window)
57. `/ds Why did sales go down?` (missing feature - could be any feature)

## Session Recall Questions

These test session search and memory:

58. `/ds What did we conclude last time about Bundle Discount?`
59. `/ds Summarize our previous chat about the loyalty program.`
60. `/ds What did we discuss about the referral campaign last week?`

## Lark/Chat Context Questions

These test Lark thread recall:

61. `/ds What did the support team say about Bundle Discount complaints?`
62. `/ds Summarize the LATAM refund issue discussion.`
63. `/ds What feedback did Silver tier users give about the loyalty changes?`

## Action-Oriented Questions

These test synthesis and recommendations:

64. `/ds What should we do about the Bundle Discount GMV drop?`
65. `/ds Should we extend the referral campaign?`
66. `/ds What actions should we take for LATAM refund issues?`
67. `/ds How should we respond to Silver tier member complaints?`

## Metric Definition Questions

These test catalog resolution:

68. `/ds How is GMV defined?`
69. `/ds What table does retention_d7 come from?`
70. `/ds What is the difference between revenue and GMV?`
71. `/ds What does CVR mean and how is it calculated?`

## Alias Handling Questions

These test business term aliases:

72. `/ds Why did gross sales drop for Bundle Discount last week?` (gross sales -> gmv)
73. `/ds What was the conversion rate for the referral program?` (conversion rate -> cvr)
74. `/ds How many daily active users do we have?` (daily active users -> dau)

## Edge Cases

75. `/ds What happened to a feature that doesn't exist on 2025-01-01?` (should handle gracefully)
76. `/ds Compare GMV for all features on a date outside the data range.` (should clarify date range)
77. `/ds Did the loyalty experiment affect the referral campaign?` (unrelated features)
