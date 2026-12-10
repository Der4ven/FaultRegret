# Systematic review protocol (to run in Scopus / IEEE Xplore / ACM Digital Library)

Purpose: estimate how often published evaluations of fault-tolerance mechanisms show deficiencies P1-P8.
This replaces the convenience sample of 35 classic papers as the evidence for prevalence (the classic papers remain
only as motivation).

## Research question
In peer-reviewed evaluations of fault-tolerance, crash-consistency or fault-injection mechanisms published 2015-2026,
how often is the cost of a fault reported in a unit that reflects its consequence for the system's users (P1), and how
often do P2-P8 occur?

## Sources and query
Databases: Scopus (primary), IEEE Xplore, ACM Digital Library. Date of search and exact result counts are recorded.

Scopus query (title, abstract, keywords):
```
TITLE-ABS-KEY( ("fault injection" OR "crash consistency" OR "fault tolerance" OR "failure recovery" OR "durability")
  AND ("evaluation" OR "experiment*" OR "benchmark*")
  AND ("file system*" OR "storage" OR "distributed system*" OR "operating system*" OR "database*" OR "cloud") )
AND PUBYEAR > 2014 AND PUBYEAR < 2027 AND ( LIMIT-TO(DOCTYPE,"cp") OR LIMIT-TO(DOCTYPE,"ar") )
AND ( LIMIT-TO(LANGUAGE,"English") )
```
IEEE Xplore and ACM DL: the same terms in their advanced-search syntax; restrict to conference papers and journal articles.

## Inclusion criteria
I1 proposes or evaluates a mechanism that tolerates, detects or recovers from faults in storage, networking,
replication or data integrity; I2 contains an empirical evaluation (experiment, fault injection or measurement);
I3 peer-reviewed, English, 2015-2026.

## Exclusion criteria
E1 hardware-only reliability (circuits, radiation) without a software mechanism; E2 security attacks only;
E3 surveys, position papers, theses; E4 no evaluation section; E5 duplicate versions (keep the most complete).

## Screening
Two screeners; title/abstract screening then full text. Disagreements resolved by discussion.
Record counts for a PRISMA 2020 flow diagram (identified, duplicates removed, screened, excluded with reasons,
full texts assessed, included). Template: `prisma_counts.csv`.

## Sampling
If more than 150 papers are included, code a simple random sample of 150 (seed recorded) and report the sampling.

## Coding
Each included paper is coded for P1-P8 from its own evaluation section using `review_coding_sheet.csv` and the
checklist (paper, Appendix B). Each "present" code requires a quoted shortfall. Two coders code a 30% overlap; agreement
per standard is reported as Cohen's kappa; the remainder is single-coded after kappa >= 0.6.

## Analysis
Prevalence of each deficiency with Wilson 95% intervals; prevalence by venue type and year.
