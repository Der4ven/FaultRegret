# User study: does the FaultRegret checklist help reviewers? (protocol)

Design: within-subjects, counterbalanced. Participants: 8-12 graduate students in operating or distributed systems.

Materials: four short evaluation excerpts (about one page each) from published fault-tolerance papers; for each, an
answer key of P1-P8 deficiencies prepared by two authors independently (kappa reported).

Procedure: each participant reviews two excerpts without the checklist and two with it (order and excerpt assignment
counterbalanced with a Latin square). For each excerpt they list the weaknesses they find and rate their confidence
(1-5). Time is recorded. After the session, a 5-item usefulness questionnaire (1-5).

Measures: recall and precision of deficiencies found against the answer key; time per excerpt; confidence.

Analysis: paired comparison of recall with and without the checklist (Wilcoxon signed-rank, effect size r);
precision and time reported descriptively. With n = 10, the study can detect only large effects; it is a pilot.

Ethics: participation voluntary, no personal data beyond course year; follow the department's rules for student studies.

Analysis script: `analyze_user_study.py` (reads `user_study_responses.csv`).
